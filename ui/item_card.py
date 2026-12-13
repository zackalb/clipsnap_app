"""Reusable lightweight card widgets for History and Snippet items."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Callable

import customtkinter as ctk


BG_CARD = "#27272A"
BG_CARD_HOVER = "#303036"
BORDER_DEFAULT = "#3F3F46"
BORDER_PINNED = "#3B82F6"
ACCENT = "#3B82F6"
ACCENT_HOVER = "#2563EB"
TEXT_PRIMARY = "#F4F4F5"
TEXT_SECONDARY = "#A1A1AA"
TEXT_MUTED = "#71717A"
BTN_NEUTRAL = "#3F3F46"
BTN_NEUTRAL_HOVER = "#52525B"
BTN_DANGER_HOVER = "#DC2626"

VARIABLE_PATTERN = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def extract_variables(template: str) -> list[str]:
    """Return unique {{variable}} names in order of first appearance."""
    seen: set[str] = set()
    ordered: list[str] = []
    for match in VARIABLE_PATTERN.finditer(template):
        name = match.group(1).strip()
        if name and name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def format_preview(text: str, max_lines: int = 2, max_chars: int = 56) -> str:
    """Format multi-line text into a clean, compact 2-line preview."""
    raw_lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    if not raw_lines:
        return ""

    preview_lines: list[str] = []
    for line in raw_lines[:max_lines]:
        if len(line) > max_chars:
            preview_lines.append(line[: max_chars - 1].rstrip() + "…")
        else:
            preview_lines.append(line)

    if len(raw_lines) > max_lines and not preview_lines[-1].endswith("…"):
        last = preview_lines[-1]
        if len(last) >= max_chars:
            preview_lines[-1] = last[: max_chars - 1].rstrip() + "…"
        else:
            preview_lines[-1] = last + " …"

    return "\n".join(preview_lines)


def format_relative_time(iso_str: str) -> str:
    """Format an ISO timestamp into a concise Indonesian relative time string."""
    try:
        dt = datetime.fromisoformat(iso_str)
    except (ValueError, TypeError):
        return ""

    now = datetime.now()
    delta_seconds = max(0, int((now - dt).total_seconds()))

    if delta_seconds < 10:
        return "Baru saja"
    if delta_seconds < 60:
        return f"{delta_seconds} dtk lalu"
    if delta_seconds < 3600:
        return f"{delta_seconds // 60} mnt lalu"
    if dt.date() == now.date():
        return dt.strftime("Hari ini %H:%M")
    if (now.date() - dt.date()).days == 1:
        return dt.strftime("Kemarin %H:%M")
    return dt.strftime("%d/%m %H:%M")


class _BaseCard(ctk.CTkFrame):
    """Shared hover (debounced against child flicker) and click-to-copy behavior."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        border_color: str = BORDER_DEFAULT,
        on_click: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(
            master,
            fg_color=BG_CARD,
            corner_radius=10,
            border_width=1,
            border_color=border_color,
        )
        self._on_click = on_click
        self._hovered = False
        self.configure(cursor="hand2")
        self.bind("<Enter>", self._on_enter, add="+")
        self.bind("<Leave>", self._on_leave, add="+")
        if self._on_click is not None:
            self.bind("<Button-1>", self._handle_click, add="+")

    def _bind_click(self, widget: ctk.CTkBaseClass) -> None:
        """Bind click and hover forwarding cleanly without redundant redraws."""
        widget.bind("<Enter>", self._on_enter, add="+")
        widget.bind("<Leave>", self._on_leave, add="+")
        if self._on_click is not None:
            widget.bind("<Button-1>", self._handle_click, add="+")

    def _handle_click(self, _event: Any = None) -> None:
        if self._on_click is not None:
            self._on_click()

    def _on_enter(self, _event: Any = None) -> None:
        if not self._hovered:
            self._hovered = True
            self.configure(fg_color=BG_CARD_HOVER)

    def _on_leave(self, _event: Any = None) -> None:
        if not self._hovered:
            return
        # Ignore <Leave> when pointer only moved into a child widget of this card
        try:
            px, py = self.winfo_pointerxy()
            rx = self.winfo_rootx()
            ry = self.winfo_rooty()
            if rx <= px < rx + self.winfo_width() and ry <= py < ry + self.winfo_height():
                return
        except Exception:
            pass
        self._hovered = False
        self.configure(fg_color=BG_CARD)


