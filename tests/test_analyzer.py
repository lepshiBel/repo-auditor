"""Unit tests for RepoAuditor v3.0 scanner, analyzer, safety checker, DB, and smart README I/O."""

import json

import pytest

from src.analyzer import analyze_repository, detect_language
from src.database import compare_with_previous, fetch_recent_audits, save_audit_record
from src.doc_generator import (
    README_END_TAG,
    README_START_TAG,
    build_audit_report_content,
    build_json_report_content,
    build_readme_content,
    export_to_file,
    load_ignore_rules,
    smart_update_readme,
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


def test_scanner_respects_gitignore_and_global_config(tmp_path) -> None:
    """Verify automatic exclusion of .gitignore patterns and global ~/.repoauditor.json rules."""
    project_dir = tmp_path / "ignored_demo"
    ignored_sub = project_dir / "custom_cache"
    project_dir.mkdir()
    ignored_sub.mkdir()

    (project_dir / ".gitignore").write_text("custom_cache/\n*.tmp\n", encoding="utf-8")
    (project_dir / "main.py").write_text("print('ok')\n", encoding="utf-8")
    (project_dir / "notes.tmp").write_text("temp\n", encoding="utf-8")
    (project_dir / "global_skip.bak").write_text("backup\n", encoding="utf-8")
    (ignored_sub / "cached.py").write_text("x = 1\n", encoding="utf-8")

    global_cfg = tmp_path / "global_repoauditor.json"
    global_cfg.write_text(json.dumps({"ignore_extensions": [".bak"]}), encoding="utf-8")

    files = scan_repository_files(str(project_dir), global_config_path=str(global_cfg))
    rel_names = [f.split(str(project_dir))[-1].lstrip("\\/") for f in files]

    assert "main.py" in rel_names
    assert "notes.tmp" not in rel_names
    assert "global_skip.bak" not in rel_names
    assert all("custom_cache" not in name for name in rel_names)


def test_multi_language_analysis_and_manifest_dependencies(tmp_path) -> None:
    """Verify LOC counting, package.json/requirements.txt parsing, and TODO extraction."""
    project_dir = tmp_path / "sample_repo"
    project_dir.mkdir()

    (project_dir / "requirements.txt").write_text("pytest>=8.0.0\npygame==2.6.1\n", encoding="utf-8")
    (project_dir / "package.json").write_text(
        json.dumps({"dependencies": {"vue": "^3.5.0", "pinia": "^2.2.0"}}),
        encoding="utf-8",
    )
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
    assert report["total_files"] == 4
    assert report["total_code_lines"] == 6
    assert report["total_comment_lines"] == 3
    assert "vue (3.5.0)" in report["dependencies"]
    assert "pinia (2.2.0)" in report["dependencies"]
    assert "pytest" in report["dependencies"]
    assert "pygame" in report["dependencies"]
    assert len(report["todos"]) == 1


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


def test_pre_push_safety_audit(tmp_path) -> None:
    """Verify detection of unignored .env files, databases, and hardcoded secrets."""
    risky_dir = tmp_path / "risky_repo"
    risky_dir.mkdir()

    (risky_dir / ".env").write_text("DB_PASS=12345\n", encoding="utf-8")
    (risky_dir / "local.sqlite3").write_bytes(b"SQLite format 3\x00")
    (risky_dir / "config.py").write_text('API_KEY = "sk_live_super_secret_token_999"\n', encoding="utf-8")

    report = analyze_repository(str(risky_dir))
    warnings = report["security_warnings"]
    targets = [w["target"] for w in warnings]

    assert ".gitignore" in targets
    assert ".env" in targets
    assert "local.sqlite3" in targets
    assert any("config.py:1" in t for t in targets)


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


def test_smart_readme_marker_update(tmp_path) -> None:
    """Verify smart_update_readme preserves manual user text outside marker tags."""
    project_dir = tmp_path / "smart_docs"
    project_dir.mkdir()
    (project_dir / "app.py").write_text("print('hello')\n", encoding="utf-8")

    readme_file = project_dir / "README.md"
    readme_file.write_text(
        "# My Custom Title\n\n"
        "Hand-written introduction that must stay intact.\n\n"
        f"{README_START_TAG}\nOld stats\n{README_END_TAG}\n\n"
        "## Custom Footer\nDo not delete this.\n",
        encoding="utf-8",
    )

    report = analyze_repository(str(project_dir))
    _, mode = smart_update_readme(report, str(readme_file))
    updated_text = readme_file.read_text(encoding="utf-8")

    assert mode == "updated_markers"
    assert "# My Custom Title" in updated_text
    assert "Hand-written introduction that must stay intact." in updated_text
    assert "## Custom Footer" in updated_text
    assert "Do not delete this." in updated_text
    assert "Old stats" not in updated_text
    assert "## Language Breakdown" in updated_text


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