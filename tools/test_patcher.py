#!/usr/bin/env python3
"""Comprehensive automated tests for multi-XeFu patcher, XEX2 customization, XDVDFS/ZIP loader, packager, and GUI."""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_usb_package  # noqa: E402
import game_loader  # noqa: E402
import patch_xefu  # noqa: E402
import xex_lib  # noqa: E402


def make_synthetic_xbe(title_id: int, title_name: str, region_mask: int = 0x07) -> bytes:
    """Build a minimal valid XBEH binary with certificate at offset 0x180."""
    base_addr = 0x00010000
    cert_off = 0x180
    buf = bytearray(0x400)
    buf[0:4] = b"XBEH"
    struct.pack_into("<I", buf, 0x104, base_addr)
    struct.pack_into("<I", buf, 0x118, base_addr + cert_off)
    struct.pack_into("<I", buf, cert_off + 0x08, title_id)
    encoded_name = title_name.encode("utf-16-le")[:78]
    buf[cert_off + 0x0C : cert_off + 0x0C + len(encoded_name)] = encoded_name
    struct.pack_into("<I", buf, cert_off + 0xA0, region_mask)
    return bytes(buf)


def build_synthetic_xdvdfs(files: dict[str, bytes], base_offset: int = 0) -> bytes:
    """Build a minimal valid XDVDFS image (root dir with flat + 1-level subdir) at base_offset."""
    sector_sz = 2048
    # Layout after base_offset:
    #   sector 32: volume descriptor
    #   sector 33: root directory table
    #   sector 34: 'data' subdirectory table (if any)
    #   sector 35+: file payloads
    root_entries = []
    sub_entries = []
    next_sec = 35
    payload_chunks = bytearray()

    for rel, content in sorted(files.items()):
        aligned_len = ((len(content) + sector_sz - 1) // sector_sz) * sector_sz or sector_sz
        if "/" in rel:
            _, name = rel.split("/", 1)
            sub_entries.append((name, next_sec, len(content), 0x20))
        else:
            root_entries.append((rel, next_sec, len(content), 0x20))
        payload_chunks.extend(content)
        payload_chunks.extend(bytes(aligned_len - len(content)))
        next_sec += aligned_len // sector_sz

    def encode_dir(entries):
        # Simple linear right-leaning tree (sufficient for XdvdfsReader B-tree traversal)
        buf = bytearray()
        offsets = []
        for idx, (name, sec, sz, attrs) in enumerate(entries):
            offsets.append(len(buf))
            nb = name.encode("latin1")
            rec_len = ((14 + len(nb) + 3) // 4) * 4
            buf.extend(bytes(rec_len))
        for idx, (name, sec, sz, attrs) in enumerate(entries):
            pos = offsets[idx]
            nb = name.encode("latin1")
            right_val = (offsets[idx + 1] // 4) if idx + 1 < len(entries) else 0
            struct.pack_into("<HHIIBB", buf, pos, 0, right_val, sec, sz, attrs, len(nb))
            buf[pos + 14 : pos + 14 + len(nb)] = nb
        pad = ((len(buf) + sector_sz - 1) // sector_sz) * sector_sz - len(buf)
        if pad == 0 and len(buf) == 0:
            pad = sector_sz
        buf.extend(bytes(pad))
        return bytes(buf)

    sub_buf = encode_dir(sub_entries) if sub_entries else bytes(sector_sz)
    if sub_entries:
        root_entries.append(("Data", 34, len(sub_buf), 0x10))
    root_buf = encode_dir(root_entries)

    total_sectors = next_sec
    img = bytearray(base_offset + total_sectors * sector_sz)
    vol_off = base_offset + 32 * sector_sz
    img[vol_off : vol_off + 20] = game_loader.XDVDFS_MAGIC
    struct.pack_into("<II", img, vol_off + 20, 33, len(root_buf))
    img[vol_off + 0x7EC : vol_off + 0x7EC + 20] = game_loader.XDVDFS_MAGIC

    img[base_offset + 33 * sector_sz : base_offset + 34 * sector_sz] = root_buf[:sector_sz]
    img[base_offset + 34 * sector_sz : base_offset + 35 * sector_sz] = sub_buf[:sector_sz]
    img[base_offset + 35 * sector_sz :] = payload_chunks
    return bytes(img)


def test_all_xefu_variants() -> None:
    compat = ROOT / "Hacked_Xefu_Pack" / "Compatibility"
    out_dir = ROOT / "build" / "test_out" / "xefu"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for prof in patch_xefu.XEFU_PROFILES:
        src_path = compat / prof.filename
        raw = src_path.read_bytes()

        orig_info = xex_lib.verify_xex(raw)
        assert orig_info["section_digest_ok"] and orig_info["header_digest_ok"]

        xex = xex_lib.XexImage(raw)
        orig_img = xex.decompress_image()
        sites = patch_xefu.discover_patch_sites(xex, orig_img, force_mount_d=False)
        assert len(sites) == 4

        _, patched_img, out_xex = patch_xefu.apply_patches(raw, force_mount_d=False)
        out_path = out_dir / prof.filename
        out_path.write_bytes(out_xex)

        repacked_info = xex_lib.verify_xex(out_xex, expected_image=patched_img)
        assert repacked_info["compression"] == xex_lib.COMPRESSION_BASIC
        assert repacked_info["encryption"] == xex_lib.ENCRYPTION_NONE

        diffs = [i for i in range(len(orig_img)) if orig_img[i] != patched_img[i]]
        expected_offsets = sorted(va - 0x82000000 + b for va, _, _, _ in sites for b in range(4))
        assert diffs == expected_offsets, f"{prof.filename}: diff mismatch"

        # Verify patch_xefu refuses already-patched binary
        res = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "patch_xefu.py"), str(out_path), str(out_dir / f"re_{prof.filename}")],
            capture_output=True,
            text=True,
        )
        assert res.returncode != 0, f"{prof.filename}: should refuse re-patch"
        print(f"[PASS] {prof.filename}: verified original, dynamic 16B patch, repacked ({len(out_xex)}B), and re-patch refusal")

    # Verify refusal on xbox.xex
    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "patch_xefu.py"), str(compat / "xbox.xex"), str(out_dir / "xbox_bad.xex")],
        capture_output=True,
        text=True,
    )
    assert res.returncode != 0
    print("[PASS] xbox.xex: correctly refused")


