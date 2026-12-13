"""Main Spotlight/Raycast-style CustomTkinter window for ClipSnap."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk
import pyperclip

from database import Database
from ui.item_card import (
    ACCENT,
    ACCENT_HOVER,
    BG_CARD,
    BORDER_DEFAULT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    HistoryCard,
    SnippetCard,
    extract_variables,
)
from ui.modals import SnippetModal, VariableModal
from watcher import ClipboardWatcher


WINDOW_WIDTH = 460
WINDOW_HEIGHT = 600
BG_WINDOW = "#18181B"
BG_SURFACE = "#202024"
TOAST_BG = "#14532D"
TOAST_TEXT = "#86EFAC"

INITIAL_RENDER_BATCH = 12
INCREMENTAL_RENDER_BATCH = 8
SEARCH_DEBOUNCE_MS = 100


class ClipSnapWindow(ctk.CTk):
    """Main application window with History/Snippet tabs, category filter, and smooth search."""

    def __init__(
        self,
        db: Database,
        watcher: ClipboardWatcher | None = None,
    ) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        super().__init__()

        self.db = db
        self.watcher = watcher

        self._active_tab: str = "history"
        self._active_category: str = "Semua"
        self._active_modal: ctk.CTkToplevel | None = None
        self._hide_after_id: str | None = None
        self._toast_after_id: str | None = None
        self._search_after_id: str | None = None
        self._batch_after_id: str | None = None
        self._render_token: int = 0
        self._history_dirty: bool = True
        self._snippets_dirty: bool = True
        self._last_rendered_key: tuple[str, str, str] | None = None
        self._last_category_state: tuple[tuple[str, ...], str] | None = None
        self._is_closing = False

        self.title("ClipSnap")
        self.configure(fg_color=BG_WINDOW)
        self.resizable(False, False)
        self._center_window()

        self.protocol("WM_DELETE_WINDOW", self.hide_window)
        self.bind("<Escape>", self._handle_escape)

        self._build_ui()
        self.refresh_list(force=True)
        self.after(60, self._focus_search_entry)

    def _center_window(self) -> None:
        self.update_idletasks()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = (screen_w - WINDOW_WIDTH) // 2
        y = (screen_h - WINDOW_HEIGHT) // 2
        self.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}+{max(0, x)}+{max(0, y)}")

    def _build_ui(self) -> None:
        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=16, pady=(14, 10))

        brand_wrap = ctk.CTkFrame(header, fg_color="transparent")
        brand_wrap.pack(side="left")

        ctk.CTkLabel(
            brand_wrap,
            text="ClipSnap",
            font=("Segoe UI", 18, "bold"),
            text_color=TEXT_PRIMARY,
        ).pack(side="left")

        ctk.CTkLabel(
            brand_wrap,
            text="Alt+Shift+V",
            font=("Consolas", 10),
            text_color=TEXT_MUTED,
            fg_color=BG_CARD,
            corner_radius=6,
            padx=7,
            pady=2,
        ).pack(side="left", padx=(8, 0))

        self.toast_label = ctk.CTkLabel(
            header,
            text="",
            font=("Segoe UI", 11, "bold"),
            text_color=TOAST_TEXT,
            fg_color="transparent",
            corner_radius=8,
            padx=10,
            pady=3,
        )
        self.toast_label.pack(side="right")

        # Instant search bar
        search_wrap = ctk.CTkFrame(
            self,
            fg_color=BG_CARD,
            corner_radius=10,
            border_width=1,
            border_color=BORDER_DEFAULT,
        )
        search_wrap.pack(fill="x", padx=16, pady=(0, 10))

        self.search_var = ctk.StringVar(value="")
        self.search_entry = ctk.CTkEntry(
            search_wrap,
            textvariable=self.search_var,
            height=36,
            border_width=0,
            fg_color="transparent",
            text_color=TEXT_PRIMARY,
            placeholder_text="Cari riwayat, snippet, atau kategori...",
            placeholder_text_color=TEXT_MUTED,
            font=("Segoe UI", 13),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(10, 4))
        self.search_entry.bind("<KeyRelease>", self._on_search_key_release)

        self.clear_search_btn = ctk.CTkButton(
            search_wrap,
            text="✕",
            width=28,
            height=28,
            corner_radius=7,
            fg_color="transparent",
            hover_color="#3F3F46",
            text_color=TEXT_SECONDARY,
            font=("Segoe UI", 12),
            command=self._clear_search,
        )

        # Tab bar + secondary action
        self.nav_row = ctk.CTkFrame(self, fg_color="transparent")
        self.nav_row.pack(fill="x", padx=16, pady=(0, 8))

        tab_group = ctk.CTkFrame(
            self.nav_row,
            fg_color=BG_SURFACE,
            corner_radius=9,
            border_width=1,
            border_color=BORDER_DEFAULT,
        )
        tab_group.pack(side="left")

        self.history_tab_btn = ctk.CTkButton(
            tab_group,
            text="Riwayat",
            width=92,
            height=30,
            corner_radius=7,
            font=("Segoe UI", 12, "bold"),
            command=lambda: self.switch_tab("history"),
        )
        self.history_tab_btn.pack(side="left", padx=3, pady=3)

        self.snippet_tab_btn = ctk.CTkButton(
            tab_group,
            text="Snippet",
            width=92,
            height=30,
            corner_radius=7,
            font=("Segoe UI", 12, "bold"),
            command=lambda: self.switch_tab("snippets"),
        )
        self.snippet_tab_btn.pack(side="left", padx=(0, 3), pady=3)

        self.new_snippet_btn = ctk.CTkButton(
            self.nav_row,
            text="+ Snippet Baru",
            width=116,
            height=32,
            corner_radius=8,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=TEXT_PRIMARY,
            font=("Segoe UI", 12, "bold"),
            command=lambda: self._open_snippet_modal(),
        )

        self.count_label = ctk.CTkLabel(
            self.nav_row,
            text="",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
        )

        # Category filter bar (shown when Snippet tab is active)
        self.category_bar = ctk.CTkFrame(self, fg_color="transparent")

        # Scrollable cards area
        self.list_frame = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color="#3F3F46",
            scrollbar_button_hover_color="#52525B",
        )
        self.list_frame.pack(fill="both", expand=True, padx=12, pady=(0, 6))

        # Footer hints
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(
            footer,
            text="Klik item untuk menyalin  •  Esc sembunyikan ke tray",
            font=("Segoe UI", 11),
            text_color=TEXT_MUTED,
            anchor="w",
        ).pack(side="left")

        self._update_tab_styles()

    # ------------------------------------------------------------------
    # Tab, category pills, debounced search & batched rendering
    # ------------------------------------------------------------------

    def switch_tab(self, tab_name: str) -> None:
        """Switch between 'history' and 'snippets' tabs."""
        if tab_name not in ("history", "snippets") or tab_name == self._active_tab:
            return
        self._active_tab = tab_name
        self._update_tab_styles()
        self.refresh_list(force=True, reset_scroll=True)
        self._focus_search_entry()

    def _update_tab_styles(self) -> None:
        if self._active_tab == "history":
            self.history_tab_btn.configure(
                fg_color=ACCENT,
                hover_color=ACCENT_HOVER,
                text_color=TEXT_PRIMARY,
            )
            self.snippet_tab_btn.configure(
                fg_color="transparent",
                hover_color=BG_CARD,
                text_color=TEXT_SECONDARY,
            )
            self.new_snippet_btn.pack_forget()
            self.category_bar.pack_forget()
            self.count_label.pack(side="right", padx=(0, 4))
        else:
            self.snippet_tab_btn.configure(
                fg_color=ACCENT,
                hover_color=ACCENT_HOVER,
                text_color=TEXT_PRIMARY,
            )
            self.history_tab_btn.configure(
                fg_color="transparent",
                hover_color=BG_CARD,
                text_color=TEXT_SECONDARY,
            )
            self.count_label.pack_forget()
            self.new_snippet_btn.pack(side="right")
            self.category_bar.pack(
                fill="x",
                padx=16,
                pady=(0, 8),
                after=self.nav_row,
            )
            self._render_category_pills()

    def _render_category_pills(self) -> None:
        """Render wrapping category filter pills for the Snippet tab."""
        db_categories = self.db.get_snippet_categories()
        all_categories = ["Semua", *db_categories]

        # Reset to 'Semua' if active category no longer exists
        if not any(c.lower() == self._active_category.lower() for c in all_categories):
            self._active_category = "Semua"

        state_key = (tuple(all_categories), self._active_category.lower())
        if state_key == self._last_category_state:
            return
        self._last_category_state = state_key

        for child in self.category_bar.winfo_children():
            child.destroy()

        max_row_width = WINDOW_WIDTH - 36
        current_row = ctk.CTkFrame(self.category_bar, fg_color="transparent")
        current_row.pack(fill="x", pady=(0, 4))
        used_width = 0

        for cat in all_categories:
            pill_w = max(56, len(cat) * 8 + 20)
            if used_width > 0 and used_width + pill_w > max_row_width:
                current_row = ctk.CTkFrame(self.category_bar, fg_color="transparent")
                current_row.pack(fill="x", pady=(0, 4))
                used_width = 0

            is_active = cat.lower() == self._active_category.lower()
            btn = ctk.CTkButton(
                current_row,
                text=cat,
                width=pill_w,
                height=26,
                corner_radius=13,
                font=("Segoe UI", 11, "bold" if is_active else "normal"),
                fg_color=ACCENT if is_active else BG_CARD,
                hover_color=ACCENT_HOVER if is_active else "#3F3F46",
                border_width=0 if is_active else 1,
                border_color=BORDER_DEFAULT,
                text_color=TEXT_PRIMARY if is_active else TEXT_SECONDARY,
                command=lambda c=cat: self._select_category(c),
            )
            btn.pack(side="left", padx=(0, 6))
            used_width += pill_w + 6

    def _select_category(self, category: str) -> None:
        if category.lower() == self._active_category.lower():
            return
        self._active_category = category
        self._render_category_pills()
        self.refresh_list(force=True, reset_scroll=True)
        self._focus_search_entry()

    def _on_search_key_release(self, _event: Any = None) -> None:
        query = self.search_var.get()
        if query:
            self.clear_search_btn.pack(side="right", padx=(0, 4))
        else:
            self.clear_search_btn.pack_forget()

        if self._search_after_id is not None:
            self.after_cancel(self._search_after_id)
        self._search_after_id = self.after(
            SEARCH_DEBOUNCE_MS,
            lambda: self.refresh_list(force=True, reset_scroll=True),
        )

    def _clear_search(self) -> None:
        if self._search_after_id is not None:
            self.after_cancel(self._search_after_id)
            self._search_after_id = None
        self.search_var.set("")
        self.clear_search_btn.pack_forget()
        self.refresh_list(force=True, reset_scroll=True)
        self._focus_search_entry()

    def _cancel_pending_batch(self) -> None:
        if self._batch_after_id is not None:
            try:
                self.after_cancel(self._batch_after_id)
            except Exception:
                pass
            self._batch_after_id = None

    def _reset_scroll_top(self) -> None:
        try:
            self.list_frame._parent_canvas.yview_moveto(0.0)
        except Exception:
            pass

    def refresh_list(self, force: bool = False, reset_scroll: bool = False) -> None:
        """Re-render the active tab smoothly using batched card creation."""
        if self._is_closing:
            return

        query = self.search_var.get()
        if query:
            self.clear_search_btn.pack(side="right", padx=(0, 4))
        else:
            self.clear_search_btn.pack_forget()

        render_key = (self._active_tab, self._active_category.lower(), query)
        dirty = self._history_dirty if self._active_tab == "history" else self._snippets_dirty
        if not force and not dirty and render_key == self._last_rendered_key:
            return

        self._cancel_pending_batch()
        self._render_token += 1
        token = self._render_token
        self._last_rendered_key = render_key

        if self._active_tab == "snippets":
            self._render_category_pills()

        for child in self.list_frame.winfo_children():
            child.destroy()

        if reset_scroll:
            self._reset_scroll_top()

        if self._active_tab == "history":
            self._history_dirty = False
            items = self.db.get_history(query)
            self.count_label.configure(text=f"{len(items)} item")
            if not items:
                self._render_empty_state(
                    "Belum ada riwayat clipboard."
                    if not query.strip()
                    else "Tidak ada riwayat yang cocok."
                )
                return
            self._render_cards_batched(items, mode="history", start_idx=0, token=token)
        else:
            self._snippets_dirty = False
            snippets = self.db.get_snippets(
                search_query=query,
                category=self._active_category,
            )
            if not snippets:
                if query.strip():
                    msg = "Tidak ada snippet yang cocok."
                elif self._active_category.lower() != "semua":
                    msg = f"Belum ada snippet di kategori '{self._active_category}'."
                else:
                    msg = "Belum ada snippet. Klik '+ Snippet Baru' untuk membuat."
                self._render_empty_state(msg)
                return
            self._render_cards_batched(snippets, mode="snippets", start_idx=0, token=token)

    def _render_cards_batched(
        self,
        records: list[dict[str, Any]],
        mode: str,
        start_idx: int,
        token: int,
    ) -> None:
        if self._is_closing or token != self._render_token:
            return

        batch_size = INITIAL_RENDER_BATCH if start_idx == 0 else INCREMENTAL_RENDER_BATCH
        end_idx = min(len(records), start_idx + batch_size)

        for row in records[start_idx:end_idx]:
            if mode == "history":
                card = HistoryCard(
                    self.list_frame,
                    item=row,
                    on_copy=self._copy_and_hide,
                    on_toggle_pin=self._toggle_pin,
                    on_save_snippet=lambda text: self._open_snippet_modal(
                        initial_content=text
                    ),
                    on_delete=self._delete_history,
                )
            else:
                card = SnippetCard(
                    self.list_frame,
                    snippet=row,
                    on_select=self._handle_snippet_click,
                    on_edit=lambda s: self._open_snippet_modal(snippet=s),
                    on_delete=self._delete_snippet,
                )
            card.pack(fill="x", padx=4, pady=(0, 8))

        if end_idx < len(records):
            self._batch_after_id = self.after(
                8,
                lambda: self._render_cards_batched(records, mode, end_idx, token),
            )
        else:
            self._batch_after_id = None

    def _render_empty_state(self, message: str) -> None:
        ctk.CTkLabel(
            self.list_frame,
            text=message,
            font=("Segoe UI", 13),
            text_color=TEXT_MUTED,
            justify="center",
            wraplength=360,
        ).pack(pady=60)

    # ------------------------------------------------------------------
    # Item actions & Modals
    # ------------------------------------------------------------------

    def _toggle_pin(self, item_id: int) -> None:
        self.db.toggle_pin_history(item_id)
        self._history_dirty = True
        self.refresh_list(force=True)

    def _delete_history(self, item_id: int) -> None:
        self.db.delete_history(item_id)
        self._history_dirty = True
        self.refresh_list(force=True)

    def _delete_snippet(self, snippet_id: int) -> None:
        self.db.delete_snippet(snippet_id)
        self._snippets_dirty = True
        self._last_category_state = None
        self.refresh_list(force=True)

    def _handle_snippet_click(self, snippet: dict[str, Any]) -> None:
        template = str(snippet["content"])
        variables = extract_variables(template)
        if not variables:
            self._copy_and_hide(template)
            return

        self._close_active_modal()
        self._active_modal = VariableModal(
            parent=self,
            snippet_title=str(snippet["title"]),
            template=template,
            variables=variables,
            on_submit=self._copy_and_hide,
            on_close_callback=self._clear_modal_ref,
        )

    def _open_snippet_modal(
        self,
        snippet: dict[str, Any] | None = None,
        initial_content: str = "",
    ) -> None:
        self._close_active_modal()
        self._active_modal = SnippetModal(
            parent=self,
            on_save=self._save_snippet,
            snippet=snippet,
            initial_content=initial_content,
            initial_category=self._active_category,
            existing_categories=self.db.get_snippet_categories(),
            on_close_callback=self._clear_modal_ref,
        )

    def _save_snippet(
        self,
        title: str,
        content: str,
        category: str,
        tags: str,
        snippet_id: int | None,
    ) -> None:
        if snippet_id is None:
            self.db.add_snippet(
                title=title,
                content=content,
                category=category,
                tags=tags,
            )
            self._active_category = category
            if self._active_tab != "snippets":
                self._active_tab = "snippets"
                self._update_tab_styles()
        else:
            self.db.update_snippet(
                snippet_id=snippet_id,
                title=title,
                content=content,
                category=category,
                tags=tags,
            )
        self._snippets_dirty = True
        self._last_category_state = None
        self.refresh_list(force=True, reset_scroll=True)

    def _clear_modal_ref(self) -> None:
        self._active_modal = None

    def _close_active_modal(self) -> None:
        if self._active_modal is not None and self._active_modal.winfo_exists():
            self._active_modal.close_modal()
        self._active_modal = None

    # ------------------------------------------------------------------
    # Clipboard copy, toast feedback, visibility & thread-safe callbacks
    # ------------------------------------------------------------------

    def _copy_and_hide(self, text: str) -> None:
        if self.watcher is not None:
            self.watcher.mark_copied(text)
        try:
            pyperclip.copy(text)
        except Exception:
            self._show_toast("Gagal menyalin!", is_error=True)
            return

        self._show_toast("✓ Tersalin!")
        if self._hide_after_id is not None:
            self.after_cancel(self._hide_after_id)
        self._hide_after_id = self.after(380, self.hide_window)

    def _show_toast(self, message: str, is_error: bool = False) -> None:
        if self._toast_after_id is not None:
            self.after_cancel(self._toast_after_id)
        self.toast_label.configure(
            text=message,
            fg_color="#7F1D1D" if is_error else TOAST_BG,
            text_color="#FCA5A5" if is_error else TOAST_TEXT,
        )
        self._toast_after_id = self.after(1400, self._clear_toast)

    def _clear_toast(self) -> None:
        self._toast_after_id = None
        if not self._is_closing:
            self.toast_label.configure(text="", fg_color="transparent")

    def _focus_search_entry(self) -> None:
        if not self._is_closing and self.state() != "withdrawn":
            self.search_entry.focus_set()

    def _handle_escape(self, _event: Any = None) -> None:
        if self._active_modal is not None and self._active_modal.winfo_exists():
            self._close_active_modal()
            return
        self.hide_window()

    def show_window(self) -> None:
        """Bring ClipSnap to the front cleanly without unnecessary full redraws."""
        if self._is_closing:
            return
        if self._hide_after_id is not None:
            self.after_cancel(self._hide_after_id)
            self._hide_after_id = None

        had_search = bool(self.search_var.get())
        if had_search:
            self.search_var.set("")
            self.clear_search_btn.pack_forget()

        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(60, lambda: self.attributes("-topmost", False))
        self.focus_force()
        self.after(20, self._focus_search_entry)

        if had_search or (self._active_tab == "history" and self._history_dirty) or (
            self._active_tab == "snippets" and self._snippets_dirty
        ):
            self.refresh_list(force=True, reset_scroll=True)

    def hide_window(self) -> None:
        """Hide window to Windows system tray."""
        if self._is_closing:
            return
        if self._hide_after_id is not None:
            self.after_cancel(self._hide_after_id)
            self._hide_after_id = None
        self._cancel_pending_batch()
        self._close_active_modal()
        self.withdraw()

    def toggle_window(self) -> None:
        """Toggle visibility or bring window to front if buried behind other apps."""
        if self._is_closing:
            return
        if (
            self.state() == "withdrawn"
            or not self.winfo_viewable()
            or self.focus_displayof() is None
        ):
            self.show_window()
        else:
            self.hide_window()

    def notify_history_updated(self) -> None:
        """Thread-safe entrypoint for background watcher to refresh UI lazily."""
        if not self._is_closing:
            self.after(0, self._on_history_changed_on_ui)

    def _on_history_changed_on_ui(self) -> None:
        if self._is_closing:
            return
        self._history_dirty = True
        if (
            self._active_tab == "history"
            and self.state() != "withdrawn"
            and self.winfo_viewable()
        ):
            self.refresh_list(force=True, reset_scroll=True)

    def request_toggle_from_thread(self) -> None:
        """Thread-safe entrypoint for global hotkey / tray icon."""
        if not self._is_closing:
            self.after(0, self.toggle_window)

    def request_show_from_thread(self) -> None:
        """Thread-safe entrypoint for tray 'Buka ClipSnap' action."""
        if not self._is_closing:
            self.after(0, self.show_window)

    def shutdown_ui(self) -> None:
        """Destroy the Tkinter root cleanly on application exit."""
        self._is_closing = True
        self._cancel_pending_batch()
        for timer_id in (self._hide_after_id, self._toast_after_id, self._search_after_id):
            if timer_id is not None:
                try:
                    self.after_cancel(timer_id)
                except Exception:
                    pass
        self._close_active_modal()
        try:
            self.quit()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass
