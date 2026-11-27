"""Local SQLite storage for repository audit history and progress comparison."""

import os
import sqlite3
from datetime import datetime
from typing import Any, Optional

DEFAULT_DB_PATH = os.path.join("data", "audit_history.db")


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Create a SQLite connection and ensure the parent directory exists."""
    parent_dir = os.path.dirname(db_path)
    if parent_dir:
        os.makedirs(parent_dir, exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_database(db_path: str = DEFAULT_DB_PATH) -> None:
    """Create the audit_history table if it does not already exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scanned_at TEXT NOT NULL,
                repo_name TEXT NOT NULL,
                repo_path TEXT NOT NULL,
                total_files INTEGER NOT NULL,
                total_code_lines INTEGER NOT NULL,
                total_comment_lines INTEGER NOT NULL,
                comment_ratio REAL NOT NULL,
                primary_language TEXT NOT NULL,
                tech_stack TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_audit_record(
    report: dict[str, Any],
    db_path: str = DEFAULT_DB_PATH,
) -> int:
    """Insert a completed repository audit summary into SQLite and return its row ID."""
    init_database(db_path)

    scanned_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    languages = report.get("languages", [])
    primary_language = languages[0]["language"] if languages else "Unknown"
    tech_stack_str = ", ".join(report.get("tech_stack", [])) or "None"

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO audit_history (
                scanned_at,
                repo_name,
                repo_path,
                total_files,
                total_code_lines,
                total_comment_lines,
                comment_ratio,
                primary_language,
                tech_stack
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scanned_at,
                report["repo_name"],
                report["repo_path"],
                report["total_files"],
                report["total_code_lines"],
                report["total_comment_lines"],
                report["comment_ratio"],
                primary_language,
                tech_stack_str,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def fetch_recent_audits(
    limit: int = 10,
    db_path: str = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Retrieve the most recent audit records from SQLite."""
    init_database(db_path)

    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, scanned_at, repo_name, repo_path, total_files,
                   total_code_lines, comment_ratio, primary_language, tech_stack
            FROM audit_history
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    return [dict(row) for row in rows]


def compare_with_previous(
    report: dict[str, Any],
    db_path: str = DEFAULT_DB_PATH,
) -> Optional[dict[str, Any]]:
    """Compare current audit metrics with the most recent prior scan of the same repo."""
    init_database(db_path)

    with get_connection(db_path) as conn:
        previous = conn.execute(
            """
            SELECT scanned_at, total_files, total_code_lines, comment_ratio
            FROM audit_history
            WHERE repo_path = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (report["repo_path"],),
        ).fetchone()

    if not previous:
        return None

    return {
        "previous_date": previous["scanned_at"],
        "files_delta": report["total_files"] - previous["total_files"],
        "code_lines_delta": report["total_code_lines"] - previous["total_code_lines"],
        "comment_ratio_delta": round(
            report["comment_ratio"] - previous["comment_ratio"], 1
        ),
    }