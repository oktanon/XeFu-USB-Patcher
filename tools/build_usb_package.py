#!/usr/bin/env python3
"""Stage 6 packager: builds a ready-to-run USB BC package from XeFu pack + game (folder/.iso/.xiso/.zip/.7z)."""

from __future__ import annotations

import argparse
import shutil
import struct
import sys
import tempfile
import threading
import zipfile
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Dict, Iterator, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import game_loader
import patch_xefu
import xex_lib


def copy_tree_clean(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def _find_compat_root(root: Path) -> Path:
    """Resolve the Compatibility/ folder inside root (or root itself if it holds xefu*.xex)."""
    if (root / "xefutitle7.xex").is_file() or any(root.glob("xefu*.xex")):
        return root
    for candidate in (root / "Compatibility", root / "Hacked_Xefu_Pack" / "Compatibility"):
        if candidate.is_dir():
            return candidate
    for p in root.rglob("xefutitle7.xex"):
        return p.parent
    raise FileNotFoundError(f"No se encontró la carpeta Compatibility (con xefu*.xex) dentro de {root}")


@contextmanager
def resolve_xefu_dir(xefu_source: Path) -> Iterator[Path]:
    """Yield a Compatibility/ directory from either a folder or a .zip/.7z pack."""
    if xefu_source.is_dir():
        yield _find_compat_root(xefu_source)
        return
    if xefu_source.is_file() and xefu_source.suffix.lower() in (".zip", ".7z"):
        with tempfile.TemporaryDirectory(prefix="xefu_pack_") as tmp:
            tmp_path = Path(tmp)
            if xefu_source.suffix.lower() == ".7z":
                game_loader.extract_7z(xefu_source, lambda name: game_loader._resolve_member_path(tmp_path, name))
            else:
                with zipfile.ZipFile(xefu_source, "r") as zf:
                    zf.extractall(tmp_path)
            yield _find_compat_root(tmp_path)
        return
    raise FileNotFoundError(f"Ruta de pack XeFu no válida: {xefu_source}")


def list_available_xefu(xefu_source: Path) -> Dict[str, bool]:
    """Return {filename: is_available_with_xefutitle} for all supported XeFu profiles."""
    avail = {p.filename: False for p in patch_xefu.XEFU_PROFILES}
    try:
        with resolve_xefu_dir(xefu_source) as compat:
            for p in patch_xefu.XEFU_PROFILES:
                has_exe = (compat / p.filename).is_file()
                if not p.source_xefutitle:
                    avail[p.filename] = has_exe
                else:
                    has_title = (compat / p.source_xefutitle).is_file() or (compat / p.dest_xefutitle).is_file()
                    avail[p.filename] = has_exe and has_title
    except Exception:
        pass
    return avail


def build_package(
    xefu_source: Path,
    output_dir: Path,
    launcher_path: Path,
    game_source: Optional[Path] = None,
    xefu_name: str = "config_loader_xefu7.xex",
    create_subfolder: bool = True,
    aurora_title: Optional[str] = None,
    aurora_customize: bool = True,
    xbe_override: Optional[str] = None,
    custom_config_bin: Optional[Path] = None,
    show_logo: bool = True,
    hide_signout: bool = True,
    force_mount_d: bool = False,
    net_log_target: Optional[str] = None,
    progress_cb: Optional[game_loader.ProgressCallback] = None,
    log_cb: Optional[Callable[[str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, object]:
    """Build a complete self-contained USB package directory.

    Returns a summary dict with output_path, xefu, xefutitle, xbe_name, title_id_hex, title_name, etc.
    """
    def log(msg: str) -> None:
        if log_cb:
            log_cb(msg)
        else:
            print(msg)

    def check_cancel() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise game_loader.CancelledError("Operación cancelada por el usuario.")

    if not launcher_path.is_file():
        raise FileNotFoundError(
            f"No se encontró el lanzador '{launcher_path}'. Ejecutá setup.bat para compilarlo."
        )

    if xefu_name not in patch_xefu.PROFILE_BY_NAME:
        raise ValueError(f"Variante XeFu no soportada: {xefu_name}")
    profile = patch_xefu.PROFILE_BY_NAME[xefu_name]

    # Pre-inspect game source if supplied so we know the folder name and Title ID upfront
    source_info: Optional[game_loader.GameSourceInfo] = None
    if game_source is not None:
        log(f"[1/5] Analizando juego: {game_source}")
        source_info = game_loader.inspect_game_source(game_source)
        log(f"      Formato detectado: {source_info.format_label}")
        if source_info.xbe_info:
            log(
                f"      Título: {source_info.xbe_info.title_name} "
                f"(Title ID: {source_info.xbe_info.title_id_hex}, {source_info.xbe_info.region_label})"
            )

    check_cancel()

    # Determine final output directory
    resolved_title = (
        aurora_title.strip()
        if aurora_title and aurora_title.strip()
        else (
            source_info.xbe_info.title_name
            if source_info and source_info.xbe_info
            else (game_source.stem if game_source else "XboxClassic")
        )
    )
    if create_subfolder:
        folder_name = game_loader.sanitize_folder_name(resolved_title)
        final_out = output_dir / folder_name
    else:
        final_out = output_dir

    log(f"[2/5] Preparando estructura en: {final_out}")
    compat_out = final_out / "hddx" / "Compatibility"
    compat_out.mkdir(parents=True, exist_ok=True)
    for rel in ("xbox1/TDATA", "xbox1/UDATA", "cache/Xbox0", "cache/Xbox1", "cache/Xbox2"):
        (final_out / rel).mkdir(parents=True, exist_ok=True)

    # Extract / copy game files first (in case zip_iso/7z_iso reveals XBE metadata only after inner ISO extraction)
    game_out = final_out / "game"
    detected_xbe_info: Optional[game_loader.XbeInfo] = source_info.xbe_info if source_info else None
    detected_xbe_name = xbe_override.strip() if xbe_override and xbe_override.strip() else "default.xbe"

    if game_source is not None:
        log("[3/5] Extrayendo/copiando archivos del juego...")
        if game_out.exists():
            shutil.rmtree(game_out)
        xbe_found, xbe_info_after = game_loader.extract_game_source(
            game_source,
            game_out,
            progress_cb=progress_cb,
            log_cb=log,
            cancel_event=cancel_event,
        )
        if not (xbe_override and xbe_override.strip()):
            detected_xbe_name = xbe_found
        if xbe_info_after is not None:
            detected_xbe_info = xbe_info_after
        if not aurora_title and detected_xbe_info:
            resolved_title = detected_xbe_info.title_name
    else:
        game_out.mkdir(parents=True, exist_ok=True)
        (game_out / "PLACE_GAME_FILES_HERE.txt").write_text(
            f"Copia aqui los archivos extraidos de tu ISO de Xbox original (incluyendo {detected_xbe_name}).\n",
            encoding="utf-8",
        )

    check_cancel()

    # Patch selected XeFu & copy its exact xefutitle (if needed) + dash/ + Configs/
    if profile.source_xefutitle:
        log(f"[4/5] Parcheando {profile.filename} y copiando {profile.source_xefutitle} -> {profile.dest_xefutitle}...")
    else:
        log(f"[4/5] Parcheando {profile.filename} (build autocontenido sin xefutitle externo)...")
    with resolve_xefu_dir(xefu_source) as compat_src:
        src_xefu = compat_src / profile.filename
        if not src_xefu.is_file():
            raise FileNotFoundError(f"No se encontró {profile.filename} en {compat_src}")
        _, _, patched_bytes = patch_xefu.apply_patches(
            src_xefu.read_bytes(), force_mount_d=force_mount_d
        )
        (compat_out / profile.filename).write_bytes(patched_bytes)

        if profile.source_xefutitle:
            # Resolve source xefutitle (allow either source_xefutitle or dest_xefutitle in source pack)
            src_title_dll = compat_src / profile.source_xefutitle
            if not src_title_dll.is_file():
                src_title_dll = compat_src / profile.dest_xefutitle
            if not src_title_dll.is_file():
                raise FileNotFoundError(
                    f"Falta {profile.source_xefutitle} (requerido por {profile.filename}) en {compat_src}"
                )
            shutil.copy2(src_title_dll, compat_out / profile.dest_xefutitle)
            # Also mirror xefutitle into game/ so xboxkrnl finds the static DLL even if it resolves relative to szMountPath
            game_out.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_title_dll, game_out / profile.dest_xefutitle)

        # Always ship the logo stage when possible so show_logo can be toggled later from xefu_usb.ini
        logo_out = compat_out / patch_xefu.BOOT_LOGO_FILENAME
        logo_out.unlink(missing_ok=True)
        logo_ready = False
        src_logo = compat_src / "xbox.xex"
        if src_logo.is_file():
            try:
                logo_out.write_bytes(patch_xefu.patch_boot_logo(src_logo.read_bytes()))
                logo_ready = True
            except (ValueError, IndexError, struct.error) as exc:
                log(f"      Aviso: no se pudo preparar el logo de Xbox ({exc}). El juego arrancará sin logo.")
        else:
            log("      Aviso: el pack no incluye xbox.xex. El juego arrancará sin el logo de Xbox.")

        for subdir in ("Configs", "dash"):
            src_sub = compat_src / subdir
            if src_sub.is_dir():
                copy_tree_clean(src_sub, compat_out / subdir)

    # Optional custom .bin config override
    if custom_config_bin is not None:
        if not custom_config_bin.is_file():
            raise FileNotFoundError(f"Config personalizado no encontrado: {custom_config_bin}")
        cfg_dst_dir = compat_out / "Configs"
        cfg_dst_dir.mkdir(parents=True, exist_ok=True)
        dst_name = (
            f"{detected_xbe_info.title_id_hex}.bin"
            if detected_xbe_info is not None
            else custom_config_bin.name
        )
        shutil.copy2(custom_config_bin, cfg_dst_dir / dst_name)
        log(f"      Config personalizado copiado como Configs\\{dst_name}")

    check_cancel()

    # Customize default.xex with Aurora title & Title ID
    log("[5/5] Generando default.xex y xefu_usb.ini...")
    launcher_bytes = launcher_path.read_bytes()
    if aurora_customize:
        tid = detected_xbe_info.title_id if detected_xbe_info is not None else None
        launcher_bytes = xex_lib.customize_launcher_xex(launcher_bytes, resolved_title, title_id=tid)
        log(
            f"      Aurora metadata inyectada: '{resolved_title}' "
            f"(Title ID: {f'{tid:08X}' if tid is not None else '58454655'})"
        )
    (final_out / "default.xex").write_bytes(launcher_bytes)

    ini_xefutitle = profile.dest_xefutitle if profile.dest_xefutitle else "none"
    ini_text = (
        f"xefu={profile.filename}\n"
        f"xefutitle={ini_xefutitle}\n"
        f"xbe={detected_xbe_name}\n"
        f"show_logo={1 if show_logo and logo_ready else 0}\n"
        f"hide_signout={1 if hide_signout else 0}\n"
        "region_flags=0\n"
    )
    (final_out / "xefu_usb.ini").write_text(ini_text, encoding="utf-8")

    if net_log_target and net_log_target.strip():
        (final_out / "net_log.txt").write_text(net_log_target.strip() + "\n", encoding="utf-8")

    log(f"¡Listo! Paquete generado en: {final_out}")
    return {
        "output_path": final_out,
        "xefu": profile.filename,
        "xefutitle": ini_xefutitle,
        "xbe_name": detected_xbe_name,
        "title_name": resolved_title,
        "title_id_hex": detected_xbe_info.title_id_hex if detected_xbe_info else "58454655",
        "region_label": detected_xbe_info.region_label if detected_xbe_info else "Desconocida",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--xefu-dir",
        type=Path,
        required=True,
        help="Carpeta Compatibility/ o archivo .zip/.7z del pack de XeFu",
    )
    parser.add_argument(
        "--launcher",
        type=Path,
        default=Path("build/launcher/default.xex"),
        help="Ruta al lanzador compilado default.xex",
    )
    parser.add_argument(
        "--game-dir",
        "--game",
        dest="game_source",
        type=Path,
        default=None,
        help="Carpeta del juego, .iso, .xiso, .zip o .7z (opcional)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Carpeta de salida",
    )
    parser.add_argument(
        "--xefu",
        choices=[p.filename for p in patch_xefu.XEFU_PROFILES],
        default="config_loader_xefu7.xex",
        help="Versión de XeFu a utilizar (default: config_loader_xefu7.xex)",
    )
    parser.add_argument(
        "--create-subfolder",
        action="store_true",
        help="Crear subcarpeta con el nombre del juego dentro de --output",
    )
    parser.add_argument("--title-name", default=None, help="Nombre visible en Aurora")
    parser.add_argument("--no-aurora-meta", action="store_true", help="No modificar título/TitleID de default.xex")
    parser.add_argument("--xbe", default=None, help="Nombre del .xbe dentro de game/ (default: autodetectar)")
    parser.add_argument("--custom-config", type=Path, default=None, help="Archivo .bin de config para Configs\\")
    parser.add_argument("--no-logo", action="store_true", help="No mostrar el logo de Xbox al arrancar (show_logo=0)")
    parser.add_argument(
        "--keep-signout-message",
        action="store_true",
        help="Dejar que XeFu cierre y reabra la sesión del perfil, con su mensaje (hide_signout=0)",
    )
    parser.add_argument("--force-mount-d", action="store_true", help="Forzar montaje D: en XeFu")
    parser.add_argument("--net-log", default=None, help="IP PUERTO para net_log.txt (ej. '192.168.0.10 7370')")
    args = parser.parse_args()

    build_package(
        xefu_source=args.xefu_dir,
        output_dir=args.output,
        launcher_path=args.launcher,
        game_source=args.game_source,
        xefu_name=args.xefu,
        create_subfolder=args.create_subfolder,
        aurora_title=args.title_name,
        aurora_customize=not args.no_aurora_meta,
        xbe_override=args.xbe,
        custom_config_bin=args.custom_config,
        show_logo=not args.no_logo,
        hide_signout=not args.keep_signout_message,
        force_mount_d=args.force_mount_d,
        net_log_target=args.net_log,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
