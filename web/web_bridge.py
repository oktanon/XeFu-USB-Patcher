"""Bridge between the web prototype (Pyodide) and the desktop patcher modules.

The web page copies patch_xefu.py, xex_lib.py and compat_db.py from tools/ unchanged, so the browser
runs the exact same patching and XeFu-recommendation code as the desktop app. This module only adapts
inputs/outputs to JSON-friendly values and Pyodide's in-memory filesystem.
"""

from __future__ import annotations

import json
import struct
from pathlib import Path

import patch_xefu
import xex_lib

IO_DIR = Path("/io")
DATA_DIR = Path("/data")

_compat_db = None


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


def status_meta_json() -> str:
    """Labels and ranks of every ConsoleMods status, for the page's pills and dropdown."""
    import compat_db

    return json.dumps(
        {
            key: {
                "rank": m.rank,
                "label_es": m.label_es,
                "label_en": m.label_en,
                "short_es": m.short_es,
                "short_en": m.short_en,
            }
            for key, m in compat_db.STATUS_META.items()
        }
    )


def compat_sources_json() -> str:
    """The open GitHub mirror of ConsoleMods + MobCat Title IDs the desktop app also downloads."""
    import compat_db

    return json.dumps({"compat": compat_db.MIRROR_COMPAT_URL, "mobcat": compat_db.MIRROR_MOBCAT_URL})


def load_compat() -> str:
    """Load the ConsoleMods + MobCat mirror JSONs the page wrote to /data, like the desktop cache.

    The page saves the raw mirror files under the desktop cache names; CompatDatabase.load_from_cache
    accepts both the raw mirror lists and its own cache format, so parsing is identical to the desktop.
    """
    global _compat_db
    import compat_db

    db = compat_db.CompatDatabase(DATA_DIR)
    db.load_from_cache()
    _compat_db = db
    return json.dumps({"entries": len(db.entries), "title_ids": len(db.title_id_map)})


def recommend(
    title_id_hex: str,
    xbe_title: str,
    source_name: str,
    available_json: str,
    has_community_config: bool,
) -> str:
    """Match a game in ConsoleMods and recommend a XeFu, exactly like the desktop GUI does."""
    if _compat_db is None or not _compat_db.is_loaded:
        return json.dumps({"loaded": False})

    match = _compat_db.match_game(
        title_id_hex=title_id_hex or None,
        xbe_title=xbe_title or None,
        source_name=source_name or None,
    )
    entry = match.entry
    result = {"loaded": True, "match": None, "statuses": {}, "rec": None}
    if entry is None:
        return json.dumps(result)

    result["match"] = {
        "name": entry.name,
        "confidence": round(match.confidence, 3),
        "method": match.method,
        "matched_via": match.matched_via,
        "tested_by": entry.tested_by,
        "known_issues": entry.known_issues,
        "overall_status": entry.best_status(),
    }
    result["statuses"] = {p.filename: entry.status_for_profile(p.filename) for p in patch_xefu.XEFU_PROFILES}
    rec = _compat_db.recommend_xefu(
        entry,
        available_xefu=json.loads(available_json),
        has_community_config=has_community_config,
    )
    result["rec"] = {
        "recommended_filename": rec.recommended_filename,
        "recommended_status": rec.recommended_status,
        "reason_key": rec.reason_key,
        "is_available_in_pack": rec.is_available_in_pack,
        "alternatives": rec.alternatives,
        "overall_status": rec.overall_status,
    }
    return json.dumps(result)
