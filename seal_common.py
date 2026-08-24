"""Shared cross-platform helpers for the two seal applications."""

from __future__ import annotations

import glob
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import ImageFont


BUNDLED_FONT_NAME = "Noto Serif CJK SC（内蔵・中日対応）"
_BUNDLED_FONT_RELATIVE = Path("assets/fonts/NotoSerifCJKsc-Regular.otf")
_FONT_EXTENSIONS = {".ttf", ".ttc", ".otf", ".otc"}
_MISSING_GLYPH = "\U0010ffff"


def resource_path(*parts: str) -> Path:
    """Return a source or PyInstaller-bundled resource path."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


def bundled_font_path() -> str:
    return str(resource_path(*_BUNDLED_FONT_RELATIVE.parts))


def _font_signature(font: ImageFont.FreeTypeFont, character: str) -> tuple:
    mask = font.getmask(character)
    return mask.size, bytes(mask)


def font_supports_text(font: ImageFont.FreeTypeFont, text: str) -> bool:
    """Return whether ``font`` has real glyphs for every printable character."""
    try:
        missing = _font_signature(font, _MISSING_GLYPH)
        return all(
            _font_signature(font, char) != missing
            for char in set(text)
            if char.isprintable() and not char.isspace()
        )
    except Exception:
        return False


def load_cjk_font(path: str | os.PathLike | None, size: int, text: str = ""):
    """Load the selected font, falling back to the bundled CJK font if needed."""
    candidates = [path, bundled_font_path()]
    seen = set()
    for candidate in candidates:
        if not candidate:
            continue
        candidate = os.fspath(candidate)
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            font = ImageFont.truetype(candidate, max(1, int(size)))
        except Exception:
            continue
        if not text or font_supports_text(font, text):
            return font

    # The packaged applications always include the bundled font. This final
    # fallback keeps source execution usable even if an installation is damaged.
    return ImageFont.load_default(size=max(1, int(size)))


def _fontconfig_paths() -> list[str]:
    paths = []
    for language in ("zh", "ja"):
        try:
            result = subprocess.run(
                ["fc-list", "-f", "%{file}\\n", f":lang={language}"],
                capture_output=True,
                text=True,
                check=True,
                timeout=8,
            )
        except Exception:
            continue
        paths.extend(line.strip() for line in result.stdout.splitlines() if line.strip())
    return paths


def _system_font_paths() -> list[str]:
    if sys.platform == "darwin":
        directories = [
            "/System/Library/Fonts",
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
        ]
    elif sys.platform.startswith("win"):
        windows_dir = os.environ.get("WINDIR", r"C:\Windows")
        directories = [
            os.path.join(windows_dir, "Fonts"),
            os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"),
        ]
    else:
        directories = [
            "/usr/share/fonts",
            os.path.expanduser("~/.fonts"),
            os.path.expanduser("~/.local/share/fonts"),
        ]

    paths = []
    for directory in directories:
        if not os.path.isdir(directory):
            continue
        for path in glob.iglob(os.path.join(directory, "**", "*"), recursive=True):
            if os.path.isfile(path) and Path(path).suffix.lower() in _FONT_EXTENSIONS:
                paths.append(path)
    return paths


def _font_sort_key(item: tuple[str, str]) -> tuple:
    name = item[0].lower()
    preferences = (
        ("楷", "kai", "kyokasho"),
        ("明朝", "mincho", "serif", "宋", "song"),
        ("丸", "maru", "round"),
        ("ゴシック", "gothic", "sans", "黑", "hei"),
    )
    for index, words in enumerate(preferences):
        if any(word.lower() in name for word in words):
            return index, name
    return len(preferences), name


def list_cjk_fonts() -> list[tuple[str, str]]:
    """Return loadable CJK fonts, with the bundled font as the stable default."""
    bundled = Path(bundled_font_path())
    choices = [(BUNDLED_FONT_NAME, str(bundled))]
    seen_paths = {str(bundled.resolve()) if bundled.exists() else str(bundled)}
    seen_names = {BUNDLED_FONT_NAME}

    paths = _fontconfig_paths() or _system_font_paths()
    for raw_path in paths:
        path = Path(raw_path)
        try:
            resolved = str(path.resolve())
        except OSError:
            resolved = str(path)
        if resolved in seen_paths:
            continue
        seen_paths.add(resolved)
        try:
            font = ImageFont.truetype(str(path), 24)
            if not font_supports_text(font, "漢字"):
                continue
            family, style = font.getname()
        except Exception:
            continue
        display_name = family if style in ("", "Regular", "標準") else f"{family} {style}"
        if display_name in seen_names:
            continue
        seen_names.add(display_name)
        choices.append((display_name, str(path)))

    return choices[:1] + sorted(choices[1:], key=_font_sort_key)


def app_config_path(app_name: str, filename: str = "config.json") -> Path:
    """Return the conventional per-user configuration path for this platform."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / app_name / filename


def app_temp_path(app_name: str, filename: str) -> Path:
    directory = Path(tempfile.gettempdir()) / app_name
    directory.mkdir(parents=True, exist_ok=True)
    return directory / filename


def _copy_png_to_clipboard_mac(path: str | os.PathLike) -> None:
    script = (
        "on run argv\n"
        "set the clipboard to (read (POSIX file (item 1 of argv)) as «class PNGf»)\n"
        "end run"
    )
    subprocess.run(
        ["osascript", "-e", script, os.path.abspath(os.fspath(path))],
        check=True,
        capture_output=True,
    )


def _copy_png_to_clipboard_windows(path: str | os.PathLike) -> None:
    escaped_path = os.path.abspath(os.fspath(path)).replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        f"$image=[System.Drawing.Image]::FromFile('{escaped_path}');"
        "[System.Windows.Forms.Clipboard]::SetImage($image);"
        "$image.Dispose()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", script],
        check=True,
        capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def copy_image_to_clipboard(path: str | os.PathLike) -> None:
    if sys.platform == "darwin":
        _copy_png_to_clipboard_mac(path)
    elif sys.platform.startswith("win"):
        _copy_png_to_clipboard_windows(path)
    else:
        raise RuntimeError("クリップボードへの画像コピーは macOS / Windows で利用できます。")


def enable_windows_dpi_awareness() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