def test_aurora_customization() -> None:
    for launcher_path in (ROOT / "build" / "launcher" / "default.xex", ROOT / "assets" / "default.xex"):
        raw = launcher_path.read_bytes()
        base_info = xex_lib.verify_xex(raw)
        assert base_info["section_digest_ok"] and base_info["header_digest_ok"]
        custom = xex_lib.customize_launcher_xex(raw, "Simpsons Hit & Run", title_id=0x56550010)
        info = xex_lib.verify_xex(custom)
        assert info["section_digest_ok"] and info["header_digest_ok"]
        xex = xex_lib.XexImage(custom)
        assert xex.execution_info()[3] == 0x56550010
        img = xex.decompress_image()
        assert b"Simpsons Hit & Run" in img[:0x800]
    print("[PASS] customize_launcher_xex + assets/default.xex: updated XDBF title & Title ID 56550010, SHA-1 verified")


def test_formats_and_packager() -> None:
    work = ROOT / "build" / "test_out" / "formats"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)

    xbe_bytes = make_synthetic_xbe(0x56550010, "The Simpsons Hit & Run", region_mask=0x01)
    files = {
        "default.xbe": xbe_bytes,
        "Data/test.bin": b"SIMPSONS_ASSET_DATA_1234",
    }

    # 1. XISO (offset 0)
    xiso_path = work / "shar.xiso"
    xiso_path.write_bytes(build_synthetic_xdvdfs(files, base_offset=0))
    info_xiso = game_loader.inspect_game_source(xiso_path)
    assert info_xiso.xbe_info and info_xiso.xbe_info.title_id_hex == "56550010"
    assert info_xiso.xbe_info.region_label == "NTSC-U"

    # 2. Redump ISO (small simulated offset? Use real 0x02080000 offset = 32.5 MB sparse-written)
    redump_path = work / "shar_redump.iso"
    redump_path.write_bytes(build_synthetic_xdvdfs(files, base_offset=0x02080000))
    info_redump = game_loader.inspect_game_source(redump_path)
    assert info_redump.xbe_info and info_redump.xbe_info.title_id_hex == "56550010"

    # 3. ZIP with wrapper folder
    zip_files_path = work / "shar_files.zip"
    with zipfile.ZipFile(zip_files_path, "w") as zf:
        zf.writestr("SHAR_PC/default.xbe", xbe_bytes)
        zf.writestr("SHAR_PC/Data/test.bin", b"SIMPSONS_ASSET_DATA_1234")
    info_zip = game_loader.inspect_game_source(zip_files_path)
    assert info_zip.format_kind == "zip_files"
    assert info_zip.strip_prefix == "SHAR_PC"

    # 4. ZIP wrapping .xiso
    zip_iso_path = work / "shar_wrapped_iso.zip"
    with zipfile.ZipFile(zip_iso_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(xiso_path, arcname="shar.xiso")

    # 5. End-to-end build_package across xefu2021a (verifies xefutitle.xex), xefu7b (xefutitle7b.xex), zip_iso
    compat = ROOT / "Hacked_Xefu_Pack" / "Compatibility"
    launcher = ROOT / "build" / "launcher" / "default.xex"

    res_2021 = build_usb_package.build_package(
        xefu_source=compat,
        output_dir=work / "out_2021",
        launcher_path=launcher,
        game_source=zip_iso_path,
        xefu_name="xefu2021a.xex",
        create_subfolder=True,
    )
    out21 = Path(str(res_2021["output_path"]))
    assert (out21 / "default.xex").is_file()
    assert (out21 / "hddx" / "Compatibility" / "xefu2021a.xex").is_file()
    assert (out21 / "hddx" / "Compatibility" / "xefutitle.xex").is_file()
    assert (out21 / "game" / "default.xbe").read_bytes() == xbe_bytes
    assert (out21 / "game" / "Data" / "test.bin").read_bytes() == b"SIMPSONS_ASSET_DATA_1234"
    ini_21 = (out21 / "xefu_usb.ini").read_text(encoding="utf-8")
    assert "xefu=xefu2021a.xex" in ini_21 and "xefutitle=xefutitle.xex" in ini_21

    res_7b = build_usb_package.build_package(
        xefu_source=compat,
        output_dir=work / "out_7b",
        launcher_path=launcher,
        game_source=redump_path,
        xefu_name="xefu7b.xex",
        create_subfolder=False,
        skip_logo=True,
        net_log_target="192.168.1.50 7370",
    )
    out7b = Path(str(res_7b["output_path"]))
    assert (out7b / "hddx" / "Compatibility" / "xefutitle7b.xex").is_file()
    assert (out7b / "net_log.txt").read_text(encoding="utf-8").strip() == "192.168.1.50 7370"
    assert "skip_logo=1" in (out7b / "xefu_usb.ini").read_text(encoding="utf-8")
    print("[PASS] XBE + XISO + Redump ISO + ZIP + ZIP-ISO + xefu2021a/xefu7b packaging round-trip")


def test_gui_smoke() -> None:
    sys.path.insert(0, str(ROOT / "gui"))
    import app as gui_app  # noqa: E402

    orig_settings_path = gui_app.SETTINGS_PATH
    gui_app.SETTINGS_PATH = ROOT / "build" / "test_out" / "test_settings.json"
    try:
        win = gui_app.XefuUsbApp()
        win._set_language("en")
        win.update_idletasks()
        assert win.build_btn.cget("text") == "Build Xbox 360 Package"
        win._set_language("es")
        win.update_idletasks()
        assert win.build_btn.cget("text") == "Armar paquete para Xbox 360"
        win.destroy()
    finally:
        gui_app.SETTINGS_PATH = orig_settings_path
    print("[PASS] CustomTkinter bilingual (EN/ES) GUI instantiation smoke test")


if __name__ == "__main__":
    test_all_xefu_variants()
    test_aurora_customization()
    test_formats_and_packager()
    test_gui_smoke()
    print("ALL TESTS PASSED")
