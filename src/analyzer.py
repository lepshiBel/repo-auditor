"""Multi-language code analyzer, stack detector, health scorer, and tree builder."""

import os
from typing import Any, Optional

from src.scanner import read_file_lines_generator, scan_repository_files

# Expanded mapping of 55+ file extensions to programming/markup languages
LANGUAGE_EXTENSIONS: dict[str, str] = {
    ".py": "Python",
    ".pyw": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript (React)",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (React)",
    ".vue": "Vue",
    ".svelte": "Svelte",
    ".astro": "Astro",
    ".cs": "C#",
    ".fs": "F#",
    ".vb": "Visual Basic",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".java": "Java",
    ".kt": "Kotlin",
    ".kts": "Kotlin",
    ".scala": "Scala",
    ".groovy": "Groovy",
    ".go": "Go",
    ".rs": "Rust",
    ".php": "PHP",
    ".rb": "Ruby",
    ".swift": "Swift",
    ".dart": "Dart",
    ".lua": "Lua",
    ".r": "R",
    ".pl": "Perl",
    ".ex": "Elixir",
    ".exs": "Elixir",
    ".hs": "Haskell",
    ".jl": "Julia",
    ".asm": "Assembly",
    ".s": "Assembly",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".sass": "Sass",
    ".less": "Less",
    ".sql": "SQL",
    ".graphql": "GraphQL",
    ".gql": "GraphQL",
    ".proto": "Protobuf",
    ".sh": "Shell",
    ".bash": "Shell",
    ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".bat": "Batch",
    ".tf": "Terraform",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".ini": "INI",
    ".xml": "XML",
    ".md": "Markdown",
}

# Single-line comment prefixes per language for accurate LOC vs comment counting
COMMENT_PREFIXES: dict[str, tuple[str, ...]] = {
    "Python": ("#",),
    "Shell": ("#",),
    "PowerShell": ("#",),
    "YAML": ("#",),
    "TOML": ("#",),
    "INI": (";", "#"),
    "Ruby": ("#",),
    "Perl": ("#",),
    "R": ("#",),
    "Elixir": ("#",),
    "Julia": ("#",),
    "Terraform": ("#", "//"),
    "JavaScript": ("//",),
    "JavaScript (React)": ("//",),
    "TypeScript": ("//",),
    "TypeScript (React)": ("//",),
    "Vue": ("//",),
    "Svelte": ("//",),
    "Astro": ("//",),
    "C#": ("//",),
    "F#": ("//",),
    "C++": ("//",),
    "C": ("//",),
    "C/C++ Header": ("//",),
    "C++ Header": ("//",),
    "Java": ("//",),
    "Kotlin": ("//",),
    "Scala": ("//",),
    "Groovy": ("//",),
    "Go": ("//",),
    "Rust": ("//",),
    "PHP": ("//", "#"),
    "Swift": ("//",),
    "Dart": ("//",),
    "Lua": ("--",),
    "Haskell": ("--",),
    "SQL": ("--",),
    "Protobuf": ("//",),
    "GraphQL": ("#",),
    "Assembly": (";", "#"),
    "Batch": ("REM", "::"),
    "SCSS": ("//",),
    "Sass": ("//",),
    "Less": ("//",),
}

# Multi-line block comment and docstring delimiter pairs per language
BLOCK_COMMENT_DELIMITERS: dict[str, tuple[tuple[str, str], ...]] = {
    "Python": (('"""', '"""'), ("'''", "'''")),
    "JavaScript": (("/*", "*/"),),
    "JavaScript (React)": (("/*", "*/"),),
    "TypeScript": (("/*", "*/"),),
    "TypeScript (React)": (("/*", "*/"),),
    "Vue": (("/*", "*/"), ("<!--", "-->")),
    "Svelte": (("/*", "*/"), ("<!--", "-->")),
    "Astro": (("/*", "*/"), ("<!--", "-->")),
    "C#": (("/*", "*/"),),
    "F#": (("(*", "*)"),),
    "C++": (("/*", "*/"),),
    "C": (("/*", "*/"),),
    "C/C++ Header": (("/*", "*/"),),
    "C++ Header": (("/*", "*/"),),
    "Java": (("/*", "*/"),),
    "Kotlin": (("/*", "*/"),),
    "Scala": (("/*", "*/"),),
    "Groovy": (("/*", "*/"),),
    "Go": (("/*", "*/"),),
    "Rust": (("/*", "*/"),),
    "PHP": (("/*", "*/"),),
    "Swift": (("/*", "*/"),),
    "Dart": (("/*", "*/"),),
    "CSS": (("/*", "*/"),),
    "SCSS": (("/*", "*/"),),
    "Less": (("/*", "*/"),),
    "HTML": (("<!--", "-->"),),
    "XML": (("<!--", "-->"),),
    "SQL": (("/*", "*/"),),
    "Terraform": (("/*", "*/"),),
}

