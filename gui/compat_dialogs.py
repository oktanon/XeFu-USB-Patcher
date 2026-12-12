#!/usr/bin/env python3
"""Modal dialogs for ConsoleMods compatibility details (13-XeFu matrix) and game list browser."""

from __future__ import annotations

import threading
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

import compat_db
import patch_xefu


def _make_status_pill(parent: ctk.CTkBaseClass, status: str, lang: str, short: bool = False) -> ctk.CTkLabel:
    meta = compat_db.get_status_meta(status)
    text = meta.get_short(lang) if short else meta.get_label(lang)
    return ctk.CTkLabel(
        parent,
        text=f" {text} ",
        fg_color=meta.bg,
        text_color=meta.fg,
        corner_radius=6,
        font=ctk.CTkFont(size=11, weight="bold"),
        padx=6,
        pady=2,
    )


class CompatDetailsDialog(ctk.CTkToplevel):
    """Full compatibility matrix across all 13 XeFu builds, Known Issues, Tested By, and Wiki links."""

    def __init__(
        self,
        parent_app,
        entry: Optional[compat_db.CompatEntry],
        match: Optional[compat_db.CompatMatch],
        recommendation: Optional[compat_db.XefuRecommendation],
        available_xefu: Dict[str, bool],
        current_xefu: str,
        matching_configs: List[str],
        title_id_hex: str,
        on_select_xefu: Callable[[str], None],
        on_change_match: Callable[[], None],
    ) -> None:
        super().__init__(parent_app)
        self.app = parent_app
        self.entry = entry
        self.match = match
        self.recommendation = recommendation
        self.available_xefu = available_xefu
        self.current_xefu = current_xefu
        self.matching_configs = matching_configs
        self.title_id_hex = title_id_hex
        self.on_select_xefu = on_select_xefu
        self.on_change_match = on_change_match
        self._row_buttons: Dict[str, ctk.CTkButton] = {}
        self._row_frames: Dict[str, ctk.CTkFrame] = {}

        lang = parent_app.lang
        display_name = entry.name if entry else self._tr("details_no_entry")
        self.title(self._tr("dlg_details_title", name=display_name))
        self.geometry("800x690")
        self.minsize(700, 560)
        self.transient(parent_app)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # === TOP SUMMARY HEADER ===
        hdr = ctk.CTkFrame(self)
        hdr.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        hdr.grid_columnconfigure(0, weight=1)

        title_lbl = ctk.CTkLabel(
            hdr, text=display_name, font=ctk.CTkFont(size=17, weight="bold"), anchor="w", wraplength=540
        )
        title_lbl.grid(row=0, column=0, sticky="w", padx=12, pady=(10, 2))

        overall_status = entry.best_status() if entry else "unknown"
        pill_box = ctk.CTkFrame(hdr, fg_color="transparent")
        pill_box.grid(row=0, column=1, sticky="e", padx=12, pady=(10, 2))
        _make_status_pill(pill_box, overall_status, lang, short=False).pack(side="right")

        match_desc = self._format_match_desc()
        sub_row = ctk.CTkFrame(hdr, fg_color="transparent")
        sub_row.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(2, 10))
        sub_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            sub_row,
            text=match_desc,
            font=ctk.CTkFont(size=12),
            text_color=("gray35", "gray72"),
            anchor="w",
            wraplength=560,
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            sub_row,
            text=self._tr("details_btn_change_match"),
            width=140,
            height=28,
            command=self._handle_change_match,
        ).grid(row=0, column=1, sticky="e", padx=(8, 0))

        # === RECOMMENDED XEFU & CONFIGS CARD ===
        rec_fn = recommendation.recommended_filename if recommendation else "config_loader_xefu7.xex"
        rec_st = recommendation.recommended_status if recommendation else "unknown"
        rec_meta = compat_db.get_status_meta(rec_st)

        rec_card = ctk.CTkFrame(self, border_width=2, border_color=rec_meta.bg)
        rec_card.grid(row=1, column=0, sticky="ew", padx=14, pady=6)
        rec_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            rec_card,
            text=self._tr("details_rec_card", xefu=rec_fn),
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 2))

        self.use_rec_btn = ctk.CTkButton(
            rec_card,
            text=self._tr("details_btn_use_rec"),
            width=150,
            height=28,
            command=lambda fn=rec_fn: self._select_xefu(fn),
        )
        self.use_rec_btn.grid(row=0, column=1, padx=12, pady=(8, 2))

        reason_txt = self._tr(recommendation.reason_key) if recommendation else self._tr("rec_reason_default")
        ctk.CTkLabel(
            rec_card,
            text=reason_txt,
            font=ctk.CTkFont(size=12),
            text_color=("gray30", "gray78"),
            anchor="w",
            wraplength=730,
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 4))

        if matching_configs:
            cfg_txt = self._tr("details_cfg_yes", names=", ".join(matching_configs[:5]))
            cfg_color = ("#1a7f37", "#4ade80")
        elif title_id_hex:
            cfg_txt = self._tr("details_cfg_no", tid=title_id_hex)
            cfg_color = ("gray35", "gray70")
        else:
            cfg_txt = ""
            cfg_color = ("gray35", "gray70")
        if cfg_txt:
            ctk.CTkLabel(
                rec_card,
                text=cfg_txt,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=cfg_color,
                anchor="w",
            ).grid(row=2, column=0, columnspan=2, sticky="w", padx=12, pady=(0, 8))

        # === MATRIX OF ALL 13 XEFU BUILDS ===
        matrix_wrap = ctk.CTkFrame(self)
        matrix_wrap.grid(row=2, column=0, sticky="nsew", padx=14, pady=6)
        matrix_wrap.grid_columnconfigure(0, weight=1)
        matrix_wrap.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            matrix_wrap,
            text=self._tr("details_matrix_title"),
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 4))

        self.matrix_scroll = ctk.CTkScrollableFrame(matrix_wrap)
        self.matrix_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.matrix_scroll.grid_columnconfigure(0, weight=1)

        has_pack_info = bool(available_xefu and any(available_xefu.values()))
        for idx, prof in enumerate(patch_xefu.XEFU_PROFILES):
            st = entry.status_for_profile(prof.filename) if entry else "unknown"
            in_pack = True if not has_pack_info else bool(available_xefu.get(prof.filename, False))
            is_rec = prof.filename == rec_fn
            is_sel = prof.filename == self.current_xefu

            row_frame = ctk.CTkFrame(
                self.matrix_scroll,
                border_width=2 if is_sel else (1 if is_rec else 0),
                border_color=("#2563eb", "#60a5fa") if is_sel else ("#16a34a", "#4ade80"),
            )
            row_frame.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            row_frame.grid_columnconfigure(1, weight=1)
            self._row_frames[prof.filename] = row_frame

            prefix = "★ " if is_rec else ""
            name_lbl = ctk.CTkLabel(
                row_frame,
                text=f"{prefix}{prof.filename}",
                font=ctk.CTkFont(size=12, weight="bold"),
                width=205,
                anchor="w",
            )
            name_lbl.grid(row=0, column=0, sticky="w", padx=(10, 6), pady=6)

            col_lbl = ctk.CTkLabel(
                row_frame,
                text=f"[{prof.compat_key}]",
                font=ctk.CTkFont(size=11),
                text_color=("gray40", "gray68"),
                width=42,
                anchor="w",
            )
            col_lbl.grid(row=0, column=1, sticky="w", padx=2, pady=6)

            pill = _make_status_pill(row_frame, st, lang, short=False)
            pill.grid(row=0, column=2, padx=6, pady=6)

            pack_txt = self._tr("details_in_pack" if in_pack else "details_missing_pack")
            pack_color = ("#1a7f37", "#4ade80") if in_pack else ("#b91c1c", "#f87171")
            ctk.CTkLabel(
                row_frame,
                text=pack_txt,
                font=ctk.CTkFont(size=11),
                text_color=pack_color,
                width=78,
                anchor="e",
            ).grid(row=0, column=3, padx=6, pady=6)

            btn = ctk.CTkButton(
                row_frame,
                text=self._tr("details_btn_selected" if is_sel else "details_btn_select"),
                width=86,
                height=26,
                state="disabled" if (is_sel or not in_pack) else "normal",
                command=lambda fn=prof.filename: self._select_xefu(fn),
            )
            btn.grid(row=0, column=4, padx=(4, 10), pady=6)
            self._row_buttons[prof.filename] = btn

        # === KNOWN ISSUES & TESTERS ===
        notes_frame = ctk.CTkFrame(self)
        notes_frame.grid(row=3, column=0, sticky="ew", padx=14, pady=6)
        notes_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            notes_frame,
            text=self._tr("details_issues_title"),
            font=ctk.CTkFont(size=13, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 4))

        issues_box = ctk.CTkTextbox(notes_frame, height=82, font=ctk.CTkFont(size=12))
        issues_box.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 4))
        issues_text = (entry.known_issues if entry and entry.known_issues else self._tr("compat_no_issues"))
        issues_box.insert("1.0", issues_text)
        issues_box.configure(state="disabled")

        testers = entry.tested_by if entry and entry.tested_by else self._tr("details_unknown_tester")
        ctk.CTkLabel(
            notes_frame,
            text=self._tr("details_tested_by", testers=testers),
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray70"),
            anchor="w",
            wraplength=730,
        ).grid(row=2, column=0, sticky="w", padx=12, pady=(0, 8))

        # === FOOTER ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=4, column=0, sticky="ew", padx=14, pady=(4, 12))
        footer.grid_columnconfigure(2, weight=1)

        ctk.CTkButton(
            footer,
            text=self._tr("btn_wiki_compat"),
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray88"),
            command=lambda: webbrowser.open(compat_db.CONSOLEMODS_COMPAT_URL),
        ).grid(row=0, column=0, padx=(0, 6))

        ctk.CTkButton(
            footer,
            text=self._tr("btn_wiki_xefu"),
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray88"),
            command=lambda: webbrowser.open(compat_db.CONSOLEMODS_XEFU_URL),
        ).grid(row=0, column=1, padx=6)

        ctk.CTkButton(footer, text=self._tr("btn_close"), width=100, command=self.destroy).grid(
            row=0, column=3, sticky="e"
        )
        self._sync_selection_styles()

    def _tr(self, key: str, **kwargs: object) -> str:
        return self.app._tr(key, **kwargs)

    def _format_match_desc(self) -> str:
        if not self.match or self.entry is None:
            return self._tr("match_none")
        pct = int(round(self.match.confidence * 100))
        method_map = {
            "title_id": self._tr("match_title_id", pct=pct),
            "xbe_title": self._tr("match_xbe_title", pct=pct),
            "filename": self._tr("match_filename", pct=pct),
            "manual": self._tr("match_manual"),
        }
        m_label = method_map.get(self.match.method, self._tr("match_none"))
        via = self.match.matched_via or self.entry.name
        return self._tr("details_match_fmt", method=m_label, via=via)

    def _sync_selection_styles(self) -> None:
        rec_fn = self.recommendation.recommended_filename if self.recommendation else "config_loader_xefu7.xex"
        has_pack_info = bool(self.available_xefu and any(self.available_xefu.values()))
        for fn, btn in self._row_buttons.items():
            in_pack = True if not has_pack_info else bool(self.available_xefu.get(fn, False))
            is_sel = fn == self.current_xefu
            is_rec = fn == rec_fn
            btn.configure(
                text=self._tr("details_btn_selected" if is_sel else "details_btn_select"),
                state="disabled" if (is_sel or not in_pack) else "normal",
            )
            self._row_frames[fn].configure(
                border_width=2 if is_sel else (1 if is_rec else 0),
                border_color=("#2563eb", "#60a5fa") if is_sel else ("#16a34a", "#4ade80"),
            )
        rec_avail = True if not has_pack_info else bool(self.available_xefu.get(rec_fn, False))
        self.use_rec_btn.configure(state="disabled" if (self.current_xefu == rec_fn or not rec_avail) else "normal")

    def _select_xefu(self, filename: str) -> None:
        self.current_xefu = filename
        self.on_select_xefu(filename)
        self._sync_selection_styles()

    def _handle_change_match(self) -> None:
        self.destroy()
        self.on_change_match()


