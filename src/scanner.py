"""Directory traversal and safe file line generator for multi-language repositories."""

import os
from typing import Generator, Iterable, Optional

from src.exceptions import EmptyRepoError, InvalidRepoPathError

DEFAULT_IGNORED_DIRS: set[str] = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".idea",
    ".vscode",
    "dist",
    "build",
    "bin",
    "obj",
    "output",
}

DEFAULT_IGNORED_FILES: set[str] = {
    ".DS_Store",
    "Thumbs.db",
    "package-lock.json",
    "yarn.lock",
    "poetry.lock",
}


def validate_repo_path(repo_path: str) -> str:
    """Validate and normalize the target repository directory path."""
    cleaned_path = repo_path.strip().strip('"').strip("'")
    if not cleaned_path:
        raise InvalidRepoPathError("Repository path cannot be empty.")

    abs_path = os.path.abspath(cleaned_path)
    if not os.path.exists(abs_path):
        raise InvalidRepoPathError(f"Path does not exist: {abs_path}")
    if not os.path.isdir(abs_path):
        raise InvalidRepoPathError(f"Path is not a directory: {abs_path}")

    return abs_path


def scan_repository_files(
    repo_path: str,
    extra_ignored_dirs: Optional[Iterable[str]] = None,
    extra_ignored_extensions: Optional[Iterable[str]] = None,
) -> list[str]:
    """Recursively collect all valid file paths inside a repository directory."""
    abs_root = validate_repo_path(repo_path)

    ignored_dirs = set(DEFAULT_IGNORED_DIRS)
    if extra_ignored_dirs:
        ignored_dirs.update(d.strip() for d in extra_ignored_dirs if d.strip())

    ignored_exts = {
        ext.strip().lower() if ext.strip().startswith(".") else f".{ext.strip().lower()}"
        for ext in (extra_ignored_extensions or [])
        if ext.strip()
    }

    collected_files: list[str] = []

    for current_root, dirs, files in os.walk(abs_root):
        # Modify dirs in-place so os.walk skips ignored directories completely
        dirs[:] = [
            d for d in dirs
            if d not in ignored_dirs and not d.startswith(".")
        ]

        for filename in files:
            if filename in DEFAULT_IGNORED_FILES or filename.startswith("._"):
                continue

            _, ext = os.path.splitext(filename)
            if ext.lower() in ignored_exts:
                continue

            full_path = os.path.join(current_root, filename)
            collected_files.append(full_path)

    if not collected_files:
        raise EmptyRepoError(f"No scannable files found in: {abs_root}")

    return sorted(collected_files)


def read_file_lines_generator(file_path: str) -> Generator[str, None, None]:
    """Yield lines from a text file lazily, skipping binary or unreadable files."""
    try:
        with open(file_path, "r", encoding="utf-8") as file_obj:
            for line in file_obj:
                yield line
    except (UnicodeDecodeError, PermissionError, OSError):
        # Gracefully stop yielding if the file is binary or inaccessible
        return