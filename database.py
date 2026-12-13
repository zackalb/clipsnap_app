"""SQLite persistence layer for ClipSnap."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import sqlite3
import sys
import threading
from typing import Any


MAX_UNPINNED_HISTORY = 50
DEFAULT_CATEGORY = "Umum"


def get_default_db_path() -> Path:
    """Return local DB path in dev mode or %LOCALAPPDATA%\\ClipSnap when installed."""
    if getattr(sys, "frozen", False):
        base_dir = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
        app_dir = base_dir / "ClipSnap"
        app_dir.mkdir(parents=True, exist_ok=True)
        return app_dir / "clipsnap.db"
    return Path(__file__).resolve().parent / "clipsnap.db"


DEFAULT_DB_PATH = get_default_db_path()


def _now_iso() -> str:
    """Return current local timestamp with microsecond precision for deterministic sorting."""
    return datetime.now().isoformat(timespec="microseconds")


def _escape_like(term: str) -> str:
    """Escape SQLite LIKE wildcards using backslash."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def normalize_category(raw_category: str) -> str:
    """Clean category name, falling back to 'Umum' if empty."""
    cleaned = " ".join(raw_category.strip().split())
    return cleaned if cleaned else DEFAULT_CATEGORY


def normalize_tags(raw_tags: str) -> str:
    """Normalize comma-separated tags into a clean, deduplicated string."""
    seen: set[str] = set()
    cleaned: list[str] = []
    for part in raw_tags.split(","):
        tag = part.strip()
        lowered = tag.lower()
        if tag and lowered not in seen:
            seen.add(lowered)
            cleaned.append(tag)
    return ", ".join(cleaned)


