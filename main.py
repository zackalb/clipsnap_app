"""Entry point for ClipSnap: initializes database, watcher, hotkey, tray, and UI."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path
import sys
import tempfile
import threading


def _ensure_tcl_tk_env() -> None:
    """Ensure Tcl/Tk paths resolve inside Windows virtual environments."""
    if getattr(sys, "frozen", False):
        return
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


_ensure_tcl_tk_env()

import keyboard
from PIL import Image, ImageDraw
import pystray

from database import Database
from ui.app_window import ClipSnapWindow
from watcher import ClipboardWatcher


GLOBAL_HOTKEY = "alt+shift+v"
_MUTEX_NAME = "Local\\ClipSnapInstanceMutex"
_SHOW_EVENT_NAME = "Local\\ClipSnapShowEvent"
_ERROR_ALREADY_EXISTS = 183
_EVENT_MODIFY_STATE = 0x0002
_WAIT_OBJECT_0 = 0x00000000


def create_tray_icon_image(size: int = 64) -> Image.Image:
    """Generate a crisp ClipSnap icon in memory using Pillow."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle(
        [(2, 2), (size - 3, size - 3)],
        radius=14,
        fill="#18181B",
        outline="#3B82F6",
        width=4,
    )
    draw.rounded_rectangle(
        [(18, 17), (46, 50)],
        radius=5,
        fill="#27272A",
        outline="#F4F4F5",
        width=2,
    )
    draw.rounded_rectangle(
        [(25, 12), (39, 20)],
        radius=3,
        fill="#3B82F6",
    )
    draw.line([(24, 29), (40, 29)], fill="#93C5FD", width=3)
    draw.line([(24, 36), (37, 36)], fill="#F4F4F5", width=3)
    draw.line([(24, 43), (34, 43)], fill="#A1A1AA", width=3)

    return img


def _resolve_window_icon() -> str | None:
    """Return path to a .ico file for the window/taskbar icon."""
    if getattr(sys, "frozen", False):
        bundled = Path(getattr(sys, "_MEIPASS", "")) / "clipsnap.ico"
        if bundled.is_file():
            return str(bundled)

    local_ico = Path(__file__).resolve().parent / "clipsnap.ico"
    if local_ico.is_file():
        return str(local_ico)

    try:
        temp_ico = Path(tempfile.gettempdir()) / "clipsnap_app.ico"
        if not temp_ico.is_file():
            img = create_tray_icon_image(64)
            img.save(
                str(temp_ico),
                format="ICO",
                sizes=[(16, 16), (32, 32), (48, 48), (64, 64)],
            )
        return str(temp_ico)
    except Exception:
        return None


class _SingleInstanceGuard:
    """Windows mutex + show-event helper so launching twice surfaces the active app."""

    def __init__(self) -> None:
        self._kernel32 = getattr(ctypes, "windll", None)
        self._mutex_handle = None
        self._show_event = None
        self._stop_event = None
        self._thread: threading.Thread | None = None

    def acquire_or_signal_existing(self) -> bool:
        """Return True if primary instance; False if existing instance was signaled."""
        if self._kernel32 is None:
            return True

        k32 = self._kernel32.kernel32
        k32.SetLastError(0)
        mutex = k32.CreateMutexW(None, False, _MUTEX_NAME)
        last_err = k32.GetLastError()
        if mutex and last_err == _ERROR_ALREADY_EXISTS:
            existing_event = k32.OpenEventW(_EVENT_MODIFY_STATE, False, _SHOW_EVENT_NAME)
            if existing_event:
                k32.SetEvent(existing_event)
                k32.CloseHandle(existing_event)
            k32.CloseHandle(mutex)
            return False

        self._mutex_handle = mutex
        self._show_event = k32.CreateEventW(None, False, False, _SHOW_EVENT_NAME)
        self._stop_event = k32.CreateEventW(None, True, False, None)
        return True

    def start_listener(self, on_show_request) -> None:
        if self._kernel32 is None or not self._show_event or not self._stop_event:
            return

        k32 = self._kernel32.kernel32
        handles = (ctypes.c_void_p * 2)(self._stop_event, self._show_event)

        def _listen() -> None:
            while True:
                res = k32.WaitForMultipleObjects(2, handles, False, 0xFFFFFFFF)
                if res == _WAIT_OBJECT_0:
                    break
                if res == _WAIT_OBJECT_0 + 1:
                    try:
                        on_show_request()
                    except Exception:
                        pass
                else:
                    break

        self._thread = threading.Thread(
            target=_listen,
            name="ClipSnapSingleInstanceListener",
            daemon=True,
        )
        self._thread.start()

    def close(self) -> None:
        if self._kernel32 is None:
            return
        k32 = self._kernel32.kernel32
        if self._stop_event:
            k32.SetEvent(self._stop_event)
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        for handle in (self._show_event, self._stop_event, self._mutex_handle):
            if handle:
                try:
                    k32.CloseHandle(handle)
                except Exception:
                    pass


def main() -> None:
    guard = _SingleInstanceGuard()
    if not guard.acquire_or_signal_existing():
        return

    db = Database()
    window = ClipSnapWindow(db=db)
    ico_path = _resolve_window_icon()
    if ico_path:
        try:
            window.iconbitmap(ico_path)
        except Exception:
            pass

    watcher = ClipboardWatcher(db=db, on_change=window.notify_history_updated)
    window.watcher = watcher

    shutdown_lock = threading.Lock()
    is_shutting_down = False
    hotkey_registered = False
    tray_icon: pystray.Icon | None = None

    def cleanup_resources(stop_tray: bool = True, close_ui: bool = False) -> None:
        nonlocal is_shutting_down, hotkey_registered
        with shutdown_lock:
            if is_shutting_down:
                return
            is_shutting_down = True

        watcher.stop()

        if hotkey_registered:
            try:
                keyboard.unhook_all()
            except Exception:
                pass
            hotkey_registered = False

        if stop_tray and tray_icon is not None:
            try:
                tray_icon.stop()
            except Exception:
                pass

        if close_ui:
            try:
                window.after(0, window.shutdown_ui)
            except Exception:
                pass

    def on_tray_open(_icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        window.request_show_from_thread()

    def on_tray_exit(_icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        cleanup_resources(stop_tray=True, close_ui=True)

    guard.start_listener(window.request_show_from_thread)
    watcher.start()

    try:
        keyboard.add_hotkey(GLOBAL_HOTKEY, window.request_toggle_from_thread)
        hotkey_registered = True
    except Exception as exc:
        print(f"[ClipSnap] Peringatan: gagal mendaftarkan hotkey {GLOBAL_HOTKEY}: {exc}")

    menu = pystray.Menu(
        pystray.MenuItem("Buka ClipSnap", on_tray_open, default=True),
        pystray.MenuItem("Keluar", on_tray_exit),
    )
    tray_icon = pystray.Icon(
        name="ClipSnap",
        icon=create_tray_icon_image(),
        title="ClipSnap (Alt+Shift+V)",
        menu=menu,
    )
    tray_thread = threading.Thread(
        target=tray_icon.run,
        name="ClipSnapTrayIcon",
        daemon=True,
    )
    tray_thread.start()

    try:
        window.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        cleanup_resources(stop_tray=True, close_ui=False)
        tray_thread.join(timeout=1.5)
        guard.close()
        db.close()


if __name__ == "__main__":
    main()