class CompatBrowserDialog(ctk.CTkToplevel):
    """Searchable & filterable browser of all ConsoleMods entries + mirror updater & HTML importer."""

    PAGE_SIZE = 60

    def __init__(
        self,
        parent_app,
        db: compat_db.CompatDatabase,
        has_loaded_game: bool,
        initial_query: str = "",
        on_pick_entry_for_game: Optional[Callable[[compat_db.CompatEntry], None]] = None,
        on_open_details: Optional[Callable[[compat_db.CompatEntry], None]] = None,
        on_db_updated: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(parent_app)
        self.app = parent_app
        self.db = db
        self.has_loaded_game = has_loaded_game
        self.on_pick_entry_for_game = on_pick_entry_for_game
        self.on_open_details = on_open_details
        self.on_db_updated = on_db_updated

        self._search_after_id: Optional[str] = None
        self._filtered: List[compat_db.CompatEntry] = []
        self._shown_count: int = 0

        self.title(self._tr("dlg_browser_title"))
        self.geometry("880x670")
        self.minsize(740, 540)
        self.transient(parent_app)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # === TOP DB TOOLBAR ===
        db_bar = ctk.CTkFrame(self)
        db_bar.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))
        db_bar.grid_columnconfigure(0, weight=1)

        self.db_info_lbl = ctk.CTkLabel(
            db_bar, text="", font=ctk.CTkFont(size=12), text_color=("gray30", "gray78"), anchor="w"
        )
        self.db_info_lbl.grid(row=0, column=0, sticky="w", padx=12, pady=(8, 4))

        btn_row = ctk.CTkFrame(db_bar, fg_color="transparent")
        btn_row.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 8))

        self.update_btn = ctk.CTkButton(
            btn_row, text=self._tr("browser_btn_update"), width=170, height=28, command=self._update_from_mirror
        )
        self.update_btn.pack(side="left", padx=(2, 6))

        self.import_btn = ctk.CTkButton(
            btn_row,
            text=self._tr("browser_btn_import_html"),
            width=190,
            height=28,
            command=self._import_html,
        )
        self.import_btn.pack(side="left", padx=6)

        ctk.CTkButton(
            btn_row,
            text=self._tr("btn_wiki_compat"),
            fg_color="transparent",
            border_width=1,
            text_color=("gray15", "gray88"),
            height=28,
            command=lambda: webbrowser.open(compat_db.CONSOLEMODS_COMPAT_URL),
        ).pack(side="left", padx=6)

        # === SEARCH & STATUS FILTER BAR ===
        flt = ctk.CTkFrame(self)
        flt.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 6))
        flt.grid_columnconfigure(0, weight=1)

        self.search_var = ctk.StringVar(value=initial_query)
        self.search_entry = ctk.CTkEntry(
            flt, textvariable=self.search_var, placeholder_text=self._tr("browser_search_ph")
        )
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(10, 8), pady=8)
        self.search_var.trace_add("write", lambda *_: self._schedule_filter())

        self._filter_label_to_key: Dict[str, str] = {}
        filter_labels: List[str] = [self._tr("browser_filter_all")]
        self._filter_label_to_key[filter_labels[0]] = "all"
        for key in ("official", "playable", "ingame", "menus", "unplayable", "untested"):
            lbl = compat_db.get_status_meta(key).get_label(self.app.lang)
            filter_labels.append(lbl)
            self._filter_label_to_key[lbl] = key

        self.filter_var = ctk.StringVar(value=filter_labels[0])
        self.filter_menu = ctk.CTkOptionMenu(
            flt, values=filter_labels, variable=self.filter_var, width=190, command=lambda _: self._apply_filter()
        )
        self.filter_menu.grid(row=0, column=1, padx=(0, 10), pady=8)

        # === PAGINATED RESULTS ===
        self.results_scroll = ctk.CTkScrollableFrame(self)
        self.results_scroll.grid(row=2, column=0, sticky="nsew", padx=14, pady=(0, 6))
        self.results_scroll.grid_columnconfigure(0, weight=1)

        # === FOOTER ===
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 12))
        footer.grid_columnconfigure(0, weight=1)

        self.count_lbl = ctk.CTkLabel(
            footer, text="", font=ctk.CTkFont(size=12), text_color=("gray35", "gray70"), anchor="w"
        )
        self.count_lbl.grid(row=0, column=0, sticky="w")

        ctk.CTkButton(footer, text=self._tr("btn_close"), width=100, command=self.destroy).grid(
            row=0, column=1, sticky="e"
        )

        self._refresh_db_info()
        self._apply_filter()

    def _tr(self, key: str, **kwargs: object) -> str:
        return self.app._tr(key, **kwargs)

    def _refresh_db_info(self) -> None:
        if self.db.is_loaded:
            self.db_info_lbl.configure(
                text=self._tr(
                    "browser_db_info",
                    count=len(self.db.entries),
                    tid_count=len(self.db.title_id_map),
                    src=self.db.source or "Cache",
                    date=self.db.updated_at or "-",
                )
            )
        else:
            self.db_info_lbl.configure(text=self._tr("browser_db_empty"))

    def _schedule_filter(self) -> None:
        if self._search_after_id is not None:
            try:
                self.after_cancel(self._search_after_id)
            except Exception:
                pass
        self._search_after_id = self.after(150, self._apply_filter)

    def _apply_filter(self) -> None:
        self._search_after_id = None
        query = self.search_var.get()
        status_key = self._filter_label_to_key.get(self.filter_var.get(), "all")
        self._filtered = self.db.search(query=query, status_filter=status_key)
        for child in self.results_scroll.winfo_children():
            child.destroy()
        self._shown_count = 0
        self._render_next_page()

    def _render_next_page(self) -> None:
        # Remove existing "load more" button if present
        for child in self.results_scroll.winfo_children():
            if getattr(child, "_is_load_more", False):
                child.destroy()

        start = self._shown_count
        end = min(len(self._filtered), start + self.PAGE_SIZE)
        lang = self.app.lang

        for idx in range(start, end):
            entry = self._filtered[idx]
            best_st = entry.best_status()
            rec = self.db.recommend_xefu(entry)

            row = ctk.CTkFrame(self.results_scroll)
            row.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            row.grid_columnconfigure(1, weight=1)

            _make_status_pill(row, best_st, lang, short=True).grid(row=0, column=0, padx=(8, 8), pady=6)

            info_col = ctk.CTkFrame(row, fg_color="transparent")
            info_col.grid(row=0, column=1, sticky="ew", pady=4)
            info_col.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                info_col, text=entry.name, font=ctk.CTkFont(size=13, weight="bold"), anchor="w"
            ).grid(row=0, column=0, sticky="w")

            sub_parts = [self._tr("browser_best_fmt", xefu=rec.best_overall_filename)]
            if entry.known_issues:
                snippet = entry.known_issues.replace("\n", " ")
                if len(snippet) > 95:
                    snippet = snippet[:92] + "..."
                sub_parts.append(snippet)
            ctk.CTkLabel(
                info_col,
                text=" | ".join(sub_parts),
                font=ctk.CTkFont(size=11),
                text_color=("gray35", "gray70"),
                anchor="w",
            ).grid(row=1, column=0, sticky="w")

            if self.on_open_details is not None:
                ctk.CTkButton(
                    row,
                    text=self._tr("browser_btn_details"),
                    width=84,
                    height=26,
                    command=lambda e=entry: self._open_entry_details(e),
                ).grid(row=0, column=2, padx=4, pady=6)

            if self.has_loaded_game and self.on_pick_entry_for_game is not None:
                ctk.CTkButton(
                    row,
                    text=self._tr("browser_btn_use_match"),
                    width=130,
                    height=26,
                    fg_color=("#15803d", "#16a34a"),
                    hover_color=("#166534", "#15803d"),
                    command=lambda e=entry: self._use_as_match(e),
                ).grid(row=0, column=3, padx=(4, 8), pady=6)

        self._shown_count = end
        remaining = len(self._filtered) - self._shown_count
        if remaining > 0:
            more_btn = ctk.CTkButton(
                self.results_scroll,
                text=self._tr("browser_load_more", rem=remaining),
                command=self._render_next_page,
            )
            setattr(more_btn, "_is_load_more", True)
            more_btn.grid(row=end, column=0, pady=8)

        self.count_lbl.configure(text=self._tr("browser_count_fmt", shown=self._shown_count, total=len(self._filtered)))

    def _open_entry_details(self, entry: compat_db.CompatEntry) -> None:
        if self.on_open_details is not None:
            self.on_open_details(entry)

    def _use_as_match(self, entry: compat_db.CompatEntry) -> None:
        if self.on_pick_entry_for_game is not None:
            self.on_pick_entry_for_game(entry)
        self.destroy()

    def _update_from_mirror(self) -> None:
        self.update_btn.configure(state="disabled", text=self._tr("browser_btn_updating"))
        self.import_btn.configure(state="disabled")

        def worker() -> None:
            try:
                count = self.db.download_from_mirror()
                if self.winfo_exists():
                    self.after(0, lambda c=count: self._on_update_done(c, None))
            except Exception as exc:
                if self.winfo_exists():
                    self.after(0, lambda e=str(exc): self._on_update_done(0, e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_done(self, count: int, err: Optional[str]) -> None:
        if not self.winfo_exists():
            return
        self.update_btn.configure(state="normal", text=self._tr("browser_btn_update"))
        self.import_btn.configure(state="normal")
        if err:
            messagebox.showerror(self._tr("dlg_browser_title"), self._tr("browser_update_err", err=err), parent=self)
            return
        self._refresh_db_info()
        self._apply_filter()
        if self.on_db_updated is not None:
            self.on_db_updated()
        messagebox.showinfo(self._tr("dlg_browser_title"), self._tr("browser_update_ok", count=count), parent=self)

    def _import_html(self) -> None:
        path = filedialog.askopenfilename(
            parent=self,
            title=self._tr("dlg_pick_html"),
            filetypes=[(self._tr("ft_html"), "*.html *.htm"), (self._tr("ft_all"), "*.*")],
        )
        if not path:
            return
        try:
            count = self.db.import_consolemods_html(Path(path))
            self._refresh_db_info()
            self._apply_filter()
            if self.on_db_updated is not None:
                self.on_db_updated()
            messagebox.showinfo(self._tr("dlg_browser_title"), self._tr("browser_import_ok", count=count), parent=self)
        except Exception as exc:
            messagebox.showerror(self._tr("dlg_browser_title"), self._tr("browser_import_err", err=exc), parent=self)
