"""Modal dialogs for creating/editing snippets and filling dynamic variables."""

from __future__ import annotations

import re
from typing import Any, Callable

import customtkinter as ctk

from database import DEFAULT_CATEGORY, normalize_category
from ui.item_card import (
    ACCENT,
    ACCENT_HOVER,
    BORDER_DEFAULT,
    BTN_NEUTRAL,
    BTN_NEUTRAL_HOVER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


BG_MODAL = "#18181B"
BG_INPUT = "#27272A"
ERROR_TEXT = "#F87171"

SUGGESTED_CATEGORIES = ["Git", "Flutter", "SSH", "Docker", "SQL", "Kerja", "Umum"]
_VAR_REPLACE_PATTERN = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def render_snippet_template(template: str, values: dict[str, str]) -> str:
    """Substitute all {{variable}} placeholders with user-provided values."""

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        return values.get(key, "")

    return _VAR_REPLACE_PATTERN.sub(_replace, template)


def _merge_category_choices(existing: list[str] | None) -> list[str]:
    """Combine DB categories and presets without case-insensitive duplicates."""
    seen: set[str] = set()
    choices: list[str] = []
    for cat in [*(existing or []), *SUGGESTED_CATEGORIES]:
        cleaned = normalize_category(cat)
        lowered = cleaned.lower()
        if lowered not in seen:
            seen.add(lowered)
            choices.append(cleaned)
    return choices


class _BaseModal(ctk.CTkToplevel):
    """Centered dark modal dialog with clean focus management and Escape handling."""

    def __init__(
        self,
        parent: ctk.CTk,
        title: str,
        width: int,
        height: int,
        on_close_callback: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self._parent = parent
        self._on_close_callback = on_close_callback

        self.title(title)
        self.configure(fg_color=BG_MODAL)
        self.resizable(False, False)
        self.transient(parent)
        self._center_over_parent(width, height)

        self.protocol("WM_DELETE_WINDOW", self.close_modal)
        self.bind("<Escape>", lambda _e: self.close_modal())

        self.grab_set()
        self.lift()
        self.focus_force()

    def _center_over_parent(self, width: int, height: int) -> None:
        self._parent.update_idletasks()
        px = self._parent.winfo_rootx()
        py = self._parent.winfo_rooty()
        pw = self._parent.winfo_width()
        ph = self._parent.winfo_height()

        if pw <= 1 or ph <= 1:
            sw = self.winfo_screenwidth()
            sh = self.winfo_screenheight()
            x = (sw - width) // 2
            y = (sh - height) // 2
        else:
            x = px + (pw - width) // 2
            y = py + (ph - height) // 2

        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")

    def close_modal(self) -> None:
        """Release grab, destroy modal, and notify parent."""
        try:
            self.grab_release()
        except Exception:
            pass
        if self._on_close_callback is not None:
            self._on_close_callback()
        self.destroy()


class SnippetModal(_BaseModal):
    """Modal dialog for creating or editing a snippet with category selection."""

    def __init__(
        self,
        parent: ctk.CTk,
        on_save: Callable[[str, str, str, str, int | None], None],
        snippet: dict[str, Any] | None = None,
        initial_content: str = "",
        initial_category: str = DEFAULT_CATEGORY,
        existing_categories: list[str] | None = None,
        on_close_callback: Callable[[], None] | None = None,
    ) -> None:
        is_edit = snippet is not None
        super().__init__(
            parent=parent,
            title="Edit Snippet" if is_edit else "Snippet Baru",
            width=420,
            height=520,
            on_close_callback=on_close_callback,
        )
        self._on_save = on_save
        self._snippet_id = int(snippet["id"]) if is_edit else None

        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=18, pady=16)

        heading = ctk.CTkLabel(
            container,
            text="Edit Snippet" if is_edit else "Tambah Snippet Baru",
            font=("Segoe UI", 16, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        heading.pack(fill="x", pady=(0, 10))

        # Title
        ctk.CTkLabel(
            container,
            text="Judul Snippet",
            font=("Segoe UI", 12, "bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        self.title_entry = ctk.CTkEntry(
            container,
            height=34,
            corner_radius=8,
            fg_color=BG_INPUT,
            border_color=BORDER_DEFAULT,
            border_width=1,
            text_color=TEXT_PRIMARY,
            placeholder_text="Contoh: Git Commit Cepat",
        )
        self.title_entry.pack(fill="x", pady=(0, 10))

        # Category (pilih dari daftar atau ketik kategori baru)
        ctk.CTkLabel(
            container,
            text="Kategori (pilih atau ketik kategori baru)",
            font=("Segoe UI", 12, "bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        category_choices = _merge_category_choices(existing_categories)
        self.category_combo = ctk.CTkComboBox(
            container,
            values=category_choices,
            height=34,
            corner_radius=8,
            fg_color=BG_INPUT,
            border_color=BORDER_DEFAULT,
            border_width=1,
            button_color="#3F3F46",
            button_hover_color="#52525B",
            dropdown_fg_color="#27272A",
            dropdown_hover_color=ACCENT,
            text_color=TEXT_PRIMARY,
        )
        self.category_combo.pack(fill="x", pady=(0, 10))

        # Tags
        ctk.CTkLabel(
            container,
            text="Tag Tambahan (opsional, pisahkan dengan koma)",
            font=("Segoe UI", 12, "bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        self.tags_entry = ctk.CTkEntry(
            container,
            height=34,
            corner_radius=8,
            fg_color=BG_INPUT,
            border_color=BORDER_DEFAULT,
            border_width=1,
            text_color=TEXT_PRIMARY,
            placeholder_text="Contoh: push, build, debug",
        )
        self.tags_entry.pack(fill="x", pady=(0, 10))

        # Bottom area anchored before expanding textbox so buttons never clip
        bottom_area = ctk.CTkFrame(container, fg_color="transparent")
        bottom_area.pack(side="bottom", fill="x")

        ctk.CTkLabel(
            bottom_area,
            text="Tip: Gunakan {{variabel}} untuk input dinamis. Tekan Ctrl+Enter untuk simpan.",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
            anchor="w",
        ).pack(fill="x", pady=(6, 2))

        self.error_label = ctk.CTkLabel(
            bottom_area,
            text="",
            font=("Segoe UI", 11),
            text_color=ERROR_TEXT,
            anchor="w",
        )
        self.error_label.pack(fill="x", pady=(0, 6))

        btn_row = ctk.CTkFrame(bottom_area, fg_color="transparent")
        btn_row.pack(fill="x")

        ctk.CTkButton(
            btn_row,
            text="Batal",
            width=90,
            height=34,
            corner_radius=8,
            fg_color=BTN_NEUTRAL,
            hover_color=BTN_NEUTRAL_HOVER,
            text_color=TEXT_PRIMARY,
            command=self.close_modal,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_row,
            text="Simpan",
            width=110,
            height=34,
            corner_radius=8,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
            command=self._submit,
        ).pack(side="right")

        # Content
        ctk.CTkLabel(
            container,
            text="Isi Snippet",
            font=("Segoe UI", 12, "bold"),
            text_color=TEXT_SECONDARY,
            anchor="w",
        ).pack(fill="x", pady=(0, 4))

        self.content_box = ctk.CTkTextbox(
            container,
            height=105,
            corner_radius=8,
            fg_color=BG_INPUT,
            border_color=BORDER_DEFAULT,
            border_width=1,
            text_color=TEXT_PRIMARY,
            font=("Consolas", 12),
        )
        self.content_box.pack(fill="both", expand=True)

        # Pre-fill values
        if snippet is not None:
            self.title_entry.insert(0, str(snippet.get("title", "")))
            self.category_combo.set(
                normalize_category(str(snippet.get("category", DEFAULT_CATEGORY)))
            )
            self.tags_entry.insert(0, str(snippet.get("tags", "")))
            self.content_box.insert("1.0", str(snippet.get("content", "")))
        else:
            default_cat = (
                DEFAULT_CATEGORY
                if initial_category.lower() == "semua"
                else normalize_category(initial_category)
            )
            self.category_combo.set(default_cat)
            if initial_content:
                self.content_box.insert("1.0", initial_content)

        self.bind("<Control-Return>", lambda _e: self._submit())
        self.after(40, self.title_entry.focus_set)

    def _submit(self) -> None:
        title = self.title_entry.get().strip()
        category = normalize_category(self.category_combo.get())
        tags = self.tags_entry.get().strip()
        content = self.content_box.get("1.0", "end-1c")

        if not title:
            self.error_label.configure(text="Judul snippet tidak boleh kosong.")
            self.title_entry.focus_set()
            return
        if not content.strip():
            self.error_label.configure(text="Isi snippet tidak boleh kosong.")
            self.content_box.focus_set()
            return

        self._on_save(title, content, category, tags, self._snippet_id)
        self.close_modal()


class VariableModal(_BaseModal):
    """Fast modal dialog to fill dynamic {{variable}} placeholders in a snippet."""

    def __init__(
        self,
        parent: ctk.CTk,
        snippet_title: str,
        template: str,
        variables: list[str],
        on_submit: Callable[[str], None],
        on_close_callback: Callable[[], None] | None = None,
    ) -> None:
        dynamic_height = min(500, 185 + len(variables) * 70)
        super().__init__(
            parent=parent,
            title="Isi Variabel Snippet",
            width=390,
            height=dynamic_height,
            on_close_callback=on_close_callback,
        )
        self._template = template
        self._on_submit = on_submit
        self._entries: dict[str, ctk.CTkEntry] = {}

        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.pack(fill="both", expand=True, padx=18, pady=16)

        ctk.CTkLabel(
            outer,
            text=snippet_title,
            font=("Segoe UI", 15, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).pack(fill="x")

        ctk.CTkLabel(
            outer,
            text="Isi nilai variabel lalu tekan Enter untuk menyalin:",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
            anchor="w",
        ).pack(fill="x", pady=(2, 10))

        btn_row = ctk.CTkFrame(outer, fg_color="transparent")
        btn_row.pack(side="bottom", fill="x")

        ctk.CTkButton(
            btn_row,
            text="Batal",
            width=84,
            height=34,
            corner_radius=8,
            fg_color=BTN_NEUTRAL,
            hover_color=BTN_NEUTRAL_HOVER,
            text_color=TEXT_PRIMARY,
            command=self.close_modal,
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_row,
            text="Salin Hasil",
            width=120,
            height=34,
            corner_radius=8,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
            command=self._submit,
        ).pack(side="right")

        form_parent: ctk.CTkBaseClass
        if len(variables) > 4:
            form_parent = ctk.CTkScrollableFrame(
                outer,
                fg_color="transparent",
                scrollbar_button_color="#3F3F46",
            )
            form_parent.pack(fill="both", expand=True, pady=(0, 10))
        else:
            form_parent = ctk.CTkFrame(outer, fg_color="transparent")
            form_parent.pack(fill="both", expand=True, pady=(0, 10))

        first_entry: ctk.CTkEntry | None = None
        for var_name in variables:
            ctk.CTkLabel(
                form_parent,
                text=var_name,
                font=("Consolas", 12, "bold"),
                text_color="#93C5FD",
                anchor="w",
            ).pack(fill="x", pady=(0, 3))

            entry = ctk.CTkEntry(
                form_parent,
                height=34,
                corner_radius=8,
                fg_color=BG_INPUT,
                border_color=BORDER_DEFAULT,
                border_width=1,
                text_color=TEXT_PRIMARY,
                placeholder_text=f"Masukkan {var_name}...",
            )
            entry.pack(fill="x", pady=(0, 9))
            entry.bind("<Return>", lambda _e: self._submit())
            self._entries[var_name] = entry
            if first_entry is None:
                first_entry = entry

        self.bind("<Return>", lambda _e: self._submit())
        if first_entry is not None:
            self.after(40, first_entry.focus_set)

    def _submit(self) -> None:
        values = {name: entry.get() for name, entry in self._entries.items()}
        rendered = render_snippet_template(self._template, values)
        self.close_modal()
        self._on_submit(rendered)