class Database:
    """Thread-safe SQLite database manager for clipboard history and snippets."""

    def __init__(
        self,
        db_path: Path | str | None = None,
        max_unpinned_history: int = MAX_UNPINNED_HISTORY,
    ) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_unpinned_history = max_unpinned_history
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
            timeout=10.0,
        )
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_initial_snippets()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL UNIQUE,
                    is_pinned INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_history_sort
                ON history (is_pinned DESC, updated_at DESC, id DESC);
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS snippets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Umum',
                    tags TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

            # Safe schema migration for older databases without `category`
            columns = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(snippets);").fetchall()
            }
            if "category" not in columns:
                self._conn.execute(
                    "ALTER TABLE snippets ADD COLUMN category TEXT NOT NULL DEFAULT 'Umum';"
                )
                self._conn.execute(
                    "UPDATE snippets SET category = 'Git' WHERE LOWER(tags) LIKE '%git%' AND category = 'Umum';"
                )
                self._conn.execute(
                    "UPDATE snippets SET category = 'SSH' WHERE LOWER(tags) LIKE '%ssh%' AND category = 'Umum';"
                )
                self._conn.execute(
                    "UPDATE snippets SET category = 'Flutter' WHERE LOWER(tags) LIKE '%flutter%' AND category = 'Umum';"
                )

            self._conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_snippets_category
                ON snippets (category, updated_at DESC, id DESC);
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS app_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def _seed_initial_snippets(self) -> None:
        """Insert sample snippets grouped by category on very first launch."""
        with self._lock, self._conn:
            seeded = self._conn.execute(
                "SELECT value FROM app_meta WHERE key = 'seeded';"
            ).fetchone()
            if seeded is not None:
                return

            count_row = self._conn.execute(
                "SELECT COUNT(*) AS total FROM snippets;"
            ).fetchone()
            if count_row and count_row["total"] == 0:
                now = _now_iso()
                samples = [
                    (
                        "Git Commit Cepat",
                        'git commit -m "{{pesan}}"',
                        "Git",
                        "git, commit",
                        now,
                        now,
                    ),
                    (
                        "Flutter Clean & Pub Get",
                        "flutter clean && flutter pub get",
                        "Flutter",
                        "flutter, build",
                        now,
                        now,
                    ),
                    (
                        "Flutter Run Device",
                        "flutter run -d {{device}}",
                        "Flutter",
                        "flutter, debug",
                        now,
                        now,
                    ),
                    (
                        "Koneksi SSH Server",
                        "ssh root@{{ip}} -p {{port}}",
                        "SSH",
                        "ssh, server",
                        now,
                        now,
                    ),
                ]
                self._conn.executemany(
                    """
                    INSERT INTO snippets (title, content, category, tags, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?);
                    """,
                    samples,
                )

            self._conn.execute(
                "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('seeded', '1');"
            )

    # ------------------------------------------------------------------
    # History operations
    # ------------------------------------------------------------------

    def add_or_bump_history(self, content: str) -> int | None:
        """Save new clipboard text or bump an existing item to the top."""
        if not content or not content.strip():
            return None

        now = _now_iso()
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT id FROM history WHERE content = ?;",
                (content,),
            ).fetchone()

            if existing is not None:
                item_id = int(existing["id"])
                self._conn.execute(
                    "UPDATE history SET updated_at = ? WHERE id = ?;",
                    (now, item_id),
                )
                return item_id

            cursor = self._conn.execute(
                """
                INSERT INTO history (content, is_pinned, created_at, updated_at)
                VALUES (?, 0, ?, ?);
                """,
                (content, now, now),
            )
            self._cleanup_unpinned_history_locked()
            return int(cursor.lastrowid)

    def _cleanup_unpinned_history_locked(self) -> None:
        """Keep at most `max_unpinned_history` unpinned rows."""
        self._conn.execute(
            """
            DELETE FROM history
            WHERE is_pinned = 0
              AND id NOT IN (
                  SELECT id FROM history
                  WHERE is_pinned = 0
                  ORDER BY updated_at DESC, id DESC
                  LIMIT ?
              );
            """,
            (self.max_unpinned_history,),
        )

    def get_history(self, search_query: str = "") -> list[dict[str, Any]]:
        """Return history items sorted with pinned items first, then most recent."""
        query = search_query.strip().lower()
        with self._lock:
            if query:
                pattern = f"%{_escape_like(query)}%"
                rows = self._conn.execute(
                    """
                    SELECT id, content, is_pinned, created_at, updated_at
                    FROM history
                    WHERE LOWER(content) LIKE ? ESCAPE '\\'
                    ORDER BY is_pinned DESC, updated_at DESC, id DESC;
                    """,
                    (pattern,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT id, content, is_pinned, created_at, updated_at
                    FROM history
                    ORDER BY is_pinned DESC, updated_at DESC, id DESC;
                    """
                ).fetchall()
        return [dict(row) for row in rows]

    def toggle_pin_history(self, item_id: int) -> bool:
        """Toggle pin status for a history item and return the new pin state."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT is_pinned FROM history WHERE id = ?;",
                (item_id,),
            ).fetchone()
            if row is None:
                return False

            new_state = 0 if row["is_pinned"] else 1
            self._conn.execute(
                "UPDATE history SET is_pinned = ? WHERE id = ?;",
                (new_state, item_id),
            )
            if new_state == 0:
                self._cleanup_unpinned_history_locked()
            return bool(new_state)

    def delete_history(self, item_id: int) -> None:
        """Delete a single history item by id."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM history WHERE id = ?;", (item_id,))

    # ------------------------------------------------------------------
    # Snippet operations
    # ------------------------------------------------------------------

    def get_snippet_categories(self) -> list[str]:
        """Return distinct non-empty snippet categories sorted alphabetically."""
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT category
                FROM snippets
                WHERE TRIM(category) != ''
                GROUP BY LOWER(category)
                ORDER BY LOWER(category) ASC;
                """
            ).fetchall()
        return [str(row["category"]) for row in rows]

    def get_snippets(
        self,
        search_query: str = "",
        category: str = "",
    ) -> list[dict[str, Any]]:
        """Return snippets filtered by optional category and search query."""
        query = search_query.strip().lower()
        cat = category.strip()
        conditions: list[str] = []
        params: list[str] = []

        if cat and cat.lower() != "semua":
            conditions.append("LOWER(category) = LOWER(?)")
            params.append(cat)

        if query:
            pattern = f"%{_escape_like(query)}%"
            conditions.append(
                "(LOWER(title) LIKE ? ESCAPE '\\' "
                "OR LOWER(content) LIKE ? ESCAPE '\\' "
                "OR LOWER(category) LIKE ? ESCAPE '\\' "
                "OR LOWER(tags) LIKE ? ESCAPE '\\')"
            )
            params.extend([pattern, pattern, pattern, pattern])

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"""
            SELECT id, title, content, category, tags, created_at, updated_at
            FROM snippets
            {where_clause}
            ORDER BY updated_at DESC, id DESC;
        """
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def add_snippet(
        self,
        title: str,
        content: str,
        category: str = DEFAULT_CATEGORY,
        tags: str = "",
    ) -> int:
        """Create a new snippet and return its id."""
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Judul snippet tidak boleh kosong.")
        if not content or not content.strip():
            raise ValueError("Isi snippet tidak boleh kosong.")

        now = _now_iso()
        clean_category = normalize_category(category)
        clean_tags = normalize_tags(tags)
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                INSERT INTO snippets (title, content, category, tags, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (clean_title, content, clean_category, clean_tags, now, now),
            )
            return int(cursor.lastrowid)

    def update_snippet(
        self,
        snippet_id: int,
        title: str,
        content: str,
        category: str = DEFAULT_CATEGORY,
        tags: str = "",
    ) -> None:
        """Update an existing snippet."""
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Judul snippet tidak boleh kosong.")
        if not content or not content.strip():
            raise ValueError("Isi snippet tidak boleh kosong.")

        now = _now_iso()
        clean_category = normalize_category(category)
        clean_tags = normalize_tags(tags)
        with self._lock, self._conn:
            self._conn.execute(
                """
                UPDATE snippets
                SET title = ?, content = ?, category = ?, tags = ?, updated_at = ?
                WHERE id = ?;
                """,
                (clean_title, content, clean_category, clean_tags, now, snippet_id),
            )

    def delete_snippet(self, snippet_id: int) -> None:
        """Delete a snippet by id."""
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM snippets WHERE id = ?;", (snippet_id,))

    def close(self) -> None:
        """Close the SQLite connection cleanly."""
        with self._lock:
            self._conn.close()
