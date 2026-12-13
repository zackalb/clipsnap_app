"""Background clipboard watcher for ClipSnap."""

from __future__ import annotations

import threading
from typing import Callable

import pyperclip

from database import Database


class ClipboardWatcher:
    """Polls the system clipboard in a daemon thread and records new text."""

    def __init__(
        self,
        db: Database,
        on_change: Callable[[], None] | None = None,
        poll_interval: float = 0.5,
    ) -> None:
        self.db = db
        self.on_change = on_change
        self.poll_interval = poll_interval

        self._stop_event = threading.Event()
        self._state_lock = threading.Lock()
        self._last_text: str | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the background daemon watcher thread."""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="ClipSnapClipboardWatcher",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Signal the watcher thread to stop and wait briefly for exit."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def mark_copied(self, text: str) -> None:
        """Record text copied internally by ClipSnap to avoid re-triggering."""
        with self._state_lock:
            self._last_text = text

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                current = pyperclip.paste()
            except Exception:
                # Windows clipboard may be temporarily locked by another app.
                current = None

            if isinstance(current, str) and current.strip():
                changed = False
                with self._state_lock:
                    if current != self._last_text:
                        self._last_text = current
                        changed = True

                if changed:
                    item_id = self.db.add_or_bump_history(current)
                    if item_id is not None and self.on_change is not None:
                        try:
                            self.on_change()
                        except Exception:
                            pass

            self._stop_event.wait(self.poll_interval)
