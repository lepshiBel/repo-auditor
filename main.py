"""Interactive CLI and non-interactive command-line entry point for RepoAuditor v3.0."""

import argparse
import os
import sys
from typing import Any, Optional

from src.analyzer import analyze_repository
from src.database import compare_with_previous, fetch_recent_audits, save_audit_record
from src.doc_generator import (
    build_audit_report_content,
    build_json_report_content,
    build_readme_content,
    export_to_file,
    load_ignore_rules,
    smart_update_readme,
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
    border = style("=" * 70, Color.CYAN)
    title = style(
        "  REPO-AUDITOR v3.0 | Multi-Language Code, Safety & Docs Analyzer",
        Color.BOLD,
        Color.WHITE,
    )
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
    print(style("-" * 70, Color.DIM))
    print(f"  {style('1.', Color.BOLD, Color.CYAN)} Scan & analyze a repository directory")
    print(f"  {style('2.', Color.BOLD, Color.CYAN)} Load custom ignore rules from a file")
    print(f"  {style('3.', Color.BOLD, Color.CYAN)} View language bars, dependencies & TODO markers")
    print(f"  {style('4.', Color.BOLD, Color.CYAN)} Preview visual project directory tree")
    print(f"  {style('5.', Color.BOLD, Color.CYAN)} Smart-update target README.md (preserves manual sections)")
    print(f"  {style('6.', Color.BOLD, Color.CYAN)} Export standalone README.md to output/")
    print(f"  {style('7.', Color.BOLD, Color.CYAN)} Export technical audit report (.txt) to output/")
    print(f"  {style('8.', Color.BOLD, Color.CYAN)} Export structured audit metrics (.json) to output/")
    print(f"  {style('9.', Color.BOLD, Color.CYAN)} Run Pre-Push Safety Check (secrets, .env, DBs, large files)")
    print(f"  {style('10.', Color.BOLD, Color.CYAN)} View audit history from local SQLite database")
    print(f"  {style('0.', Color.BOLD, Color.RED)} Exit")
    print(style("-" * 70, Color.DIM))


def display_scan_summary(
    report: dict[str, Any],
    delta: Optional[dict[str, Any]],
) -> None:
    """Print a colored summary of the completed repository audit and health score."""
    health = report.get("health", {"grade": "N/A", "score": 0, "tips": []})
    badge = format_grade_badge(health["grade"], health["score"])
    deps = report.get("dependencies", [])
    warnings = report.get("security_warnings", [])

    header_label = style(">>> Audit Summary for", Color.BOLD, Color.CYAN)
    repo_label = style(report["repo_name"], Color.BOLD, Color.WHITE)
    print(f"\n{header_label} {repo_label}")
    print(f"    {style('Path:', Color.DIM):<24} {report['repo_path']}")
    print(f"    {style('Health Score:', Color.DIM):<24} {badge}")
    print(f"    {style('Scanned files:', Color.DIM):<24} {style(str(report['total_files']), Color.BOLD)}")
    print(f"    {style('Code lines (LOC):', Color.DIM):<24} {style(str(report['total_code_lines']), Color.BOLD, Color.GREEN)}")
    print(f"    {style('Comment lines:', Color.DIM):<24} {report['total_comment_lines']} ({report['comment_ratio']}%)")
    print(f"    {style('Blank lines:', Color.DIM):<24} {report['total_blank_lines']}")
    print(f"    {style('Detected stack:', Color.DIM):<24} {style(', '.join(report['tech_stack']) or 'Standard / None', Color.MAGENTA)}")
    print(f"    {style('Packages found:', Color.DIM):<24} {len(deps)}")
    print(f"    {style('TODO markers:', Color.DIM):<24} {len(report['todos'])}")

    safety_status = (
        style("PASSED (0 warnings)", Color.BOLD, Color.GREEN)
        if not warnings
        else style(f"{len(warnings)} warning(s) found (use Option 9)", Color.BOLD, Color.RED)
    )
    print(f"    {style('Pre-Push Safety:', Color.DIM):<24} {safety_status}")

    if health.get("tips"):
        print(f"\n    {style('[Recommendations to improve Health Score]', Color.BOLD, Color.YELLOW)}")
        for tip in health["tips"]:
            print(f"    {style('*', Color.YELLOW)} {tip}")

    if delta:
        progress_title = f"[Progress since {delta['previous_date']}]"
        print(f"\n    {style(progress_title, Color.BOLD, Color.BLUE)}")
        print(
            f"    Files: {delta['files_delta']:+d} | "
            f"LOC: {delta['code_lines_delta']:+d} | "
            f"Comment ratio: {delta['comment_ratio_delta']:+.1f}%"
        )


def display_detailed_breakdown(report: dict[str, Any]) -> None:
    """Print visual language progress bars, manifest dependencies, largest files, and TODOs."""
    title_label = style(">>> Language Breakdown for", Color.BOLD, Color.CYAN)
    print(f"\n{title_label} {style(report['repo_name'], Color.BOLD)}")
    header = f"    {'Language':<18} {'Distribution':<22} {'Share':<7} {'Files':<6} {'LOC':<8}"
    print(style(header, Color.BOLD))
    print("    " + style("-" * 64, Color.DIM))

    for lang in report["languages"]:
        bar = render_progress_bar(lang["percentage"], width=18)
        print(
            f"    {lang['language']:<18} {bar}  {lang['percentage']:>5.1f}%  "
            f"{lang['files']:<6} {lang['code_lines']:<8}"
        )

    deps = report.get("dependencies", [])
    print(f"\n{style('>>> Parsed Manifest Dependencies', Color.BOLD, Color.CYAN)}")
    if deps:
        print(f"    {', '.join(deps)}")
    else:
        print("    No package.json or requirements.txt dependencies found.")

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


def display_safety_warnings(report: dict[str, Any]) -> None:
    """Print detailed Pre-Push Safety Check findings."""
    warnings = report.get("security_warnings", [])
    print(f"\n{style('>>> Pre-Push Safety Audit', Color.BOLD, Color.CYAN)}")
    if not warnings:
        print_success("Repository is clean! No unignored secrets, databases, or oversized files found.")
        return

    for warn in warnings:
        sev = warn["severity"]
        sev_color = Color.RED if sev == "HIGH" else Color.YELLOW if sev == "MEDIUM" else Color.CYAN
        badge = style(f"[{sev}]", Color.BOLD, sev_color)
        print(f"    {badge} {style(warn['target'], Color.WHITE)} -> {warn['message']}")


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


def parse_cli_args() -> argparse.Namespace:
    """Parse optional command-line arguments for one-command automation."""
    parser = argparse.ArgumentParser(
        prog="repo-auditor",
        description="RepoAuditor v3.0 - Multi-language code analyzer, safety auditor, and README generator.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Target repository path to analyze directly (omit to open interactive menu).",
    )
    parser.add_argument(
        "--update-readme",
        action="store_true",
        help="Smart-update README.md inside the target repository using marker tags.",
    )
    parser.add_argument(
        "--check-safety",
        action="store_true",
        help="Run Pre-Push Safety Check and exit with code 1 if HIGH severity issues exist.",
    )
    parser.add_argument(
        "--json",
        dest="json_out",
        default=None,
        help="Export full audit report to the specified JSON file path.",
    )
    parser.add_argument(
        "--tree",
        action="store_true",
        help="Display the visual project directory tree in console output.",
    )
    return parser.parse_args()


def run_cli_batch_mode(args: argparse.Namespace) -> int:
    """Execute a non-interactive audit from command-line flags and return exit code."""
    try:
        report = analyze_repository(args.path)
        delta = compare_with_previous(report)
        record_id = save_audit_record(report)

        display_scan_summary(report, delta)
        print_info(f"Audit record #{record_id} saved to SQLite history.")

        if args.tree:
            display_project_tree(report)

        if args.check_safety:
            display_safety_warnings(report)

        if args.update_readme:
            target_readme = os.path.join(report["repo_path"], "README.md")
            saved_path, mode = smart_update_readme(report, target_readme)
            print_success(f"Target README.md ({mode}) at: {saved_path}")

        if args.json_out:
            json_text = build_json_report_content(report)
            saved_json = export_to_file(json_text, args.json_out)
            print_success(f"JSON report exported to: {saved_json}")

        if args.check_safety:
            high_issues = [
                w for w in report.get("security_warnings", []) if w["severity"] == "HIGH"
            ]
            if high_issues:
                return 1

        return 0
    except RepoAuditorError as app_err:
        print_error(f"[Application Error] {app_err}")
        return 2
    except OSError as os_err:
        print_error(f"[File System Error] {os_err}")
        return 2


def run_interactive_menu() -> None:
    """Run the main interactive CLI loop."""
    current_report: Optional[dict[str, Any]] = None
    custom_dirs: list[str] = []
    custom_exts: list[str] = []

    print_banner()

    while True:
        print_menu(current_report, custom_dirs, custom_exts)
        choice = input(style("Select an option (0-10): ", Color.BOLD)).strip()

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
                default_readme = os.path.join(current_report["repo_path"], "README.md")
                target_path = input(f"Target README.md path [default: {default_readme}]: ").strip()
                if not target_path:
                    target_path = default_readme

                saved_path, mode = smart_update_readme(current_report, target_path)
                print_success(f"README.md ({mode}) at: {saved_path}")

            elif choice == "6":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                default_out = os.path.join("output", f"{current_report['repo_name']}_README.md")
                out_path = input(f"Enter output path [default: {default_out}]: ").strip()
                if not out_path:
                    out_path = default_out

                readme_text = build_readme_content(current_report)
                saved_path = export_to_file(readme_text, out_path)
                print_success(f"Standalone README.md exported to: {saved_path}")

            elif choice == "7":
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

            elif choice == "8":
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

            elif choice == "9":
                if not current_report:
                    print_warning("Please scan a repository first (Option 1).")
                    continue
                display_safety_warnings(current_report)

            elif choice == "10":
                display_audit_history()

            elif choice == "0":
                print(f"\n{style('Exiting RepoAuditor v3.0. Goodbye!', Color.CYAN)}")
                break

            else:
                print_error("Invalid menu option. Please enter a number between 0 and 10.")

        except RepoAuditorError as app_err:
            print_error(f"[Application Error] {app_err}")
        except OSError as os_err:
            print_error(f"[File System Error] {os_err}")
        except KeyboardInterrupt:
            print(f"\n\n{style('Interrupted by user. Exiting RepoAuditor.', Color.YELLOW)}")
            break


def main() -> None:
    """Dispatch between CLI batch arguments and interactive menu mode."""
    args = parse_cli_args()
    if args.path is not None:
        exit_code = run_cli_batch_mode(args)
        sys.exit(exit_code)
    run_interactive_menu()


if __name__ == "__main__":
    main()