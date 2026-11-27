"""Directory traversal, .gitignore / global config loader, and safe file line generator."""

import json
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

GLOBAL_CONFIG_PATH: str = os.path.expanduser("~/.repoauditor.json")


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


def load_global_config(config_path: str = GLOBAL_CONFIG_PATH) -> tuple[list[str], list[str]]:
    """Load optional global ignore directories and extensions from ~/.repoauditor.json."""
    if not os.path.isfile(config_path):
        return [], []

    try:
        with open(config_path, "r", encoding="utf-8") as file_obj:
            data = json.load(file_obj)
        if not isinstance(data, dict):
            return [], []

        dirs = [str(item).strip() for item in data.get("ignore_dirs", []) if str(item).strip()]
        exts = [str(item).strip() for item in data.get("ignore_extensions", []) if str(item).strip()]
        return dirs, exts
    except (OSError, json.JSONDecodeError):
        return [], []


def parse_repo_gitignore(repo_root: str) -> tuple[set[str], set[str], set[str]]:
    """Extract basic directory, extension, and filename exclusions from repository .gitignore."""
    gitignore_path = os.path.join(repo_root, ".gitignore")
    ignored_dirs: set[str] = set()
    ignored_exts: set[str] = set()
    ignored_names: set[str] = set()

    if not os.path.isfile(gitignore_path):
        return ignored_dirs, ignored_exts, ignored_names

    try:
        with open(gitignore_path, "r", encoding="utf-8") as file_obj:
            for raw_line in file_obj:
                line = raw_line.strip()
                if not line or line.startswith("#") or line.startswith("!"):
                    continue

                normalized = line.lstrip("/")
                if normalized.endswith("/"):
                    dir_name = normalized.rstrip("/")
                    if dir_name and "/" not in dir_name:
                        ignored_dirs.add(dir_name)
                elif normalized.startswith("*.") and "/" not in normalized:
                    ext_name = normalized[1:].lower()
                    if ext_name:
                        ignored_exts.add(ext_name)
                elif "/" not in normalized and "*" not in normalized:
                    ignored_names.add(normalized)
    except OSError:
        pass

    return ignored_dirs, ignored_exts, ignored_names


def scan_repository_files(
    repo_path: str,
    extra_ignored_dirs: Optional[Iterable[str]] = None,
    extra_ignored_extensions: Optional[Iterable[str]] = None,
    use_gitignore: bool = True,
    global_config_path: str = GLOBAL_CONFIG_PATH,
) -> list[str]:
    """Recursively collect all valid source files inside a repository directory."""
    abs_root = validate_repo_path(repo_path)

    ignored_dirs = set(DEFAULT_IGNORED_DIRS)
    ignored_files = set(DEFAULT_IGNORED_FILES)
    ignored_exts: set[str] = set()

    # 1. Apply global user config (~/.repoauditor.json) if present
    global_dirs, global_exts = load_global_config(global_config_path)
    ignored_dirs.update(global_dirs)
    for ext in global_exts:
        cleaned = ext.strip().lower()
        if cleaned:
            ignored_exts.add(cleaned if cleaned.startswith(".") else f".{cleaned}")

    # 2. Apply local repository .gitignore rules if enabled
    if use_gitignore:
        gi_dirs, gi_exts, gi_names = parse_repo_gitignore(abs_root)
        ignored_dirs.update(gi_dirs)
        ignored_exts.update(gi_exts)
        ignored_files.update(gi_names)

    # 3. Apply explicit runtime exclusions passed via CLI or config menu
    if extra_ignored_dirs:
        ignored_dirs.update(d.strip() for d in extra_ignored_dirs if d.strip())

    for ext in extra_ignored_extensions or []:
        cleaned = ext.strip().lower()
        if cleaned:
            ignored_exts.add(cleaned if cleaned.startswith(".") else f".{cleaned}")

    collected_files: list[str] = []

    for current_root, dirs, files in os.walk(abs_root):
        dirs[:] = [
            d for d in dirs
            if d not in ignored_dirs and not d.startswith(".")
        ]

        for filename in files:
            if filename in ignored_files or filename.startswith("._"):
                continue

            _, ext = os.path.splitext(filename)
            if ext.lower() in ignored_exts:
                continue

            full_path = os.path.join(current_root, filename)
            collected_files.append(full_path)

    if not collected_files:
        raise EmptyRepoError(f"No scannable files found in: {abs_root}")

    return sorted(collected_files)


def scan_workspace_for_safety(repo_path: str) -> list[str]:
    """Walk all non-.git and non-.venv files to inspect for risky artifacts before git push."""
    abs_root = validate_repo_path(repo_path)
    heavy_env_dirs = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
    all_files: list[str] = []

    for current_root, dirs, files in os.walk(abs_root):
        dirs[:] = [d for d in dirs if d not in heavy_env_dirs]
        for filename in files:
            all_files.append(os.path.join(current_root, filename))

    return sorted(all_files)


def read_file_lines_generator(file_path: str) -> Generator[str, None, None]:
    """Yield lines from a text file lazily, skipping binary or unreadable files."""
    try:
        with open(file_path, "r", encoding="utf-8") as file_obj:
            for line in file_obj:
                yield line
    except (UnicodeDecodeError, PermissionError, OSError):
        return