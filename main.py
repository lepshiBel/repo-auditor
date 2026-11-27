"""Interactive CLI entry point for RepoAuditor."""

import os
from typing import Any, Optional

from src.analyzer import analyze_repository
from src.database import compare_with_previous, fetch_recent_audits, save_audit_record
from src.doc_generator import (
    build_audit_report_content,
    build_readme_content,
    export_to_file,
    load_ignore_rules,
)
from src.exceptions import RepoAuditorError


def print_banner() -> None:
    """Display the application header."""
    print("\n" + "=" * 62)
    print("  REPO-AUDITOR v1.0 | Multi-Language Code & Docs Analyzer")
    print("=" * 62)


def print_menu(
    current_report: Optional[dict[str, Any]],
    custom_dirs: list[str],
    custom_exts: list[str],
) -> None:
    """Display the interactive CLI menu and current session status."""
    active_repo = current_report["repo_name"] if current_report else "None"
    rules_count = len(custom_dirs) + len(custom_exts)

    print(f"\n[Active Audit: {active_repo} | Custom Ignore Rules: {rules_count}]")
    print("-" * 62)
    print("  1. Scan & analyze a repository directory")
    print("  2. Load custom ignore rules from a file")
    print("  3. View detailed language breakdown & TODO markers")
    print("  4. Export generated README.md to a file")
    print("  5. Export full technical audit report (.txt) to a file")
    print("  6. View audit history from local SQLite database")
    print("  0. Exit")
    print("-" * 62)


def display_scan_summary(
    report: dict[str, Any],
    delta: Optional[dict[str, Any]],
) -> None:
    """Print a concise summary of the completed repository audit."""
    print(f"\n>>> Audit Summary for '{report['repo_name']}'")
    print(f"    Path:            {report['repo_path']}")
    print(f"    Scanned files:   {report['total_files']}")
    print(f"    Code lines:      {report['total_code_lines']}")
    print(f"    Comment lines:   {report['total_comment_lines']} ({report['comment_ratio']}%)")
    print(f"    Blank lines:     {report['total_blank_lines']}")
    print(f"    Detected stack:  {', '.join(report['tech_stack']) or 'Standard / None'}")
    print(f"    TODO markers:    {len(report['todos'])}")

    if delta:
        print(f"\n    [Progress since {delta['previous_date']}]")
        print(
            f"    Files: {delta['files_delta']:+d} | "
            f"LOC: {delta['code_lines_delta']:+d} | "
            f"Comment ratio: {delta['comment_ratio_delta']:+.1f}%"
        )


def display_detailed_breakdown(report: dict[str, Any]) -> None:
    """Print language distribution table, largest files, and TODO markers."""
    print(f"\n>>> Language Breakdown for '{report['repo_name']}'")
    print(f"    {'Language':<20} {'Files':<8} {'LOC':<10} {'Comments':<10} {'Share':<8}")
    print("    " + "-" * 56)

    for lang in report["languages"]:
        print(
            f"    {lang['language']:<20} {lang['files']:<8} "
            f"{lang['code_lines']:<10} {lang['comment_lines']:<10} {lang['percentage']}%"
        )

    print("\n>>> Top Largest Files")
    for idx, item in enumerate(report["largest_files"], start=1):
        print(f"    {idx}. {item['file']} ({item['language']} - {item['code_lines']} LOC)")

    todos = report["todos"]
    print(f"\n>>> TODO / FIXME Markers ({len(todos)} found)")
    if not todos:
        print("    No TODO/FIXME annotations detected.")
    else:
        for item in todos[:15]:
            print(f"    - [{item['file']}:{item['line']}] {item['text']}")
        if len(todos) > 15:
            print(f"    ... and {len(todos) - 15} more items.")


def display_audit_history() -> None:
    """Fetch and print recent audit records stored in SQLite."""
    records = fetch_recent_audits(limit=10)
    if not records:
        print("\n[Info] Audit history database is currently empty.")
        return

    print("\n>>> Recent Repository Audits (SQLite)")
    print(f"    {'ID':<4} {'Date':<20} {'Repository':<20} {'Files':<7} {'LOC':<8} {'Primary Lang'}")
    print("    " + "-" * 78)
    for row in records:
        print(
            f"    {row['id']:<4} {row['scanned_at']:<20} {row['repo_name'][:19]:<20} "
            f"{row['total_files']:<7} {row['total_code_lines']:<8} {row['primary_language']}"
        )


def main() -> None:
    """Run the main interactive CLI loop."""
    current_report: Optional[dict[str, Any]] = None
    custom_dirs: list[str] = []
    custom_exts: list[str] = []

    print_banner()

    while True:
        print_menu(current_report, custom_dirs, custom_exts)
        choice = input("Select an option (0-6): ").strip()

        try:
            if choice == "1":
                raw_path = input("Enter repository directory path (or '.' for current): ")
                report = analyze_repository(
                    raw_path,
                    extra_ignored_dirs=custom_dirs,
                    extra_ignored_extensions=custom_exts,
                )
                delta = compare_with_previous(report)
                record_id = save_audit_record(report)
                current_report = report

                display_scan_summary(report, delta)
                print(f"\n[Saved] Audit record #{record_id} stored in local SQLite database.")

            elif choice == "2":
                cfg_path = input(
                    "Enter ignore config path [default: data/sample_ignore.txt]: "
                ).strip()
                if not cfg_path:
                    cfg_path = os.path.join("data", "sample_ignore.txt")

                loaded_dirs, loaded_exts = load_ignore_rules(cfg_path)
                custom_dirs = loaded_dirs
                custom_exts = loaded_exts
                print(
                    f"\n[Success] Loaded {len(custom_dirs)} directory rules and "
                    f"{len(custom_exts)} extension rules."
                )

            elif choice == "3":
                if not current_report:
                    print("\n[Warning] Please scan a repository first (Option 1).")
                    continue
                display_detailed_breakdown(current_report)

            elif choice == "4":
                if not current_report:
                    print("\n[Warning] Please scan a repository first (Option 1).")
                    continue
                default_out = os.path.join("output", f"{current_report['repo_name']}_README.md")
                out_path = input(f"Enter output path [default: {default_out}]: ").strip()
                if not out_path:
                    out_path = default_out

                readme_text = build_readme_content(current_report)
                saved_path = export_to_file(readme_text, out_path)
                print(f"\n[Success] README.md exported to: {saved_path}")

            elif choice == "5":
                if not current_report:
                    print("\n[Warning] Please scan a repository first (Option 1).")
                    continue
                default_out = os.path.join("output", f"{current_report['repo_name']}_AUDIT.txt")
                out_path = input(f"Enter output path [default: {default_out}]: ").strip()
                if not out_path:
                    out_path = default_out

                audit_text = build_audit_report_content(current_report)
                saved_path = export_to_file(audit_text, out_path)
                print(f"\n[Success] Technical audit report exported to: {saved_path}")

            elif choice == "6":
                display_audit_history()

            elif choice == "0":
                print("\nExiting RepoAuditor. Goodbye!")
                break

            else:
                print("\n[Error] Invalid menu option. Please enter a number between 0 and 6.")

        except RepoAuditorError as app_err:
            print(f"\n[Application Error] {app_err}")
        except OSError as os_err:
            print(f"\n[File System Error] {os_err}")
        except KeyboardInterrupt:
            print("\n\nInterrupted by user. Exiting RepoAuditor.")
            break


if __name__ == "__main__":
    main()