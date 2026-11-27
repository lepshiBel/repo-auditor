"""Multi-language code analyzer, stack detector, and metrics calculator."""

import os
from typing import Any

from src.scanner import read_file_lines_generator, scan_repository_files

# Mapping of file extensions to programming/markup language names
LANGUAGE_EXTENSIONS: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript (React)",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (React)",
    ".vue": "Vue",
    ".cs": "C#",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".java": "Java",
    ".kt": "Kotlin",
    ".go": "Go",
    ".rs": "Rust",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".ps1": "PowerShell",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".xml": "XML",
    ".md": "Markdown",
}

# Single-line comment prefixes per language for accurate LOC vs comment counting
COMMENT_PREFIXES: dict[str, tuple[str, ...]] = {
    "Python": ("#",),
    "Shell": ("#",),
    "PowerShell": ("#",),
    "YAML": ("#",),
    "Ruby": ("#",),
    "JavaScript": ("//",),
    "JavaScript (React)": ("//",),
    "TypeScript": ("//",),
    "TypeScript (React)": ("//",),
    "Vue": ("//", "<!--"),
    "C#": ("//",),
    "C++": ("//",),
    "C": ("//",),
    "C/C++ Header": ("//",),
    "C++ Header": ("//",),
    "Java": ("//",),
    "Kotlin": ("//",),
    "Go": ("//",),
    "Rust": ("//",),
    "PHP": ("//", "#"),
    "Swift": ("//",),
    "CSS": ("/*",),
    "SCSS": ("//", "/*"),
    "HTML": ("<!--",),
    "XML": ("<!--",),
    "SQL": ("--",),
}

# Signature files used to automatically infer project frameworks and tooling
STACK_SIGNATURES: dict[str, str] = {
    "requirements.txt": "Python (pip)",
    "pyproject.toml": "Python (Poetry/PEP 621)",
    "pytest.ini": "Pytest",
    "package.json": "Node.js / npm",
    "tsconfig.json": "TypeScript",
    "vite.config.ts": "Vite",
    "vite.config.js": "Vite",
    "vue.config.js": "Vue CLI",
    "angular.json": "Angular",
    "Cargo.toml": "Rust (Cargo)",
    "go.mod": "Go Modules",
    "pom.xml": "Java (Maven)",
    "build.gradle": "Java/Kotlin (Gradle)",
    "CMakeLists.txt": "C/C++ (CMake)",
    "Dockerfile": "Docker",
    "docker-compose.yml": "Docker Compose",
    ".github": "GitHub Actions",
}

TODO_MARKERS: tuple[str, ...] = ("TODO", "FIXME", "HACK", "BUG", "NOTE")


def detect_language(file_path: str) -> str:
    """Detect the programming or markup language based on file extension."""
    _, ext = os.path.splitext(file_path)
    return LANGUAGE_EXTENSIONS.get(ext.lower(), "Other")


def inspect_single_file(file_path: str, repo_root: str) -> dict[str, Any]:
    """Analyze a single file and return line counts, comments, and TODO markers."""
    language = detect_language(file_path)
    prefixes = COMMENT_PREFIXES.get(language, ())
    rel_path = os.path.relpath(file_path, repo_root)

    total_lines = 0
    blank_lines = 0
    comment_lines = 0
    code_lines = 0
    todos: list[dict[str, Any]] = []

    for line_num, raw_line in enumerate(read_file_lines_generator(file_path), start=1):
        total_lines += 1
        stripped = raw_line.strip()

        if not stripped:
            blank_lines += 1
            continue

        if prefixes and stripped.startswith(prefixes):
            comment_lines += 1
        else:
            code_lines += 1

        # Check for TODO / FIXME annotations anywhere in the line
        upper_line = stripped.upper()
        if any(marker in upper_line for marker in TODO_MARKERS):
            todos.append(
                {
                    "file": rel_path,
                    "line": line_num,
                    "text": stripped[:120],
                }
            )

    return {
        "rel_path": rel_path,
        "language": language,
        "total_lines": total_lines,
        "code_lines": code_lines,
        "comment_lines": comment_lines,
        "blank_lines": blank_lines,
        "todos": todos,
    }


