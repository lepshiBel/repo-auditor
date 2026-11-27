"""File I/O module for custom ignore rules, smart README updates, and report exports."""

import json
import os
from datetime import datetime
from typing import Any

from src.exceptions import ConfigFormatError

README_START_TAG = "<!-- REPO-AUDITOR:START -->"
README_END_TAG = "<!-- REPO-AUDITOR:END -->"


def load_ignore_rules(config_path: str) -> tuple[list[str], list[str]]:
    """Read custom ignored directories and extensions from a text configuration file."""
    cleaned_path = config_path.strip().strip('"').strip("'")
    if not cleaned_path or not os.path.isfile(cleaned_path):
        raise ConfigFormatError(f"Configuration file not found: {cleaned_path}")

    extra_dirs: list[str] = []
    extra_exts: list[str] = []

    try:
        with open(cleaned_path, "r", encoding="utf-8") as file_obj:
            for line_num, raw_line in enumerate(file_obj, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue

                if line.startswith("dir:"):
                    dir_name = line[4:].strip()
                    if not dir_name:
                        raise ConfigFormatError(f"Empty directory rule at line {line_num}.")
                    extra_dirs.append(dir_name)
                elif line.startswith("ext:"):
                    ext_name = line[4:].strip()
                    if not ext_name:
                        raise ConfigFormatError(f"Empty extension rule at line {line_num}.")
                    extra_exts.append(ext_name)
                else:
                    raise ConfigFormatError(
                        f"Invalid rule syntax at line {line_num}: '{line}'. "
                        "Expected 'dir:<name>' or 'ext:<extension>'."
                    )
    except OSError as exc:
        raise ConfigFormatError(f"Unable to read configuration file: {exc}") from exc

    return extra_dirs, extra_exts


def _infer_quickstart_commands(primary_language: str, tech_stack: list[str]) -> str:
    """Generate language-appropriate setup and run instructions for the README."""
    stack_set = set(tech_stack)

    if primary_language == "Python" or "Python (pip)" in stack_set:
        return (
            "```bash\n"
            "python -m venv .venv\n"
            "source .venv/bin/activate  # On Windows: .venv\\Scripts\\activate\n"
            "pip install -r requirements.txt\n"
            "python main.py\n"
            "```"
        )
    if primary_language in {"TypeScript", "JavaScript", "Vue", "Svelte"} or "Node.js / npm" in stack_set:
        return (
            "```bash\n"
            "npm install\n"
            "npm run dev\n"
            "```"
        )
    if primary_language == "C#" or ".NET / C#" in stack_set:
        return (
            "```bash\n"
            "dotnet restore\n"
            "dotnet run\n"
            "```"
        )
    if primary_language == "Rust" or "Rust (Cargo)" in stack_set:
        return (
            "```bash\n"
            "cargo build\n"
            "cargo run\n"
            "```"
        )
    if primary_language == "Go" or "Go Modules" in stack_set:
        return (
            "```bash\n"
            "go mod tidy\n"
            "go run .\n"
            "```"
        )
    if primary_language == "Dart" or "Flutter / Dart" in stack_set:
        return (
            "```bash\n"
            "flutter pub get\n"
            "flutter run\n"
            "```"
        )

    return (
        "```bash\n"
        "# Clone the repository and open it in your preferred IDE\n"
        "git clone <repository-url>\n"
        "```"
    )


def build_readme_stats_block(report: dict[str, Any]) -> str:
    """Build the auto-managed Markdown metrics block wrapped in RepoAuditor marker tags."""
    languages = report.get("languages", [])
    tech_stack = report.get("tech_stack", [])
    dependencies = report.get("dependencies", [])
    largest_files = report.get("largest_files", [])
    health = report.get("health", {"grade": "N/A", "score": 0})
    tree_diagram = report.get("directory_tree", "")
    primary_lang = languages[0]["language"] if languages else "Unknown"
    generated_date = datetime.now().strftime("%Y-%m-%d")

    lines: list[str] = [
        README_START_TAG,
        f"> Auto-updated by **RepoAuditor v3.0** on {generated_date}.",
        "",
        "## Overview",
        "",
        f"- **Primary Language:** {primary_lang}",
        f"- **Repository Health:** Grade {health['grade']} ({health['score']}/100)",
        f"- **Total Scanned Files:** {report['total_files']}",
        f"- **Lines of Code (LOC):** {report['total_code_lines']}",
        f"- **Documentation / Comment Ratio:** {report['comment_ratio']}%",
        "",
        "## Detected Tech Stack & Dependencies",
        "",
    ]

    if tech_stack:
        lines.append(f"- **Tooling & Frameworks:** {', '.join(tech_stack)}")
    if dependencies:
        lines.append(f"- **Manifest Packages:** {', '.join(dependencies)}")
    if not tech_stack and not dependencies:
        lines.append("- Standard / No framework signature files detected")

    if tree_diagram:
        lines.extend(
            [
                "",
                "## Project Structure",
                "",
                "```text",
                tree_diagram,
                "```",
            ]
        )

    lines.extend(
        [
            "",
            "## Language Breakdown",
            "",
            "| Language | Files | Code Lines | Comment Lines | Share |",
            "| :--- | :---: | :---: | :---: | :---: |",
        ]
    )

    for lang in languages:
        lines.append(
            f"| {lang['language']} | {lang['files']} | {lang['code_lines']} | "
            f"{lang['comment_lines']} | {lang['percentage']}% |"
        )

    lines.extend(
        [
            "",
            "## Key Modules & Largest Files",
            "",
        ]
    )

    for file_info in largest_files:
        lines.append(
            f"- `{file_info['file']}` ({file_info['language']} — {file_info['code_lines']} LOC)"
        )

    lines.extend(
        [
            "",
            "## Quick Start",
            "",
            _infer_quickstart_commands(primary_lang, tech_stack),
            README_END_TAG,
        ]
    )

    return "\n".join(lines)


def build_readme_content(report: dict[str, Any]) -> str:
    """Generate a complete Markdown README.md with title header and tagged stats block."""
    repo_name = report["repo_name"]
    stats_block = build_readme_stats_block(report)
    return f"# {repo_name}\n\n{stats_block}\n"


def smart_update_readme(report: dict[str, Any], target_readme_path: str) -> tuple[str, str]:
    """Safely update an existing README.md via marker tags without overwriting manual sections."""
    cleaned_path = target_readme_path.strip().strip('"').strip("'")
    if not cleaned_path:
        raise OSError("Target README path cannot be empty.")

    abs_path = os.path.abspath(cleaned_path)
    stats_block = build_readme_stats_block(report)

    if not os.path.isfile(abs_path):
        full_content = build_readme_content(report)
        export_to_file(full_content, abs_path)
        return abs_path, "created"

    with open(abs_path, "r", encoding="utf-8") as file_obj:
        existing_text = file_obj.read()

    start_idx = existing_text.find(README_START_TAG)
    end_idx = existing_text.find(README_END_TAG)

    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        end_idx += len(README_END_TAG)
        updated_text = existing_text[:start_idx] + stats_block + existing_text[end_idx:]
        mode = "updated_markers"
    else:
        separator = "\n\n" if existing_text.endswith("\n") else "\n\n"
        updated_text = existing_text.rstrip() + separator + stats_block + "\n"
        mode = "appended_block"

    export_to_file(updated_text, abs_path)
    return abs_path, mode


def build_audit_report_content(report: dict[str, Any]) -> str:
    """Generate a detailed plain-text technical audit report including TODOs and safety checks."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    todos = report.get("todos", [])
    security_warnings = report.get("security_warnings", [])
    dependencies = report.get("dependencies", [])
    health = report.get("health", {"grade": "N/A", "score": 0, "tips": []})

    lines: list[str] = [
        "=" * 64,
        f"REPOSITORY AUDIT REPORT: {report['repo_name']}",
        f"Generated at: {timestamp}",
        f"Target path:  {report['repo_path']}",
        "=" * 64,
        "",
        "1. SUMMARY METRICS & HEALTH SCORE",
        f"   - Health Score:        Grade {health['grade']} ({health['score']}/100)",
        f"   - Total files:         {report['total_files']}",
        f"   - Total lines:         {report['total_lines']}",
        f"   - Code lines (LOC):    {report['total_code_lines']}",
        f"   - Comment lines:       {report['total_comment_lines']}",
        f"   - Blank lines:         {report['total_blank_lines']}",
        f"   - Comment ratio:       {report['comment_ratio']}%",
        f"   - Detected stack:      {', '.join(report['tech_stack']) or 'None'}",
        f"   - Dependencies:        {', '.join(dependencies) or 'None'}",
        "",
        "2. LANGUAGE DISTRIBUTION",
    ]

    for lang in report.get("languages", []):
        lines.append(
            f"   - {lang['language']:<20} | Files: {lang['files']:<3} | "
            f"LOC: {lang['code_lines']:<6} | Share: {lang['percentage']}%"
        )

    lines.extend(["", f"3. PRE-PUSH SAFETY CHECK ({len(security_warnings)} warnings)"])
    if security_warnings:
        for warn in security_warnings:
            lines.append(f"   - [{warn['severity']}] {warn['target']}: {warn['message']}")
    else:
        lines.append("   - Passed! No unignored secrets, DBs, or oversized files detected.")

    lines.extend(["", f"4. ACTION ITEMS & TODO MARKERS ({len(todos)} found)"])
    if todos:
        for item in todos:
            lines.append(f"   - [{item['file']}:{item['line']}] {item['text']}")
    else:
        lines.append("   - No TODO/FIXME markers found.")

    lines.append("")
    return "\n".join(lines)


def build_json_report_content(report: dict[str, Any]) -> str:
    """Serialize the full audit report dictionary into a formatted JSON string."""
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        **report,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def export_to_file(content: str, output_path: str) -> str:
    """Write generated documentation or report text to disk and return its absolute path."""
    cleaned_path = output_path.strip().strip('"').strip("'")
    if not cleaned_path:
        raise OSError("Output file path cannot be empty.")

    abs_path = os.path.abspath(cleaned_path)
    parent_dir = os.path.dirname(abs_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    with open(abs_path, "w", encoding="utf-8") as file_obj:
        file_obj.write(content)

    return abs_path