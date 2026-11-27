"""Unit tests for RepoAuditor v2.0 scanner, multi-language analyzer, health score, DB, and I/O."""

import json

import pytest

from src.analyzer import analyze_repository, detect_language
from src.database import compare_with_previous, fetch_recent_audits, save_audit_record
from src.doc_generator import (
    build_audit_report_content,
    build_json_report_content,
    build_readme_content,
    export_to_file,
    load_ignore_rules,
)
from src.exceptions import ConfigFormatError, EmptyRepoError, InvalidRepoPathError
from src.scanner import scan_repository_files


def test_detect_language_extensions() -> None:
    """Verify language detection across 55+ supported extensions and special filenames."""
    assert detect_language("app.py") == "Python"
    assert detect_language("Component.vue") == "Vue"
    assert detect_language("service.ts") == "TypeScript"
    assert detect_language("Program.cs") == "C#"
    assert detect_language("engine.cpp") == "C++"
    assert detect_language("widget.dart") == "Dart"
    assert detect_language("infra.tf") == "Terraform"
    assert detect_language("schema.graphql") == "GraphQL"
    assert detect_language("Dockerfile") == "Docker"
    assert detect_language("unknown.xyz") == "Other"


def test_scanner_validation_errors(tmp_path) -> None:
    """Ensure scanner raises custom exceptions for invalid or empty directories."""
    with pytest.raises(InvalidRepoPathError):
        scan_repository_files(str(tmp_path / "non_existent_folder"))

    single_file = tmp_path / "file.txt"
    single_file.write_text("hello", encoding="utf-8")
    with pytest.raises(InvalidRepoPathError):
        scan_repository_files(str(single_file))

    empty_dir = tmp_path / "empty_project"
    empty_dir.mkdir()
    with pytest.raises(EmptyRepoError):
        scan_repository_files(str(empty_dir))


def test_multi_language_analysis_and_todos(tmp_path) -> None:
    """Verify LOC counting, comment ratio, stack detection, and TODO extraction."""
    project_dir = tmp_path / "sample_repo"
    project_dir.mkdir()

    (project_dir / "requirements.txt").write_text("pytest>=8.0.0\n", encoding="utf-8")
    (project_dir / "main.py").write_text(
        "# Entry point comment\n"
        "def run():\n"
        "    # TODO: add CLI flags\n"
        "    return 42\n\n",
        encoding="utf-8",
    )
    (project_dir / "app.ts").write_text(
        "// TypeScript helper\n"
        "const x: number = 10;\n",
        encoding="utf-8",
    )

    report = analyze_repository(str(project_dir))

    assert report["repo_name"] == "sample_repo"
    assert report["total_files"] == 3
    assert report["total_code_lines"] == 4
    assert report["total_comment_lines"] == 3
    assert report["total_blank_lines"] == 1
    assert "Python (pip)" in report["tech_stack"]
    assert "TypeScript" in report["tech_stack"]
    assert len(report["todos"]) == 1
    assert "TODO: add CLI flags" in report["todos"][0]["text"]


def test_health_score_and_directory_tree(tmp_path) -> None:
    """Verify Repository Health Score grading and ASCII directory tree generation."""
    project_dir = tmp_path / "healthy_repo"
    src_dir = project_dir / "src"
    tests_dir = project_dir / "tests"
    src_dir.mkdir(parents=True)
    tests_dir.mkdir(parents=True)

    (project_dir / "README.md").write_text("# Healthy Repo\n", encoding="utf-8")
    (project_dir / ".gitignore").write_text(".venv/\n", encoding="utf-8")
    (project_dir / "requirements.txt").write_text("pytest>=8.0.0\n", encoding="utf-8")
    (src_dir / "core.py").write_text("# Core logic\ndef add(a, b):\n    return a + b\n", encoding="utf-8")
    (tests_dir / "test_core.py").write_text("# Unit test\ndef test_add():\n    assert True\n", encoding="utf-8")

    report = analyze_repository(str(project_dir))
    health = report["health"]
    tree = report["directory_tree"]

    assert health["score"] == 100
    assert health["grade"] == "A"
    assert "healthy_repo/" in tree
    assert "src/" in tree
    assert "core.py" in tree


