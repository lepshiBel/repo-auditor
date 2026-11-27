"""Interactive CLI entry point for RepoAuditor v2.0."""

import os
from typing import Any, Optional

from src.analyzer import analyze_repository
from src.database import compare_with_previous, fetch_recent_audits, save_audit_record
from src.doc_generator import (
    build_audit_report_content,
    build_json_report_content,
    build_readme_content,
    export_to_file,
    load_ignore_rules,
)
from src.exceptions import RepoAuditorError
from src.ui import (
    Color,
    format_grade_badge,
    print_error,
    print_info,
    print_success,
    print_warning,
    render_progress_bar,
    style,
)


def print_banner() -> None:
    """Display the colored application header."""
    border = style("=" * 68, Color.CYAN)
    title = style("  REPO-AUDITOR v2.0 | Multi-Language Code, Health & Docs Analyzer", Color.BOLD, Color.WHITE)
    print(f"\n{border}\n{title}\n{border}")


def print_menu(
    current_report: Optional[dict[str, Any]],
    custom_dirs: list[str],
    custom_exts: list[str],
) -> None:
    """Display the interactive CLI menu and current session status."""
    active_repo = (
        style(current_report["repo_name"], Color.BOLD, Color.GREEN)
        if current_report
        else style("None", Color.DIM)
    )
    rules_count = style(str(len(custom_dirs) + len(custom_exts)), Color.BOLD, Color.CYAN)

    print(f"\n[Active Audit: {active_repo} | Custom Ignore Rules: {rules_count}]")
    print(style("-" * 68, Color.DIM))
    print(f"  {style('1.', Color.BOLD, Color.CYAN)} Scan & analyze a repository directory")
    print(f"  {style('2.', Color.BOLD, Color.CYAN)} Load custom ignore rules from a file")
    print(f"  {style('3.', Color.BOLD, Color.CYAN)} View language bars, largest files & TODO markers")
    print(f"  {style('4.', Color.BOLD, Color.CYAN)} Preview visual project directory tree")
    print(f"  {style('5.', Color.BOLD, Color.CYAN)} Export generated README.md to a file")
    print(f"  {style('6.', Color.BOLD, Color.CYAN)} Export technical audit report (.txt) to a file")
    print(f"  {style('7.', Color.BOLD, Color.CYAN)} Export structured audit metrics (.json) to a file")
    print(f"  {style('8.', Color.BOLD, Color.CYAN)} View audit history from local SQLite database")
    print(f"  {style('0.', Color.BOLD, Color.RED)} Exit")
    print(style("-" * 68, Color.DIM))


def display_scan_summary(
    report: dict[str, Any],
    delta: Optional[dict[str, Any]],
) -> None:
    """Print a colored summary of the completed repository audit and health score."""
    health = report.get("health", {"grade": "N/A", "score": 0, "tips": []})
    badge = format_grade_badge(health["grade"], health["score"])

    print(f"\n{style('>>> Audit Summary for', Color.BOLD, Color.CYAN)} {style(report['repo_name'], Color.BOLD, Color.WHITE)}")
    print(f"    {style('Path:', Color.DIM):<24} {report['repo_path']}")
    print(f"    {style('Health Score:', Color.DIM):<24} {badge}")
    print(f"    {style('Scanned files:', Color.DIM):<24} {style(str(report['total_files']), Color.BOLD)}")
    print(f"    {style('Code lines (LOC):', Color.DIM):<24} {style(str(report['total_code_lines']), Color.BOLD, Color.GREEN)}")
    print(f"    {style('Comment lines:', Color.DIM):<24} {report['total_comment_lines']} ({report['comment_ratio']}%)")
    print(f"    {style('Blank lines:', Color.DIM):<24} {report['total_blank_lines']}")
    print(f"    {style('Detected stack:', Color.DIM):<24} {style(', '.join(report['tech_stack']) or 'Standard / None', Color.MAGENTA)}")
    print(f"    {style('TODO markers:', Color.DIM):<24} {len(report['todos'])}")

    if health.get("tips"):
        print(f"\n    {style('[Recommendations to improve Health Score]', Color.BOLD, Color.YELLOW)}")
        for tip in health["tips"]:
            print(f"    {style('*', Color.YELLOW)} {tip}")

    if delta:
        if delta:
            progress_title = f"[Progress since {delta['previous_date']}]"
            print(f"\n    {style(progress_title, Color.BOLD, Color.BLUE)}")
        print(
            f"    Files: {delta['files_delta']:+d} | "
            f"LOC: {delta['code_lines_delta']:+d} | "
            f"Comment ratio: {delta['comment_ratio_delta']:+.1f}%"
        )