class HistoryCard(_BaseCard):
    """Card widget representing a single clipboard history entry."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        item: dict[str, Any],
        on_copy: Callable[[str], None],
        on_toggle_pin: Callable[[int], None],
        on_save_snippet: Callable[[str], None],
        on_delete: Callable[[int], None],
    ) -> None:
        is_pinned = bool(item.get("is_pinned", 0))
        super().__init__(
            master,
            border_color=BORDER_PINNED if is_pinned else BORDER_DEFAULT,
            on_click=lambda: on_copy(item["content"]),
        )

        item_id = int(item["id"])
        content = str(item["content"])
        time_text = format_relative_time(str(item.get("updated_at", "")))

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(8, 2))
        self._bind_click(header)

        meta_parts = []
        if is_pinned:
            meta_parts.append("📌 Dipin")
        if time_text:
            meta_parts.append(time_text)
        meta_text = "  •  ".join(meta_parts)

        meta_label = ctk.CTkLabel(
            header,
            text=meta_text,
            font=("Segoe UI", 11, "bold" if is_pinned else "normal"),
            text_color=ACCENT if is_pinned else TEXT_MUTED,
            anchor="w",
        )
        meta_label.pack(side="left", fill="x", expand=True)
        self._bind_click(meta_label)

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.pack(side="right")

        ctk.CTkButton(
            actions,
            text="Lepas" if is_pinned else "Pin",
            width=46,
            height=22,
            corner_radius=6,
            font=("Segoe UI", 11, "bold" if is_pinned else "normal"),
            fg_color=ACCENT if is_pinned else BTN_NEUTRAL,
            hover_color=ACCENT_HOVER if is_pinned else BTN_NEUTRAL_HOVER,
            text_color=TEXT_PRIMARY,
            command=lambda: on_toggle_pin(item_id),
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            actions,
            text="+ Snippet",
            width=66,
            height=22,
            corner_radius=6,
            font=("Segoe UI", 11),
            fg_color=BTN_NEUTRAL,
            hover_color=ACCENT_HOVER,
            text_color=TEXT_PRIMARY,
            command=lambda: on_save_snippet(content),
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            actions,
            text="Hapus",
            width=50,
            height=22,
            corner_radius=6,
            font=("Segoe UI", 11),
            fg_color=BTN_NEUTRAL,
            hover_color=BTN_DANGER_HOVER,
            text_color=TEXT_PRIMARY,
            command=lambda: on_delete(item_id),
        ).pack(side="left")

        body_label = ctk.CTkLabel(
            self,
            text=format_preview(content),
            font=("Segoe UI", 12),
            text_color=TEXT_PRIMARY,
            anchor="w",
            justify="left",
            wraplength=390,
        )
        body_label.pack(fill="x", padx=10, pady=(2, 9))
        self._bind_click(body_label)


class SnippetCard(_BaseCard):
    """Card widget representing a reusable snippet template with category badge."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        snippet: dict[str, Any],
        on_select: Callable[[dict[str, Any]], None],
        on_edit: Callable[[dict[str, Any]], None],
        on_delete: Callable[[int], None],
    ) -> None:
        super().__init__(
            master,
            border_color=BORDER_DEFAULT,
            on_click=lambda: on_select(snippet),
        )

        snippet_id = int(snippet["id"])
        title = str(snippet["title"])
        content = str(snippet["content"])
        category = str(snippet.get("category") or "Umum").strip()
        raw_tags = str(snippet.get("tags", "")).strip()
        variables = extract_variables(content)

        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(8, 2))
        self._bind_click(header)

        title_label = ctk.CTkLabel(
            header,
            text=title,
            font=("Segoe UI", 13, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        title_label.pack(side="left", fill="x", expand=True)
        self._bind_click(title_label)

        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.pack(side="right")

        ctk.CTkButton(
            actions,
            text="Edit",
            width=44,
            height=22,
            corner_radius=6,
            font=("Segoe UI", 11),
            fg_color=BTN_NEUTRAL,
            hover_color=ACCENT_HOVER,
            text_color=TEXT_PRIMARY,
            command=lambda: on_edit(snippet),
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            actions,
            text="Hapus",
            width=50,
            height=22,
            corner_radius=6,
            font=("Segoe UI", 11),
            fg_color=BTN_NEUTRAL,
            hover_color=BTN_DANGER_HOVER,
            text_color=TEXT_PRIMARY,
            command=lambda: on_delete(snippet_id),
        ).pack(side="left")

        # Category, dynamic variable badge, and tags in a single compact row
        tags = [t.strip() for t in raw_tags.split(",") if t.strip()]
        badge_row = ctk.CTkFrame(self, fg_color="transparent")
        badge_row.pack(fill="x", padx=10, pady=(1, 3))
        self._bind_click(badge_row)

        cat_badge = ctk.CTkLabel(
            badge_row,
            text=category,
            font=("Segoe UI", 10, "bold"),
            text_color="#E0F2FE",
            fg_color="#1D4ED8",
            corner_radius=5,
            padx=7,
            pady=1,
        )
        cat_badge.pack(side="left", padx=(0, 5))
        self._bind_click(cat_badge)

        if variables:
            var_badge = ctk.CTkLabel(
                badge_row,
                text=f"{{}} {len(variables)} var",
                font=("Segoe UI", 10, "bold"),
                text_color="#93C5FD",
                fg_color="#1E3A5F",
                corner_radius=5,
                padx=6,
                pady=1,
            )
            var_badge.pack(side="left", padx=(0, 5))
            self._bind_click(var_badge)

        for tag in tags[:4]:
            tag_badge = ctk.CTkLabel(
                badge_row,
                text=f"#{tag}",
                font=("Segoe UI", 10),
                text_color=TEXT_SECONDARY,
                fg_color="#18181B",
                corner_radius=5,
                padx=6,
                pady=1,
            )
            tag_badge.pack(side="left", padx=(0, 4))
            self._bind_click(tag_badge)

        code_label = ctk.CTkLabel(
            self,
            text=format_preview(content),
            font=("Consolas", 12),
            text_color="#D4D4D8",
            anchor="w",
            justify="left",
            wraplength=390,
        )
        code_label.pack(fill="x", padx=10, pady=(2, 9))
        self._bind_click(code_label)
