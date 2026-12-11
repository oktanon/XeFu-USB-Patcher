#!/usr/bin/env python3
"""Bilingual (EN / ES) localization strings and OS locale detection for XeFu-USB-Patcher."""

from __future__ import annotations

import ctypes
import locale
import os
from typing import Dict


def detect_default_language() -> str:
    """Return 'es' when Windows/system UI locale is Spanish, otherwise 'en'."""
    if os.name == "nt":
        try:
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            # Primary language ID 0x0A is Spanish
            if (lang_id & 0x3FF) == 0x0A:
                return "es"
        except Exception:
            pass
    try:
        loc, _ = locale.getlocale()
        if loc and loc.lower().startswith(("es", "spanish")):
            return "es"
    except Exception:
        pass
    return "en"


TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "en": {
        "window_title": "XeFu-USB-Patcher — Original Xbox on 360 without HddX",
        "header_title": "XeFu-USB-Patcher",
        "header_subtitle": "Package an Original Xbox game + patched XeFu + xsdk launcher ready to copy to USB and run from Aurora.",
        "dark_mode": "Dark mode",
        # Card 1: Game
        "c1_title": "1. Original Xbox Game",
        "c1_formats": "Accepted formats: unpacked folder (with default.xbe), .iso / .xiso image (XISO or Redump ISO), or .zip archive.",
        "c1_placeholder": "Select a .iso, .xiso, .zip file or unpacked game folder...",
        "btn_pick_game_file": "Choose file (.iso/.xiso/.zip)",
        "btn_pick_game_folder": "Choose folder",
        "game_none": "No game selected (you can still generate an empty package and copy game files later).",
        "game_meta_with_xbe": "{fmt} | {count} file(s), {mb:.1f} MB | Title: {title} | Title ID: {tid} | {region} | XBE: {xbe}",
        "game_meta_no_xbe": "{fmt} | {mb:.1f} MB (default.xbe metadata will be read during extraction).",
        "game_err": "Error reading game: {err}",
        "cfg_found": "Community config found in Configs\\: {names}",
        "cfg_none": "No special config for {tid} in Configs\\ (will use default table).",
        "aurora_name_lbl": "Aurora / subfolder name:",
        "aurora_name_ph": "Auto-filled from default.xbe (e.g. Simpsons Hit & Run)",
        # Card 2: XeFu
        "c2_title": "2. XeFu Emulator & Compatibility Pack",
        "c2_placeholder": "Compatibility\\ folder or XeFu pack .zip file...",
        "btn_pick_xefu_folder": "Choose pack folder",
        "btn_pick_xefu_zip": "Choose pack .zip",
        "xefu_ver_lbl": "XeFu version:",
        "xefu_avail_ok": " [Available in pack]",
        "xefu_avail_missing": " [Missing {fn} or {title} in pack]",
        "xefu_desc_fmt": "{desc} (Uses {src} -> {dst}){avail}",
        "custom_cfg_lbl": "Custom .bin config (optional):",
        "custom_cfg_ph": "Optional: use custom .bin for Configs\\",
        "btn_pick_cfg": "Choose .bin",
        # Card 3: Output / USB
        "c3_title": "3. Output Folder / USB Drive",
        "usb_lbl": "Detected USB drives:",
        "usb_none": "No USB / removable drives detected",
        "btn_use_usb": "Use USB (\\BC)",
        "btn_refresh": "Refresh",
        "out_ph": "Output folder (e.g. E:\\BC)",
        "btn_pick_out": "Choose folder...",
        "chk_subfolder": "Create subfolder automatically using game name",
        "preview_choose": "Choose an output folder.",
        "preview_final": "Final destination: {path}",
        # Advanced
        "adv_show": "Advanced options ▸",
        "adv_hide": "Advanced options ▾",
        "chk_aurora_meta": "Write game title & Title ID into default.xex (for Aurora display)",
        "chk_skip_logo": "Skip Original Xbox boot splash animation (skip_logo=1)",
        "chk_force_d": "Force D: symlink inside XeFu (--force-mount-d)",
        "net_log_lbl": "Network log (net_log.txt, IP PORT):",
        "net_log_ph": "Optional, e.g. 192.168.0.10 7370",
        "xbe_lbl": ".xbe executable (blank = auto-detect):",
        # Log & Footer
        "log_show": "Show process log ▸",
        "log_hide": "Hide process log ▾",
        "status_ready": "Ready to build package.",
        "status_starting": "Starting packaging...",
        "status_extracting": "Extracting ({pct}% — {done:.1f}/{tot:.1f} MB): {label}",
        "status_done": "Package ready at {path}!",
        "status_cancelling": "Cancelling...",
        "status_cancelled": "Operation cancelled.",
        "status_error": "Error: {err}",
        "btn_open_out": "Open output folder",
        "btn_cancel": "Cancel",
        "btn_build": "Build Xbox 360 Package",
        # Dialogs
        "dlg_pick_game_file": "Select Original Xbox game (.iso, .xiso, .zip)",
        "dlg_pick_game_folder": "Select unpacked game folder (with default.xbe)",
        "dlg_pick_xefu_folder": "Select Compatibility folder from XeFu pack",
        "dlg_pick_xefu_zip": "Select XeFu pack .zip file",
        "dlg_pick_cfg": "Select .bin config file",
        "dlg_pick_out": "Select output folder",
        "ft_games": "Original Xbox Games",
        "ft_iso": "ISO / XISO Images",
        "ft_zip": "ZIP Archives",
        "ft_all": "All Files",
        "err_missing_pack_title": "Missing XeFu Pack",
        "err_missing_pack_msg": "Select the Compatibility folder or .zip file of your XeFu pack.",
        "err_missing_out_title": "Missing Output Folder",
        "err_missing_out_msg": "Choose an output folder or USB drive.",
        "err_missing_launcher_title": "Missing default.xex",
        "err_missing_launcher_msg": "Launcher not found at {path}.\nRun setup.bat first.",
        "err_bad_game_title": "Invalid Game Path",
        "err_bad_game_msg": "Path does not exist: {path}",
        "ok_title": "Package Built Successfully",
        "ok_msg": (
            "USB package ready at:\n{out}\n\n"
            "Title: {title} ({tid})\n"
            "XeFu: {xefu} + {xefutitle}\n"
            "Executable: game\\{xbe}\n\n"
            "On your RGH Xbox 360, launch default.xex from Aurora."
        ),
        "err_build_title": "Packaging Failed",
        "log_cancelled": "[Cancelled by user]",
    },
    "es": {
        "window_title": "XeFu-USB-Patcher — Xbox Original en 360 sin HddX",
        "header_title": "XeFu-USB-Patcher",
        "header_subtitle": "Prepara tu juego de Xbox original + XeFu parcheado + lanzador xsdk listo para copiar al USB y abrir desde Aurora.",
        "dark_mode": "Modo oscuro",
        # Card 1: Game
        "c1_title": "1. Juego de Xbox Original",
        "c1_formats": "Formatos aceptados: carpeta descomprimida (con default.xbe), imagen .iso / .xiso (XISO o Redump ISO) o archivo .zip.",
        "c1_placeholder": "Seleccioná un .iso, .xiso, .zip o carpeta del juego...",
        "btn_pick_game_file": "Elegir archivo (.iso/.xiso/.zip)",
        "btn_pick_game_folder": "Elegir carpeta",
        "game_none": "Sin juego seleccionado (podés generar igualmente la carpeta vacía para copiar los archivos luego).",
        "game_meta_with_xbe": "{fmt} | {count} archivo(s), {mb:.1f} MB | Título: {title} | Title ID: {tid} | {region} | XBE: {xbe}",
        "game_meta_no_xbe": "{fmt} | {mb:.1f} MB (los datos de default.xbe se leerán al extraer).",
        "game_err": "Error leyendo el juego: {err}",
        "cfg_found": "Config comunitario encontrado en Configs\\: {names}",
        "cfg_none": "Sin config especial para {tid} en Configs\\ (usará la tabla por defecto).",
        "aurora_name_lbl": "Nombre en Aurora / subcarpeta:",
        "aurora_name_ph": "Se completa automático desde default.xbe (ej. Simpsons Hit & Run)",
        # Card 2: XeFu
        "c2_title": "2. Emulador XeFu y Pack de Compatibilidad",
        "c2_placeholder": "Carpeta Compatibility\\ o archivo .zip del pack XeFu...",
        "btn_pick_xefu_folder": "Elegir carpeta pack",
        "btn_pick_xefu_zip": "Elegir .zip pack",
        "xefu_ver_lbl": "Versión de XeFu:",
        "xefu_avail_ok": " [Disponible en el pack]",
        "xefu_avail_missing": " [Falta {fn} o {title} en el pack]",
        "xefu_desc_fmt": "{desc} (Usa {src} -> {dst}){avail}",
        "custom_cfg_lbl": "Config .bin personalizado (opcional):",
        "custom_cfg_ph": "Opcional: usar .bin propio para Configs\\",
        "btn_pick_cfg": "Elegir .bin",
        # Card 3: Output / USB
        "c3_title": "3. Carpeta de Salida / Unidad USB",
        "usb_lbl": "Unidades USB detectadas:",
        "usb_none": "No se detectaron USB/discos extraíbles",
        "btn_use_usb": "Usar USB (\\BC)",
        "btn_refresh": "Actualizar",
        "out_ph": "Carpeta de salida (ej. E:\\BC)",
        "btn_pick_out": "Elegir carpeta...",
        "chk_subfolder": "Crear subcarpeta automática con el nombre del juego",
        "preview_choose": "Elegí una carpeta de salida.",
        "preview_final": "Destino final: {path}",
        # Advanced
        "adv_show": "Opciones avanzadas ▸",
        "adv_hide": "Opciones avanzadas ▾",
        "chk_aurora_meta": "Grabar nombre y Title ID del juego en default.xex (para que Aurora lo reconozca)",
        "chk_skip_logo": "Saltar animación/logo de Xbox original al arrancar (skip_logo=1)",
        "chk_force_d": "Forzar montaje de D: dentro de XeFu (--force-mount-d)",
        "net_log_lbl": "Log por red (net_log.txt, IP PUERTO):",
        "net_log_ph": "Opcional, ej: 192.168.0.10 7370",
        "xbe_lbl": "Ejecutable .xbe (vacío = autodetectar):",
        # Log & Footer
        "log_show": "Ver registro de proceso ▸",
        "log_hide": "Ocultar registro de proceso ▾",
        "status_ready": "Listo para empaquetar.",
        "status_starting": "Iniciando empaquetado...",
        "status_extracting": "Extrayendo ({pct}% — {done:.1f}/{tot:.1f} MB): {label}",
        "status_done": "¡Paquete listo en {path}!",
        "status_cancelling": "Cancelando...",
        "status_cancelled": "Operación cancelada.",
        "status_error": "Error: {err}",
        "btn_open_out": "Abrir carpeta generada",
        "btn_cancel": "Cancelar",
        "btn_build": "Armar paquete para Xbox 360",
        # Dialogs
        "dlg_pick_game_file": "Seleccionar juego (.iso, .xiso, .zip)",
        "dlg_pick_game_folder": "Seleccionar carpeta descomprimida del juego (con default.xbe)",
        "dlg_pick_xefu_folder": "Seleccionar carpeta Compatibility del pack XeFu",
        "dlg_pick_xefu_zip": "Seleccionar .zip del pack XeFu",
        "dlg_pick_cfg": "Seleccionar config .bin",
        "dlg_pick_out": "Seleccionar carpeta de salida",
        "ft_games": "Juegos Xbox Original",
        "ft_iso": "Imágenes ISO / XISO",
        "ft_zip": "Archivos ZIP",
        "ft_all": "Todos los archivos",
        "err_missing_pack_title": "Falta pack XeFu",
        "err_missing_pack_msg": "Seleccioná la carpeta Compatibility o el .zip del pack de XeFu.",
        "err_missing_out_title": "Falta carpeta de salida",
        "err_missing_out_msg": "Elegí una carpeta o unidad USB de salida.",
        "err_missing_launcher_title": "Falta default.xex",
        "err_missing_launcher_msg": "No se encontró el lanzador en {path}.\nEjecutá setup.bat primero.",
        "err_bad_game_title": "Ruta de juego inválida",
        "err_bad_game_msg": "No existe: {path}",
        "ok_title": "Paquete creado con éxito",
        "ok_msg": (
            "Carpeta lista para copiar al USB (o ya en tu USB):\n{out}\n\n"
            "Título: {title} ({tid})\n"
            "XeFu: {xefu} + {xefutitle}\n"
            "Ejecutable: game\\{xbe}\n\n"
            "En tu Xbox 360 RGH, abrí default.xex desde Aurora."
        ),
        "err_build_title": "Error al empaquetar",
        "log_cancelled": "[Cancelado por el usuario]",
    },
}