def detect_tech_stack(file_paths: list[str], repo_root: str) -> list[str]:
    """Infer frameworks, build tools, and ecosystems from repository filenames."""
    detected: set[str] = set()

    for full_path in file_paths:
        filename = os.path.basename(full_path)
        lower_name = filename.lower()

        if filename in STACK_SIGNATURES:
            detected.add(STACK_SIGNATURES[filename])
        elif lower_name.endswith(".csproj") or lower_name.endswith(".sln"):
            detected.add(".NET / C#")
        elif lower_name.startswith("test_") and lower_name.endswith(".py"):
            detected.add("Pytest")
        elif lower_name.endswith((".ts", ".tsx")):
            detected.add("TypeScript")
        elif lower_name.endswith(".vue"):
            detected.add("Vue")

        # Check parent folder hints such as .github workflows
        rel_parts = os.path.relpath(full_path, repo_root).split(os.sep)
        if ".github" in rel_parts:
            detected.add("GitHub Actions")

    return sorted(detected)


def analyze_repository(
    repo_path: str,
    extra_ignored_dirs: list[str] | None = None,
    extra_ignored_extensions: list[str] | None = None,
) -> dict[str, Any]:
    """Run a full multi-language audit on the given repository directory."""
    file_paths = scan_repository_files(
        repo_path,
        extra_ignored_dirs=extra_ignored_dirs,
        extra_ignored_extensions=extra_ignored_extensions,
    )
    abs_root = os.path.abspath(repo_path.strip().strip('"').strip("'"))
    repo_name = os.path.basename(abs_root)

    file_reports = [inspect_single_file(fp, abs_root) for fp in file_paths]

    total_files = len(file_reports)
    total_lines = sum(item["total_lines"] for item in file_reports)
    total_code_lines = sum(item["code_lines"] for item in file_reports)
    total_comment_lines = sum(item["comment_lines"] for item in file_reports)
    total_blank_lines = sum(item["blank_lines"] for item in file_reports)

    # Aggregate statistics per programming language
    lang_stats: dict[str, dict[str, Any]] = {}
    for report in file_reports:
        lang = report["language"]
        if lang not in lang_stats:
            lang_stats[lang] = {
                "files": 0,
                "total_lines": 0,
                "code_lines": 0,
                "comment_lines": 0,
            }
        lang_stats[lang]["files"] += 1
        lang_stats[lang]["total_lines"] += report["total_lines"]
        lang_stats[lang]["code_lines"] += report["code_lines"]
        lang_stats[lang]["comment_lines"] += report["comment_lines"]

    # Sort languages by code lines descending using lambda
    sorted_languages = sorted(
        lang_stats.items(),
        key=lambda item: item[1]["code_lines"],
        reverse=True,
    )

    language_breakdown: list[dict[str, Any]] = []
    for lang, stats in sorted_languages:
        share = (
            round((stats["code_lines"] / total_code_lines) * 100, 1)
            if total_code_lines > 0
            else 0.0
        )
        language_breakdown.append(
            {
                "language": lang,
                "files": stats["files"],
                "code_lines": stats["code_lines"],
                "comment_lines": stats["comment_lines"],
                "percentage": share,
            }
        )

    # Extract top 5 largest files by code lines
    largest_files = [
        {
            "file": item["rel_path"],
            "language": item["language"],
            "code_lines": item["code_lines"],
        }
        for item in sorted(
            file_reports,
            key=lambda x: x["code_lines"],
            reverse=True,
        )[:5]
    ]

    # Flatten all TODO/FIXME items across the repository
    all_todos = [todo for item in file_reports for todo in item["todos"]]

    # Calculate comment-to-code documentation ratio
    comment_ratio = (
        round((total_comment_lines / total_code_lines) * 100, 1)
        if total_code_lines > 0
        else 0.0
    )

    tech_stack = detect_tech_stack(file_paths, abs_root)

    return {
        "repo_name": repo_name,
        "repo_path": abs_root,
        "total_files": total_files,
        "total_lines": total_lines,
        "total_code_lines": total_code_lines,
        "total_comment_lines": total_comment_lines,
        "total_blank_lines": total_blank_lines,
        "comment_ratio": comment_ratio,
        "tech_stack": tech_stack,
        "languages": language_breakdown,
        "largest_files": largest_files,
        "todos": all_todos,
    }