# Signature files used to automatically infer project frameworks and tooling
STACK_SIGNATURES: dict[str, str] = {
    "requirements.txt": "Python (pip)",
    "pyproject.toml": "Python (Poetry/PEP 621)",
    "Pipfile": "Python (Pipenv)",
    "pytest.ini": "Pytest",
    "manage.py": "Django",
    "package.json": "Node.js / npm",
    "tsconfig.json": "TypeScript",
    "vite.config.ts": "Vite",
    "vite.config.js": "Vite",
    "next.config.js": "Next.js",
    "next.config.mjs": "Next.js",
    "nuxt.config.ts": "Nuxt",
    "vue.config.js": "Vue CLI",
    "angular.json": "Angular",
    "svelte.config.js": "SvelteKit",
    "tailwind.config.js": "Tailwind CSS",
    "tailwind.config.ts": "Tailwind CSS",
    "pubspec.yaml": "Flutter / Dart",
    "Cargo.toml": "Rust (Cargo)",
    "go.mod": "Go Modules",
    "pom.xml": "Java (Maven)",
    "build.gradle": "Java/Kotlin (Gradle)",
    "build.gradle.kts": "Kotlin (Gradle)",
    "CMakeLists.txt": "C/C++ (CMake)",
    "Makefile": "Make",
    "Dockerfile": "Docker",
    "docker-compose.yml": "Docker Compose",
    "docker-compose.yaml": "Docker Compose",
}

TODO_MARKERS: tuple[str, ...] = ("TODO", "FIXME", "HACK", "BUG", "NOTE")


def detect_language(file_path: str) -> str:
    """Detect the programming or markup language based on file extension or exact name."""
    filename = os.path.basename(file_path)
    if filename == "Dockerfile":
        return "Docker"
    if filename == "Makefile":
        return "Makefile"

    _, ext = os.path.splitext(filename)
    return LANGUAGE_EXTENSIONS.get(ext.lower(), "Other")


def inspect_single_file(file_path: str, repo_root: str) -> dict[str, Any]:
    """Analyze a single file and return line counts, block/inline comments, and TODO markers."""
    language = detect_language(file_path)
    prefixes = COMMENT_PREFIXES.get(language, ())
    block_delimiters = BLOCK_COMMENT_DELIMITERS.get(language, ())
    rel_path = os.path.relpath(file_path, repo_root)

    total_lines = 0
    blank_lines = 0
    comment_lines = 0
    code_lines = 0
    todos: list[dict[str, Any]] = []
    active_block_end: Optional[str] = None

    for line_num, raw_line in enumerate(read_file_lines_generator(file_path), start=1):
        total_lines += 1
        stripped = raw_line.strip()

        if not stripped:
            blank_lines += 1
            continue

        is_comment = False

        # Handle ongoing multi-line block comment or docstring
        if active_block_end is not None:
            is_comment = True
            if active_block_end in stripped:
                active_block_end = None
        else:
            # Check if line starts a single-line or multi-line block comment / docstring
            for start_tok, end_tok in block_delimiters:
                if stripped.startswith(start_tok):
                    is_comment = True
                    rest_of_line = stripped[len(start_tok):]
                    if end_tok not in rest_of_line:
                        active_block_end = end_tok
                    break

            # Fallback to single-line comment prefix check
            if not is_comment and prefixes and stripped.startswith(prefixes):
                is_comment = True

        if is_comment:
            comment_lines += 1
        else:
            code_lines += 1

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
        elif lower_name.endswith(".dart"):
            detected.add("Dart")
        elif lower_name.endswith(".tf"):
            detected.add("Terraform")

        rel_parts = os.path.relpath(full_path, repo_root).split(os.sep)
        if ".github" in rel_parts:
            detected.add("GitHub Actions")

    return sorted(detected)