def display_detailed_breakdown(report: dict[str, Any]) -> None:
    """Print visual language progress bars, largest files, and TODO markers."""
    print(f"\n{style('>>> Language Breakdown for', Color.BOLD, Color.CYAN)} {style(report['repo_name'], Color.BOLD)}")
    header = f"    {'Language':<18} {'Distribution':<22} {'Share':<7} {'Files':<6} {'LOC':<8}"
    print(style(header, Color.BOLD))
    print("    " + style("-" * 64, Color.DIM))

    for lang in report["languages"]:
        bar = render_progress_bar(lang["percentage"], width=18)
        print(
            f"    {lang['language']:<18} {bar}  {lang['percentage']:>5.1f}%  "
            f"{lang['files']:<6} {lang['code_lines']:<8}"
        )

    print(f"\n{style('>>> Top Largest Files', Color.BOLD, Color.CYAN)}")
    for idx, item in enumerate(report["largest_files"], start=1):
        print(f"    {idx}. {style(item['file'], Color.WHITE)} ({item['language']} - {item['code_lines']} LOC)")

    todos = report["todos"]
    todos_title = f">>> TODO / FIXME Markers ({len(todos)} found)"
    print(f"\n{style(todos_title, Color.BOLD, Color.CYAN)}")
    if not todos:
        print("    No TODO/FIXME annotations detected.")
    else:
        for item in todos[:15]:
            loc_tag = style(f"[{item['file']}:{item['line']}]", Color.YELLOW)
            print(f"    - {loc_tag} {item['text']}")
        if len(todos) > 15:
            print(f"    ... and {len(todos) - 15} more items.")


def display_project_tree(report: dict[str, Any]) -> None:
    """Print the ASCII directory tree diagram of the scanned repository."""
    print(f"\n{style('>>> Project Structure Tree', Color.BOLD, Color.CYAN)}\n")
    print(style(report.get("directory_tree", ""), Color.WHITE))


def display_audit_history() -> None:
    """Fetch and print recent audit records stored in SQLite."""
    records = fetch_recent_audits(limit=10)
    if not records:
        print_info("Audit history database is currently empty.")
        return

    print(f"\n{style('>>> Recent Repository Audits (SQLite)', Color.BOLD, Color.CYAN)}")
    header = f"    {'ID':<4} {'Date':<20} {'Repository':<20} {'Files':<7} {'LOC':<8} {'Primary Lang'}"
    print(style(header, Color.BOLD))
    print("    " + style("-" * 78, Color.DIM))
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
        choice = input(style("Select an option (0-8): ", Color.BOLD)).strip()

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
                print_success(f"Audit record #{record_id} stored in local SQLite database.")

            elif choice == "2":
                cfg_path = input(
                    "Enter ignore config path [default: data/sample_ignore.txt]: "
                ).strip()
                if not cfg_path:
                    cfg_path = os.path.join("data", "sample_ignore.txt")

                loaded_dirs, loaded_exts = load_ignore_rules(cfg_path)
                custom_dirs = loaded_dirs
                custom_exts = loaded_exts
                print_success(
                    f"Loaded {len(custom_dirs)} directory rules and "
                    f"{len(custom_exts)} extension rules."
                )

            elif choice == "3":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                display_detailed_breakdown(current_report)

            elif choice == "4":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                display_project_tree(current_report)

            elif choice == "5":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                default_out = os.path.join("output", f"{current_report['repo_name']}_README.md")
                out_path = input(f"Enter output path [default: {default_out}]: ").strip()
                if not out_path:
                    out_path = default_out

                readme_text = build_readme_content(current_report)
                saved_path = export_to_file(readme_text, out_path)
                print_success(f"README.md exported to: {saved_path}")

            elif choice == "6":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                default_out = os.path.join("output", f"{current_report['repo_name']}_AUDIT.txt")
                out_path = input(f"Enter output path [default: {default_out}]: ").strip()
                if not out_path:
                    out_path = default_out

                audit_text = build_audit_report_content(current_report)
                saved_path = export_to_file(audit_text, out_path)
                print_success(f"Technical audit report exported to: {saved_path}")

            elif choice == "7":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                default_out = os.path.join("output", f"{current_report['repo_name']}_AUDIT.json")
                out_path = input(f"Enter output path [default: {default_out}]: ").strip()
                if not out_path:
                    out_path = default_out

                json_text = build_json_report_content(current_report)
                saved_path = export_to_file(json_text, out_path)
                print_success(f"Structured JSON report exported to: {saved_path}")

            elif choice == "8":
                display_audit_history()

            elif choice == "0":
                print(f"\n{style('Exiting RepoAuditor v2.0. Goodbye!', Color.CYAN)}")
                break

            else:
                print_error("Invalid menu option. Please enter a number between 0 and 8.")

        except RepoAuditorError as app_err:
            print_error(f"[Application Error] {app_err}")
        except OSError as os_err:
            print_error(f"[File System Error] {os_err}")
        except KeyboardInterrupt:
            print(f"\n\n{style('Interrupted by user. Exiting RepoAuditor.', Color.YELLOW)}")
            break


if __name__ == "__main__":
    main()