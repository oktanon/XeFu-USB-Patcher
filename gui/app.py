#!/usr/bin/env python3
"""Bilingual (EN/ES) CustomTkinter GUI for XeFu-USB-Patcher."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Dict, List, Optional, Tuple

import customtkinter as ctk

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT_DIR / "tools"
GUI_DIR = ROOT_DIR / "gui"
for _p in (TOOLS_DIR, GUI_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import build_usb_package  # noqa: E402
import compat_db  # noqa: E402
import compat_dialogs  # noqa: E402
import game_loader  # noqa: E402
import i18n  # noqa: E402
import patch_xefu  # noqa: E402

SETTINGS_PATH = ROOT_DIR / "settings.json"
DEFAULT_LAUNCHER = ROOT_DIR / "build" / "launcher" / "default.xex"
FALLBACK_LAUNCHER = ROOT_DIR / "assets" / "default.xex"


def resolve_default_launcher() -> Path:
    if DEFAULT_LAUNCHER.is_file():
        return DEFAULT_LAUNCHER
    if FALLBACK_LAUNCHER.is_file():
        return FALLBACK_LAUNCHER
    return DEFAULT_LAUNCHER


def detect_default_xefu_pack() -> str:
    for c in (ROOT_DIR / "Hacked_Xefu_Pack" / "Compatibility", ROOT_DIR / "Compatibility"):
        if c.is_dir():
            return str(c)
    return ""


class XefuUsbApp(ctk.CTk):
    def __init__(
        self,
        compat_data_dir: Optional[Path] = None,
        auto_sync_db: bool = True,
    ) -> None:
        super().__init__()

        self.settings = self._load_settings()
        self.lang = str(self.settings.get("language", i18n.detect_default_language()))
        if self.lang not in i18n.TRANSLATIONS:
            self.lang = "en"

        ctk.set_appearance_mode(str(self.settings.get("appearance_mode", "dark")))
        ctk.set_default_color_theme("blue")

        self.geometry("900x820")
        self.minsize(800, 700)

        self.cancel_event = threading.Event()
        self.worker_thread: Optional[threading.Thread] = None
        self.current_game_info: Optional[game_loader.GameSourceInfo] = None
        self.current_game_error: Optional[str] = None
        self.game_inspecting = False
        self._inspect_token = 0
        self._auto_title = ""
        self.usb_drives: List[Dict[str, object]] = []
        self.advanced_visible = False
        self.log_visible = False
        self.last_output_path: Optional[Path] = None
        self.selected_xefu_filename = str(self.settings.get("xefu_name", "config_loader_xefu7.xex"))
        if self.selected_xefu_filename not in patch_xefu.PROFILE_BY_NAME:
            self.selected_xefu_filename = "config_loader_xefu7.xex"

        self.compat_db = compat_db.CompatDatabase(compat_data_dir)
        self.compat_db_syncing = False
        self.compat_db_sync_failed = False
        self.current_compat_match: Optional[compat_db.CompatMatch] = None
        self.current_compat_rec: Optional[compat_db.XefuRecommendation] = None
        self.manual_compat_override = False
        self.current_matching_configs: List[str] = []
        self._available_xefu_cache: Dict[str, bool] = {}
        self._xefu_display_to_filename: Dict[str, str] = {}
        self._details_win: Optional[compat_dialogs.CompatDetailsDialog] = None
        self._browser_win: Optional[compat_dialogs.CompatBrowserDialog] = None

        db_loaded = self.compat_db.load_from_cache()

        self._build_ui()
        self._apply_language()
        self._refresh_usb_drives()
        self._update_xefu_availability()
        self._render_compat_banner()
        self._update_preview_path()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if not db_loaded and auto_sync_db:
            self._sync_compat_db_async()

    def _tr(self, key: str, **kwargs: object) -> str:
        text = i18n.TRANSLATIONS[self.lang].get(key, key)
        return text.format(**kwargs) if kwargs else text

    def _load_settings(self) -> Dict[str, object]:
        defaults: Dict[str, object] = {
            "language": i18n.detect_default_language(),
            "appearance_mode": "dark",
            "xefu_pack": detect_default_xefu_pack(),
            "xefu_name": "config_loader_xefu7.xex",
            "output_dir": str(ROOT_DIR / "build" / "usb_out"),
            "create_subfolder": True,
            "aurora_customize": True,
            "show_logo": True,
            "hide_signout": True,
            "force_mount_d": False,
            "net_log": "",
        }
        if SETTINGS_PATH.is_file():
            try:
                loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    defaults.update(loaded)
            except Exception:
                pass
        if not defaults.get("xefu_pack"):
            defaults["xefu_pack"] = detect_default_xefu_pack()
        return defaults

    def _save_settings(self) -> None:
        data = {
            "language": self.lang,
            "appearance_mode": ctk.get_appearance_mode().lower(),
            "xefu_pack": self.xefu_pack_var.get().strip(),
            "xefu_name": self.selected_xefu_filename,
            "output_dir": self.output_dir_var.get().strip(),
            "create_subfolder": bool(self.subfolder_var.get()),
            "aurora_customize": bool(self.aurora_meta_var.get()),
            "show_logo": bool(self.show_logo_var.get()),
            "hide_signout": bool(self.hide_signout_var.get()),
            "force_mount_d": bool(self.force_d_var.get()),
            "net_log": self.net_log_var.get().strip(),
        }
        try:
            SETTINGS_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Header
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 6))
        header.grid_columnconfigure(0, weight=1)

        self.title_lbl = ctk.CTkLabel(header, text="", font=ctk.CTkFont(size=20, weight="bold"), anchor="w")
        self.title_lbl.grid(row=0, column=0, sticky="w")

        self.sub_lbl = ctk.CTkLabel(
            header, text="", font=ctk.CTkFont(size=12), text_color=("gray35", "gray70"), anchor="w"
        )
        self.sub_lbl.grid(row=1, column=0, sticky="w")

        controls = ctk.CTkFrame(header, fg_color="transparent")
        controls.grid(row=0, column=1, rowspan=2, sticky="e", padx=(10, 0))

        self.compat_list_btn = ctk.CTkButton(
            controls,
            text="",
            width=155,
            height=28,
            command=lambda: self._open_compat_browser(),
        )
        self.compat_list_btn.pack(side="left", padx=(0, 12))

        self.lang_seg = ctk.CTkSegmentedButton(
            controls,
            values=["EN", "ES"],
            width=84,
            command=self._on_lang_segment,
        )
        self.lang_seg.set(self.lang.upper())
        self.lang_seg.pack(side="left", padx=(0, 12))

        self.theme_switch = ctk.CTkSwitch(controls, text="", command=self._toggle_theme)
        if str(self.settings.get("appearance_mode", "dark")).lower() == "dark":
            self.theme_switch.select()
        self.theme_switch.pack(side="left")

        # Scrollable main body
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.grid(row=1, column=0, sticky="nsew", padx=12, pady=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        # === CARD 1: GAME ===
        c1 = ctk.CTkFrame(self.scroll)
        c1.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        c1.grid_columnconfigure(0, weight=1)

        self.c1_title_lbl = ctk.CTkLabel(c1, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.c1_title_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 2))

        self.c1_formats_lbl = ctk.CTkLabel(
            c1,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray35", "gray72"),
            wraplength=780,
            justify="left",
        )
        self.c1_formats_lbl.grid(row=1, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 8))

        self.game_path_var = ctk.StringVar(value="")
        self.game_entry = ctk.CTkEntry(c1, textvariable=self.game_path_var)
        self.game_entry.grid(row=2, column=0, sticky="ew", padx=(14, 6), pady=4)
        self.game_path_var.trace_add("write", lambda *_: self._update_preview_path())

        self.pick_game_file_btn = ctk.CTkButton(c1, text="", width=190, command=self._pick_game_file)
        self.pick_game_file_btn.grid(row=2, column=1, padx=4, pady=4)
        self.pick_game_folder_btn = ctk.CTkButton(c1, text="", width=125, command=self._pick_game_folder)
        self.pick_game_folder_btn.grid(row=2, column=2, padx=(4, 14), pady=4)

        self.game_meta_lbl = ctk.CTkLabel(
            c1, text="", font=ctk.CTkFont(size=12), text_color=("gray35", "gray70"), justify="left", wraplength=780
        )
        self.game_meta_lbl.grid(row=3, column=0, columnspan=3, sticky="w", padx=14, pady=(4, 4))

        self.config_badge_lbl = ctk.CTkLabel(c1, text="", font=ctk.CTkFont(size=12, weight="bold"), anchor="w")
        self.config_badge_lbl.grid(row=4, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 4))

        # Compatibility status & recommended XeFu panel
        self.compat_frame = ctk.CTkFrame(c1, border_width=1, corner_radius=8)
        self.compat_frame.grid(row=5, column=0, columnspan=3, sticky="ew", padx=14, pady=(4, 6))
        self.compat_frame.grid_columnconfigure(1, weight=1)

        self.compat_pill = ctk.CTkLabel(
            self.compat_frame,
            text=" -- ",
            fg_color=("#6b7280", "#374151"),
            text_color="#ffffff",
            corner_radius=6,
            font=ctk.CTkFont(size=11, weight="bold"),
            padx=8,
            pady=2,
        )
        self.compat_pill.grid(row=0, column=0, padx=(10, 8), pady=(8, 2), sticky="w")

        self.compat_rec_lbl = ctk.CTkLabel(
            self.compat_frame,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
            wraplength=470,
            justify="left",
        )
        self.compat_rec_lbl.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=(8, 2))

        self.compat_action_btn = ctk.CTkButton(
            self.compat_frame,
            text="",
            width=140,
            height=26,
            command=self._on_compat_action,
        )
        self.compat_action_btn.grid(row=0, column=2, padx=(4, 10), pady=(8, 2), sticky="e")

        self.compat_alts_lbl = ctk.CTkLabel(
            self.compat_frame,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("gray35", "gray72"),
            anchor="w",
            wraplength=760,
            justify="left",
        )
        self.compat_alts_lbl.grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 8))

        name_row = ctk.CTkFrame(c1, fg_color="transparent")
        name_row.grid(row=6, column=0, columnspan=3, sticky="ew", padx=14, pady=(2, 12))
        name_row.grid_columnconfigure(1, weight=1)
        self.aurora_name_lbl = ctk.CTkLabel(name_row, text="")
        self.aurora_name_lbl.grid(row=0, column=0, padx=(0, 8))
        self.aurora_title_var = ctk.StringVar(value="")
        self.aurora_title_var.trace_add("write", lambda *_: self._update_preview_path())
        self.aurora_name_entry = ctk.CTkEntry(name_row, textvariable=self.aurora_title_var)
        self.aurora_name_entry.grid(row=0, column=1, sticky="ew")

        # === CARD 2: XEFU ===
        c2 = ctk.CTkFrame(self.scroll)
        c2.grid(row=1, column=0, sticky="ew", padx=6, pady=6)
        c2.grid_columnconfigure(0, weight=1)

        self.c2_title_lbl = ctk.CTkLabel(c2, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.c2_title_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 4))

        self.xefu_pack_var = ctk.StringVar(value=str(self.settings.get("xefu_pack", "")))
        self.xefu_pack_entry = ctk.CTkEntry(c2, textvariable=self.xefu_pack_var)
        self.xefu_pack_entry.grid(row=1, column=0, sticky="ew", padx=(14, 6), pady=4)
        self.pick_xefu_folder_btn = ctk.CTkButton(c2, text="", width=150, command=self._pick_xefu_folder)
        self.pick_xefu_folder_btn.grid(row=1, column=1, padx=4, pady=4)
        self.pick_xefu_zip_btn = ctk.CTkButton(c2, text="", width=130, command=self._pick_xefu_zip)
        self.pick_xefu_zip_btn.grid(row=1, column=2, padx=(4, 14), pady=4)

        xefu_row = ctk.CTkFrame(c2, fg_color="transparent")
        xefu_row.grid(row=2, column=0, columnspan=3, sticky="ew", padx=14, pady=(6, 4))
        xefu_row.grid_columnconfigure(1, weight=1)
        self.xefu_ver_lbl = ctk.CTkLabel(xefu_row, text="")
        self.xefu_ver_lbl.grid(row=0, column=0, padx=(0, 8))

        self.xefu_choice_var = ctk.StringVar(value="")
        self.xefu_menu = ctk.CTkOptionMenu(
            xefu_row,
            values=[p.get_label(self.lang) for p in patch_xefu.XEFU_PROFILES],
            variable=self.xefu_choice_var,
            command=lambda _: self._on_xefu_changed(),
        )
        self.xefu_menu.grid(row=0, column=1, sticky="ew")

        self.xefu_desc_lbl = ctk.CTkLabel(
            c2, text="", font=ctk.CTkFont(size=12), text_color=("gray35", "gray70"), anchor="w", wraplength=780
        )
        self.xefu_desc_lbl.grid(row=3, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 2))

        self.xefu_sel_compat_lbl = ctk.CTkLabel(
            c2, text="", font=ctk.CTkFont(size=12, weight="bold"), anchor="w", wraplength=780
        )
        self.xefu_sel_compat_lbl.grid(row=4, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 6))

        cfg_row = ctk.CTkFrame(c2, fg_color="transparent")
        cfg_row.grid(row=5, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 12))
        cfg_row.grid_columnconfigure(1, weight=1)
        self.custom_cfg_lbl = ctk.CTkLabel(cfg_row, text="")
        self.custom_cfg_lbl.grid(row=0, column=0, padx=(0, 8))
        self.custom_cfg_var = ctk.StringVar(value="")
        self.custom_cfg_entry = ctk.CTkEntry(cfg_row, textvariable=self.custom_cfg_var)
        self.custom_cfg_entry.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.pick_cfg_btn = ctk.CTkButton(cfg_row, text="", width=105, command=self._pick_custom_cfg)
        self.pick_cfg_btn.grid(row=0, column=2)

        # === CARD 3: OUTPUT / USB ===
        c3 = ctk.CTkFrame(self.scroll)
        c3.grid(row=2, column=0, sticky="ew", padx=6, pady=6)
        c3.grid_columnconfigure(0, weight=1)

        self.c3_title_lbl = ctk.CTkLabel(c3, text="", font=ctk.CTkFont(size=15, weight="bold"))
        self.c3_title_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 4))

        usb_row = ctk.CTkFrame(c3, fg_color="transparent")
        usb_row.grid(row=1, column=0, columnspan=3, sticky="ew", padx=14, pady=4)
        usb_row.grid_columnconfigure(1, weight=1)
        self.usb_lbl = ctk.CTkLabel(usb_row, text="")
        self.usb_lbl.grid(row=0, column=0, padx=(0, 8))
        self.usb_var = ctk.StringVar(value="")
        self.usb_menu = ctk.CTkOptionMenu(usb_row, values=[""], variable=self.usb_var)
        self.usb_menu.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.use_usb_btn = ctk.CTkButton(usb_row, text="", width=120, command=self._apply_usb_drive)
        self.use_usb_btn.grid(row=0, column=2, padx=4)
        self.refresh_usb_btn = ctk.CTkButton(usb_row, text="", width=90, command=self._refresh_usb_drives)
        self.refresh_usb_btn.grid(row=0, column=3, padx=(4, 0))

        self.output_dir_var = ctk.StringVar(value=str(self.settings.get("output_dir", "")))
        self.output_dir_var.trace_add("write", lambda *_: self._update_preview_path())
        self.out_entry = ctk.CTkEntry(c3, textvariable=self.output_dir_var)
        self.out_entry.grid(row=2, column=0, columnspan=2, sticky="ew", padx=(14, 6), pady=4)
        self.pick_out_btn = ctk.CTkButton(c3, text="", width=140, command=self._pick_output_dir)
        self.pick_out_btn.grid(row=2, column=2, padx=(4, 14), pady=4)

        self.subfolder_var = ctk.BooleanVar(value=bool(self.settings.get("create_subfolder", True)))
        self.subfolder_chk = ctk.CTkCheckBox(
            c3, text="", variable=self.subfolder_var, command=self._update_preview_path
        )
        self.subfolder_chk.grid(row=3, column=0, columnspan=3, sticky="w", padx=14, pady=(4, 2))

        self.preview_out_lbl = ctk.CTkLabel(
            c3, text="", font=ctk.CTkFont(size=12), text_color=("gray35", "gray70"), anchor="w", wraplength=780
        )
        self.preview_out_lbl.grid(row=4, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 12))

        # === ADVANCED SECTION ===
        adv_hdr = ctk.CTkFrame(self.scroll, fg_color="transparent")
        adv_hdr.grid(row=3, column=0, sticky="ew", padx=6, pady=(4, 0))
        self.adv_toggle_btn = ctk.CTkButton(
            adv_hdr,
            text="",
            fg_color="transparent",
            text_color=("gray20", "gray85"),
            hover_color=("gray85", "gray25"),
            anchor="w",
            command=self._toggle_advanced,
        )
        self.adv_toggle_btn.pack(side="left")

        self.adv_frame = ctk.CTkFrame(self.scroll)
        self.adv_frame.grid_columnconfigure(1, weight=1)

        self.aurora_meta_var = ctk.BooleanVar(value=bool(self.settings.get("aurora_customize", True)))
        self.aurora_meta_chk = ctk.CTkCheckBox(self.adv_frame, text="", variable=self.aurora_meta_var)
        self.aurora_meta_chk.grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))

        self.show_logo_var = ctk.BooleanVar(value=bool(self.settings.get("show_logo", True)))
        self.show_logo_chk = ctk.CTkCheckBox(self.adv_frame, text="", variable=self.show_logo_var)
        self.show_logo_chk.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=4)

        self.hide_signout_var = ctk.BooleanVar(value=bool(self.settings.get("hide_signout", True)))
        self.hide_signout_chk = ctk.CTkCheckBox(self.adv_frame, text="", variable=self.hide_signout_var)
        self.hide_signout_chk.grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=4)

        self.force_d_var = ctk.BooleanVar(value=bool(self.settings.get("force_mount_d", False)))
        self.force_d_chk = ctk.CTkCheckBox(self.adv_frame, text="", variable=self.force_d_var)
        self.force_d_chk.grid(row=3, column=0, columnspan=2, sticky="w", padx=14, pady=4)

        self.net_log_lbl = ctk.CTkLabel(self.adv_frame, text="")
        self.net_log_lbl.grid(row=4, column=0, sticky="w", padx=14, pady=4)
        self.net_log_var = ctk.StringVar(value=str(self.settings.get("net_log", "")))
        self.net_log_entry = ctk.CTkEntry(self.adv_frame, textvariable=self.net_log_var)
        self.net_log_entry.grid(row=4, column=1, sticky="ew", padx=(4, 14), pady=4)

        self.xbe_lbl = ctk.CTkLabel(self.adv_frame, text="")
        self.xbe_lbl.grid(row=5, column=0, sticky="w", padx=14, pady=(4, 10))
        self.xbe_override_var = ctk.StringVar(value="")
        ctk.CTkEntry(self.adv_frame, textvariable=self.xbe_override_var, placeholder_text="default.xbe").grid(
            row=5, column=1, sticky="ew", padx=(4, 14), pady=(4, 10)
        )

        # === LOG SECTION ===
        log_hdr = ctk.CTkFrame(self.scroll, fg_color="transparent")
        log_hdr.grid(row=5, column=0, sticky="ew", padx=6, pady=(4, 0))
        self.log_toggle_btn = ctk.CTkButton(
            log_hdr,
            text="",
            fg_color="transparent",
            text_color=("gray20", "gray85"),
            hover_color=("gray85", "gray25"),
            anchor="w",
            command=self._toggle_log,
        )
        self.log_toggle_btn.pack(side="left")

        self.log_box = ctk.CTkTextbox(self.scroll, height=140, font=ctk.CTkFont(family="Consolas", size=11))
        self.log_box.configure(state="disabled")

        # === FOOTER ===
        footer = ctk.CTkFrame(self)
        footer.grid(row=2, column=0, sticky="ew", padx=18, pady=(6, 14))
        footer.grid_columnconfigure(0, weight=1)

        self.status_var = ctk.StringVar(value="")
        ctk.CTkLabel(footer, textvariable=self.status_var, anchor="w").grid(
            row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(8, 2)
        )

        self.progress = ctk.CTkProgressBar(footer)
        self.progress.set(0)
        self.progress.grid(row=1, column=0, columnspan=3, sticky="ew", padx=12, pady=(0, 10))

        self.open_out_btn = ctk.CTkButton(footer, text="", state="disabled", command=self._open_last_output)
        self.open_out_btn.grid(row=2, column=0, sticky="w", padx=12, pady=(0, 10))

        self.cancel_btn = ctk.CTkButton(
            footer, text="", fg_color="gray45", hover_color="gray35", state="disabled", command=self._cancel_run
        )
        self.cancel_btn.grid(row=2, column=1, padx=6, pady=(0, 10))

        self.build_btn = ctk.CTkButton(
            footer, text="", font=ctk.CTkFont(size=14, weight="bold"), height=38, width=240, command=self._start_build
        )
        self.build_btn.grid(row=2, column=2, padx=(6, 12), pady=(0, 10))

    # --- i18n & UI Refresh ---

    def _on_lang_segment(self, value: str) -> None:
        self._set_language(value.lower())

    def _set_language(self, lang: str) -> None:
        if lang not in i18n.TRANSLATIONS:
            return
        self.lang = lang
        self.lang_seg.set(lang.upper())
        self._apply_language()
        self._save_settings()

    def _apply_language(self) -> None:
        self.title(self._tr("window_title"))
        self.title_lbl.configure(text=self._tr("header_title"))
        self.sub_lbl.configure(text=self._tr("header_subtitle"))
        self.compat_list_btn.configure(text=self._tr("btn_compat_list"))
        self.theme_switch.configure(text=self._tr("dark_mode"))

        self.c1_title_lbl.configure(text=self._tr("c1_title"))
        self.c1_formats_lbl.configure(text=self._tr("c1_formats"))
        self.game_entry.configure(placeholder_text=self._tr("c1_placeholder"))
        self.pick_game_file_btn.configure(text=self._tr("btn_pick_game_file"))
        self.pick_game_folder_btn.configure(text=self._tr("btn_pick_game_folder"))
        self.aurora_name_lbl.configure(text=self._tr("aurora_name_lbl"))
        self.aurora_name_entry.configure(placeholder_text=self._tr("aurora_name_ph"))

        self.c2_title_lbl.configure(text=self._tr("c2_title"))
        self.xefu_pack_entry.configure(placeholder_text=self._tr("c2_placeholder"))
        self.pick_xefu_folder_btn.configure(text=self._tr("btn_pick_xefu_folder"))
        self.pick_xefu_zip_btn.configure(text=self._tr("btn_pick_xefu_zip"))
        self.xefu_ver_lbl.configure(text=self._tr("xefu_ver_lbl"))
        self.custom_cfg_lbl.configure(text=self._tr("custom_cfg_lbl"))
        self.custom_cfg_entry.configure(placeholder_text=self._tr("custom_cfg_ph"))
        self.pick_cfg_btn.configure(text=self._tr("btn_pick_cfg"))

        self._refresh_xefu_dropdown_options()

        self.c3_title_lbl.configure(text=self._tr("c3_title"))
        self.usb_lbl.configure(text=self._tr("usb_lbl"))
        self.use_usb_btn.configure(text=self._tr("btn_use_usb"))
        self.refresh_usb_btn.configure(text=self._tr("btn_refresh"))
        self.out_entry.configure(placeholder_text=self._tr("out_ph"))
        self.pick_out_btn.configure(text=self._tr("btn_pick_out"))
        self.subfolder_chk.configure(text=self._tr("chk_subfolder"))

        self.adv_toggle_btn.configure(text=self._tr("adv_hide" if self.advanced_visible else "adv_show"))
        self.aurora_meta_chk.configure(text=self._tr("chk_aurora_meta"))
        self.show_logo_chk.configure(text=self._tr("chk_show_logo"))
        self.hide_signout_chk.configure(text=self._tr("chk_hide_signout"))
        self.force_d_chk.configure(text=self._tr("chk_force_d"))
        self.net_log_lbl.configure(text=self._tr("net_log_lbl"))
        self.net_log_entry.configure(placeholder_text=self._tr("net_log_ph"))
        self.xbe_lbl.configure(text=self._tr("xbe_lbl"))

        self.log_toggle_btn.configure(text=self._tr("log_hide" if self.log_visible else "log_show"))
        self.open_out_btn.configure(text=self._tr("btn_open_out"))
        self.cancel_btn.configure(text=self._tr("btn_cancel"))
        self.build_btn.configure(text=self._tr("btn_build"))

        if not self.usb_drives:
            self.usb_menu.configure(values=[self._tr("usb_none")])
            self.usb_var.set(self._tr("usb_none"))

        if self.worker_thread is None or not self.worker_thread.is_alive():
            if self.last_output_path is not None:
                self.status_var.set(self._tr("status_done", path=self.last_output_path))
            else:
                self.status_var.set(self._tr("status_ready"))

        self._render_game_metadata()
        self._update_xefu_availability()
        self._render_compat_banner()
        self._update_preview_path()

    def _toggle_theme(self) -> None:
        ctk.set_appearance_mode("dark" if self.theme_switch.get() else "light")
        self._save_settings()

    def _toggle_advanced(self) -> None:
        self.advanced_visible = not self.advanced_visible
        if self.advanced_visible:
            self.adv_frame.grid(row=4, column=0, sticky="ew", padx=6, pady=(4, 6))
        else:
            self.adv_frame.grid_forget()
        self.adv_toggle_btn.configure(text=self._tr("adv_hide" if self.advanced_visible else "adv_show"))

    def _toggle_log(self) -> None:
        self.log_visible = not self.log_visible
        if self.log_visible:
            self.log_box.grid(row=6, column=0, sticky="ew", padx=6, pady=(4, 8))
        else:
            self.log_box.grid_forget()
        self.log_toggle_btn.configure(text=self._tr("log_hide" if self.log_visible else "log_show"))

    def _append_log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _on_xefu_changed(self) -> None:
        lbl = self.xefu_choice_var.get()
        if lbl in self._xefu_display_to_filename:
            self.selected_xefu_filename = self._xefu_display_to_filename[lbl]
        else:
            for p in patch_xefu.XEFU_PROFILES:
                if lbl in (p.label, p.label_en, p.filename):
                    self.selected_xefu_filename = p.filename
                    break
        self._update_xefu_availability()
        self._render_compat_banner()
        self._save_settings()

    def _refresh_xefu_dropdown_options(self) -> None:
        entry = self.current_compat_match.entry if self.current_compat_match else None
        rec = self.current_compat_rec
        rec_fn = rec.recommended_filename if rec else ""
        has_pack_info = bool(self._available_xefu_cache and any(self._available_xefu_cache.values()))

        labels: List[str] = []
        self._xefu_display_to_filename = {}
        selected_label = ""

        for p in patch_xefu.XEFU_PROFILES:
            if entry is not None:
                st = entry.status_for_profile(p.filename)
                st_short = compat_db.get_status_meta(st).get_short(self.lang)
                star = "★ " if p.filename == rec_fn else ""
                miss = ""
                if has_pack_info and not self._available_xefu_cache.get(p.filename, False):
                    miss = f" ({self._tr('details_missing_pack')})"
                lbl = f"{star}{p.filename} — [{st_short}]{miss}"
            else:
                lbl = p.get_label(self.lang)
            labels.append(lbl)
            self._xefu_display_to_filename[lbl] = p.filename
            if p.filename == self.selected_xefu_filename:
                selected_label = lbl

        self.xefu_menu.configure(values=labels)
        if selected_label:
            self.xefu_choice_var.set(selected_label)

    def _update_xefu_availability(self) -> None:
        prof = patch_xefu.PROFILE_BY_NAME[self.selected_xefu_filename]
        pack_str = self.xefu_pack_var.get().strip()
        avail_txt = ""
        if pack_str and Path(pack_str).exists():
            self._available_xefu_cache = build_usb_package.list_available_xefu(Path(pack_str))
            if self._available_xefu_cache.get(prof.filename, False):
                avail_txt = self._tr("xefu_avail_ok")
            else:
                avail_txt = self._tr(
                    "xefu_avail_missing",
                    fn=prof.filename,
                    title=prof.source_xefutitle or prof.filename,
                )
        else:
            self._available_xefu_cache = {}

        if prof.source_xefutitle:
            desc_text = self._tr(
                "xefu_desc_fmt",
                desc=prof.get_description(self.lang),
                src=prof.source_xefutitle,
                dst=prof.dest_xefutitle,
                avail=avail_txt,
            )
        else:
            desc_text = self._tr(
                "xefu_self_contained",
                desc=prof.get_description(self.lang),
                avail=avail_txt,
            )
        self.xefu_desc_lbl.configure(text=desc_text)

        entry = self.current_compat_match.entry if self.current_compat_match else None
        if entry is not None:
            st = entry.status_for_profile(prof.filename)
            meta = compat_db.get_status_meta(st)
            st_lbl = meta.get_label(self.lang)
            rec = self.current_compat_rec
            if (
                st in ("unplayable", "menus")
                and rec is not None
                and rec.recommended_filename != prof.filename
                and compat_db.get_status_meta(rec.recommended_status).rank > meta.rank
            ):
                self.xefu_sel_compat_lbl.configure(
                    text=self._tr("xefu_sel_warn", xefu=prof.filename, status=st_lbl, rec=rec.recommended_filename),
                    text_color=("#b91c1c", "#f87171"),
                )
            else:
                color_map = {
                    "official": ("#1d4ed8", "#60a5fa"),
                    "playable": ("#15803d", "#4ade80"),
                    "ingame": ("#b45309", "#fbbf24"),
                    "menus": ("#c2410c", "#fb923c"),
                    "unplayable": ("#b91c1c", "#f87171"),
                    "untested": ("gray35", "gray70"),
                }
                self.xefu_sel_compat_lbl.configure(
                    text=self._tr("xefu_sel_status", xefu=prof.filename, status=st_lbl),
                    text_color=color_map.get(st, ("gray35", "gray70")),
                )
        else:
            self.xefu_sel_compat_lbl.configure(text="")

        self._refresh_config_badge()

    def _refresh_config_badge(self) -> None:
        info = self.current_game_info
        pack_str = self.xefu_pack_var.get().strip()
        if not info or not info.xbe_info or not pack_str or not Path(pack_str).exists():
            self.current_matching_configs = []
            self.config_badge_lbl.configure(text="")
            return
        matches = game_loader.find_matching_configs(Path(pack_str), info.xbe_info.title_id_hex)
        self.current_matching_configs = matches
        if matches:
            self.config_badge_lbl.configure(
                text=self._tr("cfg_found", names=", ".join(matches[:3])),
                text_color=("#1a7f37", "#4ade80"),
            )
        else:
            self.config_badge_lbl.configure(
                text=self._tr("cfg_none", tid=info.xbe_info.title_id_hex),
                text_color=("gray35", "gray70"),
            )

    # --- Compatibility Matching, Sync, & Dialogs ---

    def _default_search_query(self) -> str:
        info = self.current_game_info
        if not info:
            return ""
        if info.xbe_info and info.xbe_info.title_name:
            return info.xbe_info.title_name
        return info.source_path.stem

    def _sync_compat_db_async(self, silent: bool = True) -> None:
        if self.compat_db_syncing:
            return
        self.compat_db_syncing = True
        self.compat_db_sync_failed = False
        self._render_compat_banner()

        def worker() -> None:
            try:
                self.compat_db.download_from_mirror()
                err = None
            except Exception as exc:
                err = str(exc)
            try:
                if self.winfo_exists():
                    self.after(0, lambda e=err: self._on_compat_db_synced(e, silent))
            except Exception:
                pass

        threading.Thread(target=worker, daemon=True).start()

    def _on_compat_db_synced(self, err: Optional[str], silent: bool) -> None:
        self.compat_db_syncing = False
        self.compat_db_sync_failed = err is not None and not self.compat_db.is_loaded
        if err and not silent:
            messagebox.showerror(self._tr("dlg_browser_title"), self._tr("browser_update_err", err=err))
        self._refresh_compatibility(auto_select=True)

    def _refresh_compatibility(self, auto_select: bool = False) -> None:
        pack_str = self.xefu_pack_var.get().strip()
        if pack_str and Path(pack_str).exists():
            self._available_xefu_cache = build_usb_package.list_available_xefu(Path(pack_str))
        else:
            self._available_xefu_cache = {}
        self._refresh_config_badge()

        info = self.current_game_info
        if info is None:
            self.current_compat_match = None
            self.current_compat_rec = None
        else:
            if not self.manual_compat_override:
                tid_hex = info.xbe_info.title_id_hex if info.xbe_info else None
                xbe_title = info.xbe_info.title_name if info.xbe_info else None
                self.current_compat_match = self.compat_db.match_game(
                    title_id_hex=tid_hex,
                    xbe_title=xbe_title,
                    source_name=info.source_path.stem,
                )
            entry = self.current_compat_match.entry if self.current_compat_match else None
            if entry is not None:
                rec = self.compat_db.recommend_xefu(
                    entry,
                    available_xefu=self._available_xefu_cache,
                    has_community_config=bool(self.current_matching_configs),
                )
                self.current_compat_rec = rec
                if auto_select and rec.is_available_in_pack:
                    self.selected_xefu_filename = rec.recommended_filename
                    self._save_settings()
            else:
                self.current_compat_rec = None

        self._refresh_xefu_dropdown_options()
        self._update_xefu_availability()
        self._render_compat_banner()

    def _render_compat_banner(self) -> None:
        if self.compat_db_syncing and not self.compat_db.is_loaded:
            meta = compat_db.get_status_meta("untested")
            self.compat_frame.configure(border_color=("gray65", "gray35"))
            self.compat_pill.configure(text=" SYNC ", fg_color=meta.bg, text_color=meta.fg)
            self.compat_rec_lbl.configure(text=self._tr("compat_syncing"))
            self.compat_alts_lbl.configure(text="")
            self.compat_action_btn.configure(text=self._tr("btn_compat_list"), state="normal")
            return

        if not self.compat_db.is_loaded:
            meta = compat_db.get_status_meta("unknown")
            self.compat_frame.configure(border_color=("gray65", "gray35"))
            self.compat_pill.configure(text=" DB ", fg_color=meta.bg, text_color=meta.fg)
            self.compat_rec_lbl.configure(text=self._tr("compat_db_missing"))
            self.compat_alts_lbl.configure(text="")
            self.compat_action_btn.configure(text=self._tr("btn_sync_now"), state="normal")
            return

        info = self.current_game_info
        if info is None:
            meta = compat_db.get_status_meta("unknown")
            self.compat_frame.configure(border_color=("gray65", "gray35"))
            self.compat_pill.configure(text=f" {len(self.compat_db.entries)} ", fg_color=meta.bg, text_color=meta.fg)
            self.compat_rec_lbl.configure(text=self._tr("compat_no_game"))
            self.compat_alts_lbl.configure(text="")
            self.compat_action_btn.configure(text=self._tr("btn_compat_list"), state="normal")
            return

        match = self.current_compat_match
        rec = self.current_compat_rec
        if not match or match.entry is None or rec is None:
            meta = compat_db.get_status_meta("unknown")
            self.compat_frame.configure(border_color=("gray60", "gray40"))
            self.compat_pill.configure(text=f" {meta.get_label(self.lang)} ", fg_color=meta.bg, text_color=meta.fg)
            if info.format_kind in ("zip_iso", "7z_iso"):
                msg = self._tr("compat_zip_iso_hint", name=info.source_path.stem)
            else:
                msg = self._tr("compat_not_found")
            self.compat_rec_lbl.configure(text=msg)
            self.compat_alts_lbl.configure(text="")
            self.compat_action_btn.configure(text=self._tr("btn_search_match"), state="normal")
            return

        entry = match.entry
        meta = compat_db.get_status_meta(rec.overall_status)
        self.compat_frame.configure(border_color=meta.bg)
        self.compat_pill.configure(text=f" {meta.get_label(self.lang)} ", fg_color=meta.bg, text_color=meta.fg)

        if not rec.is_available_in_pack:
            rec_text = self._tr("compat_rec_missing", xefu=rec.recommended_filename)
        elif self.selected_xefu_filename == rec.recommended_filename:
            rec_text = self._tr("compat_rec_auto", xefu=rec.recommended_filename)
        else:
            rec_text = self._tr("compat_rec_manual", xefu=rec.recommended_filename, cur=self.selected_xefu_filename)
        self.compat_rec_lbl.configure(text=f"{entry.name} — {rec_text}")

        parts: List[str] = []
        if rec.alternatives:
            alts_str = ", ".join(
                f"{fn} [{compat_db.get_status_meta(st).get_short(self.lang)}]"
                for fn, st, _ in rec.alternatives[:4]
            )
            parts.append(self._tr("compat_alts", alts=alts_str))
        else:
            parts.append(self._tr("compat_no_alts"))

        if entry.known_issues:
            snippet = entry.known_issues.replace("\n", " ")
            if len(snippet) > 130:
                snippet = snippet[:127] + "..."
            parts.append(self._tr("compat_issues_preview", issues=snippet))
        else:
            parts.append(self._tr("compat_no_issues"))

        self.compat_alts_lbl.configure(text=" | ".join(parts))
        self.compat_action_btn.configure(text=self._tr("btn_more_details"), state="normal")

    def _on_compat_action(self) -> None:
        if not self.compat_db.is_loaded:
            self._sync_compat_db_async(silent=False)
            return
        if self.current_game_info is None or not self.current_compat_match or self.current_compat_match.entry is None:
            self._open_compat_browser(initial_query=self._default_search_query())
            return
        self._open_compat_details()

    def _select_xefu_programmatic(self, filename: str) -> None:
        if filename not in patch_xefu.PROFILE_BY_NAME:
            return
        self.selected_xefu_filename = filename
        self._refresh_xefu_dropdown_options()
        self._update_xefu_availability()
        self._render_compat_banner()
        self._save_settings()

    def _pick_manual_compat_entry(self, entry: compat_db.CompatEntry) -> None:
        self.manual_compat_override = True
        self.current_compat_match = compat_db.CompatMatch(
            entry=entry,
            confidence=1.0,
            method="manual",
            matched_via=entry.name,
            candidates=[],
        )
        self._refresh_compatibility(auto_select=True)

    def _open_compat_details(self, entry_override: Optional[compat_db.CompatEntry] = None) -> compat_dialogs.CompatDetailsDialog:
        if self._details_win is not None and self._details_win.winfo_exists():
            self._details_win.destroy()

        if entry_override is not None:
            entry: Optional[compat_db.CompatEntry] = entry_override
            match: Optional[compat_db.CompatMatch] = compat_db.CompatMatch(
                entry=entry_override,
                confidence=1.0,
                method="manual",
                matched_via=entry_override.name,
                candidates=[],
            )
            rec: Optional[compat_db.XefuRecommendation] = self.compat_db.recommend_xefu(
                entry_override,
                available_xefu=self._available_xefu_cache,
                has_community_config=False,
            )
        else:
            entry = self.current_compat_match.entry if self.current_compat_match else None
            match = self.current_compat_match
            rec = self.current_compat_rec

        tid_hex = (
            self.current_game_info.xbe_info.title_id_hex
            if (self.current_game_info and self.current_game_info.xbe_info and entry_override is None)
            else ""
        )
        cfgs = self.current_matching_configs if entry_override is None else []

        dlg = compat_dialogs.CompatDetailsDialog(
            self,
            entry=entry,
            match=match,
            recommendation=rec,
            available_xefu=self._available_xefu_cache,
            current_xefu=self.selected_xefu_filename,
            matching_configs=cfgs,
            title_id_hex=tid_hex,
            on_select_xefu=self._select_xefu_programmatic,
            on_change_match=lambda: self._open_compat_browser(initial_query=self._default_search_query()),
        )
        self._details_win = dlg
        return dlg

    def _open_compat_browser(self, initial_query: str = "") -> compat_dialogs.CompatBrowserDialog:
        if self._browser_win is not None and self._browser_win.winfo_exists():
            self._browser_win.destroy()

        dlg = compat_dialogs.CompatBrowserDialog(
            self,
            db=self.compat_db,
            has_loaded_game=self.current_game_info is not None,
            initial_query=initial_query,
            on_pick_entry_for_game=self._pick_manual_compat_entry,
            on_open_details=lambda e: self._open_compat_details(entry_override=e),
            on_db_updated=lambda: (
                setattr(self, "manual_compat_override", False),
                self._refresh_compatibility(auto_select=False),
            ),
        )
        self._browser_win = dlg
        return dlg

    def _refresh_usb_drives(self) -> None:
        self.usb_drives = game_loader.list_windows_usb_drives()
        if self.usb_drives:
            vals = [str(d["display"]) for d in self.usb_drives]
            self.usb_menu.configure(values=vals)
            self.usb_var.set(vals[0])
        else:
            none_txt = self._tr("usb_none")
            self.usb_menu.configure(values=[none_txt])
            self.usb_var.set(none_txt)

    def _apply_usb_drive(self) -> None:
        sel = self.usb_var.get()
        for d in self.usb_drives:
            if d["display"] == sel:
                self.output_dir_var.set(str(Path(str(d["root"])) / "BC"))
                self._save_settings()
                return

    def _update_preview_path(self) -> None:
        base = self.output_dir_var.get().strip()
        if not base:
            self.preview_out_lbl.configure(text=self._tr("preview_choose"))
            return
        if self.subfolder_var.get():
            raw_title = self.aurora_title_var.get().strip()
            if not raw_title and self.game_path_var.get().strip():
                raw_title = Path(self.game_path_var.get().strip()).stem
            folder = game_loader.sanitize_folder_name(raw_title or "XboxClassicGame")
            final_p = Path(base) / folder
        else:
            final_p = Path(base)
        self.preview_out_lbl.configure(text=self._tr("preview_final", path=final_p))

    def _render_game_metadata(self) -> None:
        if self.game_inspecting:
            self.game_meta_lbl.configure(text=self._tr("game_reading"), text_color=("gray35", "gray70"))
            self.config_badge_lbl.configure(text="")
            return
        if self.current_game_error is not None:
            self.game_meta_lbl.configure(
                text=self._tr("game_err", err=self.current_game_error),
                text_color=("#b91c1c", "#f87171"),
            )
            self.config_badge_lbl.configure(text="")
            return
        info = self.current_game_info
        if info is None:
            self.game_meta_lbl.configure(text=self._tr("game_none"), text_color=("gray35", "gray70"))
            self.config_badge_lbl.configure(text="")
            return
        size_mb = info.total_bytes / (1024 * 1024)
        if info.xbe_info:
            self.game_meta_lbl.configure(
                text=self._tr(
                    "game_meta_with_xbe",
                    fmt=info.format_label,
                    count=info.file_count,
                    mb=size_mb,
                    title=info.xbe_info.title_name,
                    tid=info.xbe_info.title_id_hex,
                    region=info.xbe_info.region_label,
                    xbe=info.xbe_name,
                ),
                text_color=("gray15", "gray88"),
            )
        else:
            self.game_meta_lbl.configure(
                text=self._tr("game_meta_no_xbe", fmt=info.format_label, mb=size_mb),
                text_color=("gray15", "gray88"),
            )
        self._refresh_config_badge()

    # --- File Pickers ---

    def _pick_game_file(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dlg_pick_game_file"),
            filetypes=[
                (self._tr("ft_games"), "*.iso *.xiso *.zip *.7z"),
                (self._tr("ft_iso"), "*.iso *.xiso"),
                (self._tr("ft_zip"), "*.zip *.7z"),
                (self._tr("ft_all"), "*.*"),
            ],
        )
        if path:
            self._set_and_inspect_game(Path(path))

    def _pick_game_folder(self) -> None:
        path = filedialog.askdirectory(title=self._tr("dlg_pick_game_folder"))
        if path:
            self._set_and_inspect_game(Path(path))

    def _set_and_inspect_game(self, path: Path) -> None:
        self.game_path_var.set(str(path))
        self.manual_compat_override = False
        self._inspect_token += 1
        token = self._inspect_token
        if path.suffix.lower() != ".7z" or path.is_dir():
            self._finish_inspect(path, token, *self._inspect_game(path))
            return

        # Solid .7z archives can take a while to reach default.xbe: read them off the UI thread
        self.game_inspecting = True
        self.current_game_info = None
        self.current_game_error = None
        self.build_btn.configure(state="disabled")
        self._render_game_metadata()

        result: list = []
        threading.Thread(target=lambda: result.append(self._inspect_game(path)), daemon=True).start()

        def poll() -> None:
            if token != self._inspect_token:
                return
            if result:
                self._finish_inspect(path, token, *result[0])
            else:
                self.after(50, poll)

        poll()

    @staticmethod
    def _inspect_game(path: Path) -> Tuple[Optional[game_loader.GameSourceInfo], Optional[str]]:
        try:
            return game_loader.inspect_game_source(path), None
        except Exception as exc:
            return None, str(exc)

    def _finish_inspect(
        self, path: Path, token: int, info: Optional[game_loader.GameSourceInfo], err: Optional[str]
    ) -> None:
        if token != self._inspect_token:
            return  # another game was picked meanwhile
        if self.game_inspecting:
            self.game_inspecting = False
            self.build_btn.configure(state="normal")
        self.current_game_info = info
        self.current_game_error = err
        if info is not None:
            current = self.aurora_title_var.get().strip()
            if info.xbe_info:
                self._auto_title = info.xbe_info.title_name
                self.aurora_title_var.set(self._auto_title)
            elif not current or current == self._auto_title:
                # Don't carry over the previous game's title (it also names the output folder)
                self._auto_title = path.stem
                self.aurora_title_var.set(self._auto_title)
            self.xbe_override_var.set(info.xbe_name)
        self._render_game_metadata()
        self._refresh_compatibility(auto_select=True)
        self._update_preview_path()

    def _pick_xefu_folder(self) -> None:
        path = filedialog.askdirectory(title=self._tr("dlg_pick_xefu_folder"))
        if path:
            self.xefu_pack_var.set(path)
            self._refresh_compatibility(auto_select=False)
            self._save_settings()

    def _pick_xefu_zip(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dlg_pick_xefu_zip"),
            filetypes=[(self._tr("ft_zip"), "*.zip *.7z")],
        )
        if path:
            self.xefu_pack_var.set(path)
            self._refresh_compatibility(auto_select=False)
            self._save_settings()

    def _pick_custom_cfg(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dlg_pick_cfg"),
            filetypes=[("XeFu Config", "*.bin")],
        )
        if path:
            self.custom_cfg_var.set(path)

    def _pick_output_dir(self) -> None:
        path = filedialog.askdirectory(title=self._tr("dlg_pick_out"))
        if path:
            self.output_dir_var.set(path)
            self._save_settings()

    # --- Packaging Execution ---

    def _set_running_state(self, running: bool) -> None:
        self.build_btn.configure(state="disabled" if running else "normal")
        self.cancel_btn.configure(state="normal" if running else "disabled")
        if running:
            self.open_out_btn.configure(state="disabled")

    def _start_build(self) -> None:
        pack_str = self.xefu_pack_var.get().strip()
        out_str = self.output_dir_var.get().strip()
        if not pack_str or not Path(pack_str).exists():
            messagebox.showerror(self._tr("err_missing_pack_title"), self._tr("err_missing_pack_msg"))
            return
        if not out_str:
            messagebox.showerror(self._tr("err_missing_out_title"), self._tr("err_missing_out_msg"))
            return
        launcher = resolve_default_launcher()
        if not launcher.is_file():
            messagebox.showerror(
                self._tr("err_missing_launcher_title"),
                self._tr("err_missing_launcher_msg", path=launcher),
            )
            return

        game_str = self.game_path_var.get().strip()
        game_src = Path(game_str) if game_str else None
        if game_src is not None and not game_src.exists():
            messagebox.showerror(self._tr("err_bad_game_title"), self._tr("err_bad_game_msg", path=game_src))
            return

        cfg_str = self.custom_cfg_var.get().strip()
        custom_cfg = Path(cfg_str) if cfg_str else None

        self._save_settings()
        self.cancel_event.clear()
        self.progress.set(0)
        self.status_var.set(self._tr("status_starting"))
        if not self.log_visible:
            self._toggle_log()
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")
        self._set_running_state(True)

        params = {
            "xefu_source": Path(pack_str),
            "output_dir": Path(out_str),
            "launcher_path": launcher,
            "game_source": game_src,
            "xefu_name": self.selected_xefu_filename,
            "create_subfolder": bool(self.subfolder_var.get()),
            "aurora_title": self.aurora_title_var.get().strip() or None,
            "aurora_customize": bool(self.aurora_meta_var.get()),
            "xbe_override": self.xbe_override_var.get().strip() or None,
            "custom_config_bin": custom_cfg,
            "show_logo": bool(self.show_logo_var.get()),
            "hide_signout": bool(self.hide_signout_var.get()),
            "force_mount_d": bool(self.force_d_var.get()),
            "net_log_target": self.net_log_var.get().strip() or None,
        }

        self.worker_thread = threading.Thread(target=self._run_worker, args=(params,), daemon=True)
        self.worker_thread.start()

    def _run_worker(self, params: Dict[str, object]) -> None:
        def on_log(msg: str) -> None:
            self.after(0, lambda m=msg: (self._append_log(m), self.status_var.set(m)))

        def on_progress(done: int, total: int, label: str) -> None:
            frac = min(1.0, done / total) if total > 0 else 0.0
            pct = int(frac * 100)
            mb_done = done / (1024 * 1024)
            mb_tot = total / (1024 * 1024)
            status = self._tr("status_extracting", pct=pct, done=mb_done, tot=mb_tot, label=label)
            self.after(0, lambda f=frac, s=status: (self.progress.set(f), self.status_var.set(s)))

        try:
            summary = build_usb_package.build_package(
                **params,  # type: ignore[arg-type]
                progress_cb=on_progress,
                log_cb=on_log,
                cancel_event=self.cancel_event,
            )
            self.after(0, lambda s=summary: self._on_build_success(s))
        except game_loader.CancelledError:
            self.after(0, self._on_build_cancelled)
        except Exception as exc:
            self.after(0, lambda e=str(exc): self._on_build_error(e))

    def _on_build_success(self, summary: Dict[str, object]) -> None:
        self.progress.set(1.0)
        self._set_running_state(False)
        out_path = Path(str(summary["output_path"]))
        self.last_output_path = out_path
        self.open_out_btn.configure(state="normal")
        self.status_var.set(self._tr("status_done", path=out_path))
        messagebox.showinfo(
            self._tr("ok_title"),
            self._tr(
                "ok_msg",
                out=out_path,
                title=summary["title_name"],
                tid=summary["title_id_hex"],
                xefu=summary["xefu"],
                xefutitle=summary["xefutitle"],
                xbe=summary["xbe_name"],
            ),
        )

    def _on_build_cancelled(self) -> None:
        self._set_running_state(False)
        self.progress.set(0)
        self.status_var.set(self._tr("status_cancelled"))
        self._append_log(self._tr("log_cancelled"))

    def _on_build_error(self, err: str) -> None:
        self._set_running_state(False)
        self.status_var.set(self._tr("status_error", err=err))
        self._append_log(f"[ERROR] {err}")
        messagebox.showerror(self._tr("err_build_title"), err)

    def _cancel_run(self) -> None:
        self.cancel_event.set()
        self.status_var.set(self._tr("status_cancelling"))
        self.cancel_btn.configure(state="disabled")

    def _open_last_output(self) -> None:
        if self.last_output_path and self.last_output_path.exists():
            if os.name == "nt":
                os.startfile(str(self.last_output_path))
            else:
                subprocess.Popen(["xdg-open", str(self.last_output_path)])

    def _on_close(self) -> None:
        self._save_settings()
        if self.worker_thread and self.worker_thread.is_alive():
            self.cancel_event.set()
        self.destroy()


def main() -> int:
    app = XefuUsbApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
