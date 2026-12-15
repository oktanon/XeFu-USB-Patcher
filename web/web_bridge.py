"""Bridge between the web prototype (Pyodide) and the desktop patcher modules.

The web page copies patch_xefu.py and xex_lib.py from tools/ unchanged, so the browser runs the
exact same patching code as the desktop app. This module only adapts inputs/outputs to JSON-friendly
values and Pyodide's in-memory filesystem.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

import patch_xefu
import xex_lib

IO_DIR = Path("/io")


def profiles_json() -> str:
    """Return every supported XeFu profile as JSON for the page's selector."""
    return json.dumps(
        [
            {
                "filename": p.filename,
                "label_es": p.label,
                "label_en": p.label_en,
                "description_es": p.description,
                "description_en": p.description_en,
                "source_xefutitle": p.source_xefutitle,
                "dest_xefutitle": p.dest_xefutitle,
            }
            for p in patch_xefu.XEFU_PROFILES
        ]
    )


def build_patched_files(
    xefu_name: str,
    title_name: str,
    title_id: int,
    aurora_customize: bool,
    force_mount_d: bool,
) -> str:
    """Patch the files the page wrote under /io/in and write results under /io/out.

    Inputs:  /io/in/xefu.xex, /io/in/default.xex, optional /io/in/xbox.xex
    Outputs: /io/out/<xefu_name>, /io/out/default.xex, optional /io/out/xbox_logo.xex
    Returns a JSON summary with warnings for the page log.
    """
    if xefu_name not in patch_xefu.PROFILE_BY_NAME:
        raise ValueError(f"Variante XeFu no soportada: {xefu_name}")

    in_dir = IO_DIR / "in"
    out_dir = IO_DIR / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.iterdir():
        old.unlink()

    warnings = []

    _, _, patched_xefu = patch_xefu.apply_patches(
        (in_dir / "xefu.xex").read_bytes(), force_mount_d=force_mount_d
    )
    (out_dir / xefu_name).write_bytes(patched_xefu)

    logo_ready = False
    logo_src = in_dir / "xbox.xex"
    if logo_src.is_file():
        try:
            (out_dir / patch_xefu.BOOT_LOGO_FILENAME).write_bytes(
                patch_xefu.patch_boot_logo(logo_src.read_bytes())
            )
            logo_ready = True
        except (ValueError, IndexError, struct.error) as exc:
            warnings.append(f"logo:{exc}")
    else:
        warnings.append("logo:missing")

    launcher = (in_dir / "default.xex").read_bytes()
    if aurora_customize:
        launcher = xex_lib.customize_launcher_xex(
            launcher, title_name, title_id=title_id if title_id >= 0 else None
        )
    (out_dir / "default.xex").write_bytes(launcher)

    return json.dumps({"logo_ready": logo_ready, "warnings": warnings})
