"""Build standalone ClipSnap.exe package with PyInstaller."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw


PROJECT_ROOT = Path(__file__).resolve().parent
ICON_PATH = PROJECT_ROOT / "clipsnap.ico"


def _ensure_tcl_tk_env() -> None:
    """Ensure PyInstaller discovers Tcl/Tk from the base Python install."""
    tcl_root = Path(sys.base_prefix) / "tcl"
    if not tcl_root.is_dir():
        return
    if not os.environ.get("TCL_LIBRARY"):
        for candidate in sorted(tcl_root.glob("tcl8.*")):
            if (candidate / "init.tcl").is_file():
                os.environ["TCL_LIBRARY"] = str(candidate)
                break
    if not os.environ.get("TK_LIBRARY"):
        for candidate in sorted(tcl_root.glob("tk8.*")):
            if (candidate / "tk.tcl").is_file():
                os.environ["TK_LIBRARY"] = str(candidate)
                break


def generate_app_icon(output_path: Path) -> None:
    """Create a sharp multi-resolution Windows .ico file for ClipSnap."""
    base_size = 256
    img = Image.new("RGBA", (base_size, base_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [(8, 8), (247, 247)],
        radius=56,
        fill="#18181B",
        outline="#3B82F6",
        width=14,
    )
    draw.rounded_rectangle(
        [(70, 66), (186, 202)],
        radius=20,
        fill="#27272A",
        outline="#F4F4F5",
        width=8,
    )
    draw.rounded_rectangle(
        [(98, 46), (158, 78)],
        radius=12,
        fill="#3B82F6",
    )
    draw.line([(94, 114), (162, 114)], fill="#93C5FD", width=11)
    draw.line([(94, 144), (150, 144)], fill="#F4F4F5", width=11)
    draw.line([(94, 174), (138, 174)], fill="#A1A1AA", width=11)

    img.save(
        str(output_path),
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def main() -> int:
    _ensure_tcl_tk_env()
    generate_app_icon(ICON_PATH)
    print(f"[ClipSnap Build] Icon created: {ICON_PATH}")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        "ClipSnap",
        "--icon",
        str(ICON_PATH),
        "--add-data",
        f"{ICON_PATH};.",
        "--collect-all",
        "customtkinter",
        "--hidden-import",
        "pystray._win32",
        "--hidden-import",
        "PIL._tkinter_finder",
        str(PROJECT_ROOT / "main.py"),
    ]

    print("[ClipSnap Build] Running PyInstaller...")
    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    if result.returncode == 0:
        print(f"[ClipSnap Build] Success! Output: {PROJECT_ROOT / 'dist' / 'ClipSnap' / 'ClipSnap.exe'}")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
