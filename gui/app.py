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
from typing import Dict, List, Optional

import customtkinter as ctk

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT_DIR / "tools"
GUI_DIR = ROOT_DIR / "gui"
for _p in (TOOLS_DIR, GUI_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import build_usb_package  # noqa: E402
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
    def __init__(self) -> None:
        super().__init__()

        self.settings = self._load_settings()
        self.lang = str(self.settings.get("language", i18n.detect_default_language()))
        if self.lang not in i18n.TRANSLATIONS:
            self.lang = "en"

        ctk.set_appearance_mode(str(self.settings.get("appearance_mode", "dark")))
        ctk.set_default_color_theme("blue")

        self.geometry("880x780")
        self.minsize(780, 680)

        self.cancel_event = threading.Event()
        self.worker_thread: Optional[threading.Thread] = None
        self.current_game_info: Optional[game_loader.GameSourceInfo] = None
        self.current_game_error: Optional[str] = None
        self.usb_drives: List[Dict[str, object]] = []
        self.advanced_visible = False
        self.log_visible = False
        self.last_output_path: Optional[Path] = None
        self.selected_xefu_filename = str(self.settings.get("xefu_name", "config_loader_xefu7.xex"))
        if self.selected_xefu_filename not in patch_xefu.PROFILE_BY_NAME:
            self.selected_xefu_filename = "config_loader_xefu7.xex"

        self._build_ui()
        self._apply_language()
        self._refresh_usb_drives()
        self._update_xefu_availability()
        self._update_preview_path()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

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
            "skip_logo": False,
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
            "skip_logo": bool(self.skip_logo_var.get()),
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

        name_row = ctk.CTkFrame(c1, fg_color="transparent")
        name_row.grid(row=5, column=0, columnspan=3, sticky="ew", padx=14, pady=(2, 12))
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
        self.xefu_desc_lbl.grid(row=3, column=0, columnspan=3, sticky="w", padx=14, pady=(0, 6))

        cfg_row = ctk.CTkFrame(c2, fg_color="transparent")
        cfg_row.grid(row=4, column=0, columnspan=3, sticky="ew", padx=14, pady=(0, 12))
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

        self.skip_logo_var = ctk.BooleanVar(value=bool(self.settings.get("skip_logo", False)))
        self.skip_logo_chk = ctk.CTkCheckBox(self.adv_frame, text="", variable=self.skip_logo_var)
        self.skip_logo_chk.grid(row=1, column=0, columnspan=2, sticky="w", padx=14, pady=4)

        self.force_d_var = ctk.BooleanVar(value=bool(self.settings.get("force_mount_d", False)))
        self.force_d_chk = ctk.CTkCheckBox(self.adv_frame, text="", variable=self.force_d_var)
        self.force_d_chk.grid(row=2, column=0, columnspan=2, sticky="w", padx=14, pady=4)

        self.net_log_lbl = ctk.CTkLabel(self.adv_frame, text="")
        self.net_log_lbl.grid(row=3, column=0, sticky="w", padx=14, pady=4)
        self.net_log_var = ctk.StringVar(value=str(self.settings.get("net_log", "")))
        self.net_log_entry = ctk.CTkEntry(self.adv_frame, textvariable=self.net_log_var)
        self.net_log_entry.grid(row=3, column=1, sticky="ew", padx=(4, 14), pady=4)

        self.xbe_lbl = ctk.CTkLabel(self.adv_frame, text="")
        self.xbe_lbl.grid(row=4, column=0, sticky="w", padx=14, pady=(4, 10))
        self.xbe_override_var = ctk.StringVar(value="")
        ctk.CTkEntry(self.adv_frame, textvariable=self.xbe_override_var, placeholder_text="default.xbe").grid(
            row=4, column=1, sticky="ew", padx=(4, 14), pady=(4, 10)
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

        # Sync XeFu dropdown options while preserving selected filename
        xefu_labels = [p.get_label(self.lang) for p in patch_xefu.XEFU_PROFILES]
        cur_prof = patch_xefu.PROFILE_BY_NAME[self.selected_xefu_filename]
        self.xefu_menu.configure(values=xefu_labels)
        self.xefu_choice_var.set(cur_prof.get_label(self.lang))

        self.c3_title_lbl.configure(text=self._tr("c3_title"))
        self.usb_lbl.configure(text=self._tr("usb_lbl"))
        self.use_usb_btn.configure(text=self._tr("btn_use_usb"))
        self.refresh_usb_btn.configure(text=self._tr("btn_refresh"))
        self.out_entry.configure(placeholder_text=self._tr("out_ph"))
        self.pick_out_btn.configure(text=self._tr("btn_pick_out"))
        self.subfolder_chk.configure(text=self._tr("chk_subfolder"))

        self.adv_toggle_btn.configure(text=self._tr("adv_hide" if self.advanced_visible else "adv_show"))
        self.aurora_meta_chk.configure(text=self._tr("chk_aurora_meta"))
        self.skip_logo_chk.configure(text=self._tr("chk_skip_logo"))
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
        for p in patch_xefu.XEFU_PROFILES:
            if lbl in (p.label, p.label_en, p.filename):
                self.selected_xefu_filename = p.filename
                break
        self._update_xefu_availability()
        self._save_settings()

    def _update_xefu_availability(self) -> None:
        prof = patch_xefu.PROFILE_BY_NAME[self.selected_xefu_filename]
        pack_str = self.xefu_pack_var.get().strip()
        avail_txt = ""
        if pack_str and Path(pack_str).exists():
            avail = build_usb_package.list_available_xefu(Path(pack_str))
            if avail.get(prof.filename, False):
                avail_txt = self._tr("xefu_avail_ok")
            else:
                avail_txt = self._tr("xefu_avail_missing", fn=prof.filename, title=prof.source_xefutitle)
        self.xefu_desc_lbl.configure(
            text=self._tr(
                "xefu_desc_fmt",
                desc=prof.get_description(self.lang),
                src=prof.source_xefutitle,
                dst=prof.dest_xefutitle,
                avail=avail_txt,
            )
        )
        self._refresh_config_badge()

    def _refresh_config_badge(self) -> None:
        info = self.current_game_info
        pack_str = self.xefu_pack_var.get().strip()
        if not info or not info.xbe_info or not pack_str or not Path(pack_str).exists():
            self.config_badge_lbl.configure(text="")
            return
        matches = game_loader.find_matching_configs(Path(pack_str), info.xbe_info.title_id_hex)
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
                (self._tr("ft_games"), "*.iso *.xiso *.zip"),
                (self._tr("ft_iso"), "*.iso *.xiso"),
                (self._tr("ft_zip"), "*.zip"),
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
        try:
            info = game_loader.inspect_game_source(path)
            self.current_game_info = info
            self.current_game_error = None
            if info.xbe_info:
                self.aurora_title_var.set(info.xbe_info.title_name)
            elif not self.aurora_title_var.get().strip():
                self.aurora_title_var.set(path.stem)
            self.xbe_override_var.set(info.xbe_name)
        except Exception as exc:
            self.current_game_info = None
            self.current_game_error = str(exc)
        self._render_game_metadata()
        self._update_preview_path()

    def _pick_xefu_folder(self) -> None:
        path = filedialog.askdirectory(title=self._tr("dlg_pick_xefu_folder"))
        if path:
            self.xefu_pack_var.set(path)
            self._update_xefu_availability()
            self._save_settings()

    def _pick_xefu_zip(self) -> None:
        path = filedialog.askopenfilename(
            title=self._tr("dlg_pick_xefu_zip"),
            filetypes=[(self._tr("ft_zip"), "*.zip")],
        )
        if path:
            self.xefu_pack_var.set(path)
            self._update_xefu_availability()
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
            "skip_logo": bool(self.skip_logo_var.get()),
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