def build_directory_tree(file_paths: list[str], repo_root: str, max_items: int = 45) -> str:
    """Build a clean ASCII tree diagram from scanned relative file paths."""
    root_name = os.path.basename(repo_root)
    tree_dict: dict[str, Any] = {}

    for full_path in file_paths:
        rel_path = os.path.relpath(full_path, repo_root)
        parts = rel_path.split(os.sep)
        current_level = tree_dict
        for part in parts:
            current_level = current_level.setdefault(part, {})

    lines: list[str] = [f"{root_name}/"]
    counter = 0

    def _walk_tree(node: dict[str, Any], prefix: str) -> None:
        nonlocal counter
        # Sort directories before files alphabetically
        entries = sorted(node.items(), key=lambda item: (len(item[1]) == 0, item[0].lower()))
        for idx, (name, children) in enumerate(entries):
            if counter >= max_items:
                if counter == max_items:
                    lines.append(f"{prefix}└── ... (truncated)")
                    counter += 1
                return

            is_last = idx == len(entries) - 1
            connector = "└── " if is_last else "├── "
            suffix = "/" if children else ""
            lines.append(f"{prefix}{connector}{name}{suffix}")
            counter += 1

            if children:
                extension = "    " if is_last else "│   "
                _walk_tree(children, prefix + extension)

    _walk_tree(tree_dict, "")
    return "\n".join(lines)


def calculate_health_score(
    repo_root: str,
    file_paths: list[str],
    comment_ratio: float,
    todos_count: int,
) -> dict[str, Any]:
    """Compute a 0-100 Repository Health Score and actionable recommendations."""
    score = 0
    tips: list[str] = []
    rel_paths_lower = [os.path.relpath(p, repo_root).lower() for p in file_paths]
    filenames_lower = {os.path.basename(p).lower() for p in file_paths}

    # 1. Documentation check (25 pts)
    if any(name.startswith("readme") for name in filenames_lower):
        score += 25
    else:
        tips.append("Add a README.md file to explain project setup and purpose (+25 pts).")

    # 2. Git hygiene check (15 pts)
    if os.path.isfile(os.path.join(repo_root, ".gitignore")):
        score += 15
    else:
        tips.append("Create a .gitignore file to keep build artifacts out of Git (+15 pts).")

    # 3. Automated tests check (25 pts)
    has_tests = any(
        "test" in rel_path or rel_path.startswith("tests" + os.sep)
        for rel_path in rel_paths_lower
    )
    if has_tests:
        score += 25
    else:
        tips.append("Add unit tests (e.g., tests/ directory with pytest) (+25 pts).")

    # 4. Dependency / build manifest check (15 pts)
    manifests = {
        "requirements.txt",
        "pyproject.toml",
        "package.json",
        "cargo.toml",
        "go.mod",
        "pom.xml",
        "build.gradle",
        "pubspec.yaml",
    }
    if filenames_lower & manifests:
        score += 15
    else:
        tips.append("Include a dependency manifest like requirements.txt or package.json (+15 pts).")

    # 5. Inline & docstring comments ratio check (20 pts)
    if comment_ratio >= 10.0:
        score += 20
    elif comment_ratio >= 5.0:
        score += 12
        tips.append("Increase inline comments above 10% for better maintainability (+8 pts).")
    else:
        score += 5
        tips.append("Add more descriptive comments to key functions and modules (+15 pts).")

    if todos_count > 10:
        tips.append(f"Resolve open TODO/FIXME annotations ({todos_count} found in codebase).")

    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 60:
        grade = "C"
    elif score >= 45:
        grade = "D"
    else:
        grade = "F"

    return {
        "score": score,
        "grade": grade,
        "tips": tips,
    }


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

    all_todos = [todo for item in file_reports for todo in item["todos"]]

    comment_ratio = (
        round((total_comment_lines / total_code_lines) * 100, 1)
        if total_code_lines > 0
        else 0.0
    )

    tech_stack = detect_tech_stack(file_paths, abs_root)
    directory_tree = build_directory_tree(file_paths, abs_root)
    health = calculate_health_score(abs_root, file_paths, comment_ratio, len(all_todos))

    return {
        "repo_name": repo_name,
        "repo_path": abs_root,
        "total_files": total_files,
        "total_lines": total_lines,
        "total_code_lines": total_code_lines,
        "total_comment_lines": total_comment_lines,
        "total_blank_lines": total_blank_lines,
        "comment_ratio": comment_ratio,
        "health": health,
        "tech_stack": tech_stack,
        "languages": language_breakdown,
        "largest_files": largest_files,
        "directory_tree": directory_tree,
        "todos": all_todos,
    }