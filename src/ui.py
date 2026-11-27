"""ANSI terminal styling, progress bars, and visual helpers for RepoAuditor CLI."""

import os
import sys


def enable_ansi_support() -> bool:
    """Enable ANSI escape sequences on Windows terminals and check TTY support."""
    if os.name == "nt":
        # Calling os.system("") activates VT100 escape processing in Windows Console
        os.system("")
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


COLORS_ENABLED: bool = enable_ansi_support()


class Color:
    """ANSI escape codes for terminal foreground colors and text styles."""

    RESET = "\033[0m" if COLORS_ENABLED else ""
    BOLD = "\033[1m" if COLORS_ENABLED else ""
    DIM = "\033[2m" if COLORS_ENABLED else ""

    CYAN = "\033[96m" if COLORS_ENABLED else ""
    BLUE = "\033[94m" if COLORS_ENABLED else ""
    GREEN = "\033[92m" if COLORS_ENABLED else ""
    YELLOW = "\033[93m" if COLORS_ENABLED else ""
    RED = "\033[91m" if COLORS_ENABLED else ""
    MAGENTA = "\033[95m" if COLORS_ENABLED else ""
    WHITE = "\033[97m" if COLORS_ENABLED else ""


def style(text: str, *codes: str) -> str:
    """Wrap text in one or more ANSI style codes."""
    if not codes or not COLORS_ENABLED:
        return text
    return f"{''.join(codes)}{text}{Color.RESET}"


def render_progress_bar(percentage: float, width: int = 20) -> str:
    """Render an ASCII/Unicode percentage bar with color coding."""
    clamped = max(0.0, min(100.0, percentage))
    filled = int(round((clamped / 100.0) * width))
    empty = width - filled

    bar_color = Color.GREEN if clamped >= 50 else Color.CYAN if clamped >= 15 else Color.YELLOW
    filled_part = style("█" * filled, bar_color)
    empty_part = style("░" * empty, Color.DIM)
    return f"{filled_part}{empty_part}"


def format_grade_badge(grade: str, score: int) -> str:
    """Colorize the repository health grade badge."""
    grade_colors = {
        "A": Color.GREEN,
        "B": Color.CYAN,
        "C": Color.YELLOW,
        "D": Color.MAGENTA,
        "F": Color.RED,
    }
    chosen_color = grade_colors.get(grade, Color.WHITE)
    return style(f"Grade {grade} ({score}/100)", Color.BOLD, chosen_color)


def print_success(message: str) -> None:
    """Print a green [OK] status message."""
    print(f"\n{style('[OK]', Color.BOLD, Color.GREEN)} {message}")


def print_warning(message: str) -> None:
    """Print a yellow [WARN] status message."""
    print(f"\n{style('[WARN]', Color.BOLD, Color.YELLOW)} {message}")


def print_error(message: str) -> None:
    """Print a red [ERROR] status message."""
    print(f"\n{style('[ERROR]', Color.BOLD, Color.RED)} {message}")


def print_info(message: str) -> None:
    """Print a cyan [INFO] status message."""
    print(f"\n{style('[INFO]', Color.BOLD, Color.CYAN)} {message}")