def test_custom_ignore_rules_loader(tmp_path) -> None:
    """Verify loading custom directory and extension ignore rules from a file."""
    cfg_file = tmp_path / "ignore.txt"
    cfg_file.write_text(
        "# Comment line\n"
        "dir:ignored_folder\n"
        "ext:.log\n",
        encoding="utf-8",
    )

    dirs, exts = load_ignore_rules(str(cfg_file))
    assert dirs == ["ignored_folder"]
    assert exts == [".log"]

    bad_cfg = tmp_path / "bad_ignore.txt"
    bad_cfg.write_text("invalid_rule_without_prefix\n", encoding="utf-8")
    with pytest.raises(ConfigFormatError):
        load_ignore_rules(str(bad_cfg))


def test_sqlite_history_and_delta_comparison(tmp_path) -> None:
    """Verify SQLite persistence and metric comparison between consecutive scans."""
    db_file = str(tmp_path / "test_history.db")

    first_report = {
        "repo_name": "demo",
        "repo_path": "/tmp/demo",
        "total_files": 2,
        "total_code_lines": 50,
        "total_comment_lines": 10,
        "comment_ratio": 20.0,
        "languages": [{"language": "Python"}],
        "tech_stack": ["Pytest"],
    }
    save_audit_record(first_report, db_path=db_file)

    second_report = {
        "repo_name": "demo",
        "repo_path": "/tmp/demo",
        "total_files": 4,
        "total_code_lines": 120,
        "total_comment_lines": 30,
        "comment_ratio": 25.0,
        "languages": [{"language": "Python"}],
        "tech_stack": ["Pytest"],
    }
    delta = compare_with_previous(second_report, db_path=db_file)
    save_audit_record(second_report, db_path=db_file)

    assert delta is not None
    assert delta["files_delta"] == 2
    assert delta["code_lines_delta"] == 70
    assert delta["comment_ratio_delta"] == 5.0

    records = fetch_recent_audits(limit=5, db_path=db_file)
    assert len(records) == 2


def test_readme_audit_and_json_export(tmp_path) -> None:
    """Verify generating and exporting README.md, plain-text, and JSON reports."""
    project_dir = tmp_path / "export_demo"
    project_dir.mkdir()
    (project_dir / "index.js").write_text("console.log('hi');\n", encoding="utf-8")

    report = analyze_repository(str(project_dir))
    readme_md = build_readme_content(report)
    audit_txt = build_audit_report_content(report)
    audit_json = build_json_report_content(report)

    readme_out = export_to_file(readme_md, str(tmp_path / "README.md"))
    audit_out = export_to_file(audit_txt, str(tmp_path / "AUDIT.txt"))
    json_out = export_to_file(audit_json, str(tmp_path / "AUDIT.json"))

    assert "# export_demo" in open(readme_out, encoding="utf-8").read()
    assert "## Project Structure" in open(readme_out, encoding="utf-8").read()
    assert "REPOSITORY AUDIT REPORT: export_demo" in open(audit_out, encoding="utf-8").read()

    parsed_json = json.loads(open(json_out, encoding="utf-8").read())
    assert parsed_json["repo_name"] == "export_demo"
    assert parsed_json["total_files"] == 1


def test_multiline_comments_and_docstrings(tmp_path) -> None:
    """Verify accurate counting of Python docstrings and C-style /* ... */ block comments."""
    project_dir = tmp_path / "comments_demo"
    project_dir.mkdir()

    (project_dir / "module.py").write_text(
        '"""Module docstring."""\n'
        "def greet():\n"
        '    """\n'
        "    Multi-line docstring.\n"
        '    """\n'
        "    return 'hi'\n",
        encoding="utf-8",
    )
    (project_dir / "styles.css").write_text(
        "/* Multi-line\n"
        "   CSS comment */\n"
        "body { margin: 0; }\n",
        encoding="utf-8",
    )

    report = analyze_repository(str(project_dir))
    assert report["total_comment_lines"] == 6
    assert report["total_code_lines"] == 3