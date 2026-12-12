#!/usr/bin/env python3
"""Comprehensive automated tests for multi-XeFu patcher, XEX2 customization, XDVDFS/ZIP loader, packager, and GUI."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_usb_package  # noqa: E402
import compat_db  # noqa: E402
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
        assert len(sites) >= 50, f"{prof.filename}: expected trampoline sites, got {len(sites)}"

        # Trampoline must request freeboot SET_PROT_ON (syscall 0, r3='rbtr', r4=3) before anything else
        tramp = [new_w for _, _, new_w, desc in sites if desc.startswith("tramp:")]
        assert tramp[3:8] == [0x3C607262, 0x60637472, 0x38800003, 0x38000000, 0x44000002], (
            f"{prof.filename}: memory-protection syscall missing from trampoline"
        )

        # Decode every lis+addi target inside the emitted trampoline to verify LaunchData & \??\ links
        lis_hi: dict[int, int] = {}
        decoded_vas: list[int] = []
        for va, _, new_w, desc in sites:
            if not desc.startswith("tramp:"):
                continue
            op = (new_w >> 26) & 0x3F
            rd = (new_w >> 21) & 31
            ra = (new_w >> 16) & 31
            simm = new_w & 0xFFFF
            if simm >= 0x8000:
                simm -= 0x10000
            if op == 15 and ra == 0:
                lis_hi[rd] = (simm << 16) & 0xFFFFFFFF
            elif op == 14 and ra in lis_hi and rd == ra:
                decoded_vas.append((lis_hi[ra] + simm) & 0xFFFFFFFF)
        assert len(decoded_vas) == 6, f"{prof.filename}: expected 6 address loads in trampoline, got {len(decoded_vas)}"
        # Slots: target_X, link_X, target_Y, link_Y, target_cache, link_cache
        assert decoded_vas[2] - decoded_vas[0] == 0x90 and decoded_vas[4] - decoded_vas[2] == 0x90
        for link_va, expected_b in zip(
            (decoded_vas[1], decoded_vas[3], decoded_vas[5]),
            (b"\\??\\X:\x00", b"\\??\\Y:\x00", b"\\??\\cache:\x00"),
        ):
            off = link_va - xex.base_address
            assert orig_img[off : off + len(expected_b)] == expected_b

        _, patched_img, out_xex = patch_xefu.apply_patches(raw, force_mount_d=False)
        out_path = out_dir / prof.filename
        out_path.write_bytes(out_xex)

        repacked_info = xex_lib.verify_xex(out_xex, expected_image=patched_img)
        assert repacked_info["compression"] == xex_lib.COMPRESSION_BASIC
        assert repacked_info["encryption"] == xex_lib.ENCRYPTION_NONE

        # Verify every optional header (except FileFormatInfo) matches original byte-for-byte
        orig_spans = {k: blob for _, _, k, blob in xex_lib.extract_optional_header_spans(xex)}
        rep_xex = xex_lib.XexImage(out_xex)
        rep_spans = {k: blob for _, _, k, blob in xex_lib.extract_optional_header_spans(rep_xex)}
        assert set(orig_spans.keys()) == set(rep_spans.keys()), f"{prof.filename}: optional header keys changed"
        for k, orig_blob in orig_spans.items():
            if k != xex_lib.HDR_FILE_FORMAT_INFO:
                assert rep_spans[k] == orig_blob, f"{prof.filename}: optional header 0x{k:08X} corrupted"
        if xex_lib.HDR_RESOURCE_INFO in orig_spans and b"xb1krnl\x00" in orig_spans[xex_lib.HDR_RESOURCE_INFO]:
            assert b"xb1krnl\x00" in rep_spans[xex_lib.HDR_RESOURCE_INFO], f"{prof.filename}: missing xb1krnl resource"

        diffs = {i for i in range(len(orig_img)) if orig_img[i] != patched_img[i]}
        expected_offsets = {va - 0x82000000 + b for va, _, _, _ in sites for b in range(4)}
        assert diffs.issubset(expected_offsets), f"{prof.filename}: unexpected bytes modified"
        for va, _, new_w, _ in sites:
            assert struct.unpack_from(">I", patched_img, va - 0x82000000)[0] == new_w, (
                f"{prof.filename}: word mismatch at 0x{va:08X}"
            )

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


def test_boot_logo() -> None:
    raw = (ROOT / "Hacked_Xefu_Pack" / "Compatibility" / "xbox.xex").read_bytes()
    out = patch_xefu.patch_boot_logo(raw)
    xex_lib.verify_xex(out)
    orig, new = xex_lib.XexImage(raw), xex_lib.XexImage(out)
    # The "splash" PNG is found through the resource header, so it must survive the repack
    spans = [
        {k: b for _, _, k, b in xex_lib.extract_optional_header_spans(x)}[xex_lib.HDR_RESOURCE_INFO] for x in (orig, new)
    ]
    assert spans[0] == spans[1] and b"splash" in spans[0]
    changed = {va for va, *_ in patch_xefu.discover_boot_logo_sites(orig, orig.decompress_image())}
    a, b = orig.decompress_image(), new.decompress_image()
    assert {0x82000000 + (i & ~3) for i in range(len(a)) if a[i] != b[i]} <= changed
    # Every bundled XeFu name fits its LaunchData slot (launcher/main.c falls back to no logo otherwise)
    for prof in patch_xefu.XEFU_PROFILES:
        assert len("X:\\" + prof.filename) + 1 <= patch_xefu.LD_X_TARGET - patch_xefu.LD_XEFU_PATH
    for bad in (out, (ROOT / "assets" / "default.xex").read_bytes()):
        try:
            patch_xefu.patch_boot_logo(bad)
        except ValueError:
            continue
        raise AssertionError("patch_boot_logo accepted an unsupported XEX")
    print("[PASS] xbox.xex: boot-logo stage patched, splash kept, re-patch refused")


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
    assert "show_logo=1" in ini_21 and "hide_signout=1" in ini_21

    res_7b = build_usb_package.build_package(
        xefu_source=compat,
        output_dir=work / "out_7b",
        launcher_path=launcher,
        game_source=redump_path,
        xefu_name="xefu7b.xex",
        create_subfolder=False,
        show_logo=False,
        hide_signout=False,
        net_log_target="192.168.1.50 7370",
    )
    out7b = Path(str(res_7b["output_path"]))
    assert (out7b / "hddx" / "Compatibility" / "xefutitle7b.xex").is_file()
    assert (out7b / "net_log.txt").read_text(encoding="utf-8").strip() == "192.168.1.50 7370"
    ini_7b = (out7b / "xefu_usb.ini").read_text(encoding="utf-8")
    assert "show_logo=0" in ini_7b and "hide_signout=0" in ini_7b
    # The logo stage ships even when disabled, so it can be enabled later from the .ini
    assert (out7b / "hddx" / "Compatibility" / patch_xefu.BOOT_LOGO_FILENAME).is_file()

    # 6. Older self-contained XeFu (xefu.xex -> xefutitle=none) and xefu5.xex (xefutitle5.xex)
    res_xefu1 = build_usb_package.build_package(
        xefu_source=compat,
        output_dir=work / "out_xefu1",
        launcher_path=launcher,
        game_source=xiso_path,
        xefu_name="xefu.xex",
        create_subfolder=False,
    )
    out1 = Path(str(res_xefu1["output_path"]))
    assert (out1 / "hddx" / "Compatibility" / "xefu.xex").is_file()
    assert not list((out1 / "hddx" / "Compatibility").glob("xefutitle*.xex"))
    assert "xefutitle=none" in (out1 / "xefu_usb.ini").read_text(encoding="utf-8")

    res_xefu5 = build_usb_package.build_package(
        xefu_source=compat,
        output_dir=work / "out_xefu5",
        launcher_path=launcher,
        game_source=xiso_path,
        xefu_name="xefu5.xex",
        create_subfolder=False,
    )
    out5 = Path(str(res_xefu5["output_path"]))
    assert (out5 / "hddx" / "Compatibility" / "xefu5.xex").is_file()
    assert (out5 / "hddx" / "Compatibility" / "xefutitle5.xex").is_file()
    # 7. .7z: solid with wrapper folder, non-solid, and wrapping an .xiso
    import py7zr

    big = b"\x5a" * (3 * 1024 * 1024)
    z7_files = work / "shar_files.7z"
    with py7zr.SevenZipFile(z7_files, "w") as zf:
        zf.writestr(b"readme", "readme.txt")
        zf.writestr(big, "SHAR_PC/Data/a_first.bin")
        zf.writestr(b"", "SHAR_PC/Data/empty.bin")
        zf.writestr(xbe_bytes, "SHAR_PC/default.xbe")
    info_7z = game_loader.inspect_game_source(z7_files)
    assert info_7z.format_kind == "7z_files" and info_7z.strip_prefix == "SHAR_PC"
    assert info_7z.xbe_info and info_7z.xbe_info.title_id_hex == "56550010"
    assert info_7z.file_count == 3
    progress: list = []
    out_7z = work / "out_7z_files"
    game_loader.extract_game_source(z7_files, out_7z, progress_cb=lambda d, t, _l: progress.append((d, t)))
    assert (out_7z / "default.xbe").read_bytes() == xbe_bytes
    assert (out_7z / "Data" / "a_first.bin").read_bytes() == big
    assert (out_7z / "Data" / "empty.bin").read_bytes() == b""
    assert not (out_7z / "readme.txt").exists()
    assert progress[-1] == (info_7z.total_bytes, info_7z.total_bytes)

    cancelled = threading.Event()
    cancelled.set()
    try:
        game_loader.extract_game_source(z7_files, work / "out_7z_cancel", cancel_event=cancelled)
        raise AssertionError("cancel was ignored")
    except game_loader.CancelledError:
        pass

    z7_iso = work / "shar_wrapped_iso.7z"
    with py7zr.SevenZipFile(z7_iso, "w") as zf:
        zf.write(xiso_path, "shar.xiso")
    assert game_loader.inspect_game_source(z7_iso).format_kind == "7z_iso"
    _, iso_xbe = game_loader.extract_game_source(z7_iso, work / "out_7z_iso")
    assert iso_xbe and iso_xbe.title_id_hex == "56550010"
    assert (work / "out_7z_iso" / "Data" / "test.bin").read_bytes() == b"SIMPSONS_ASSET_DATA_1234"

    z7_pw = work / "password.7z"
    with py7zr.SevenZipFile(z7_pw, "w", password="test") as zf:
        zf.writestr(xbe_bytes, "default.xbe")
    z7_bad = work / "broken.7z"
    z7_bad.write_bytes(z7_files.read_bytes()[:200])
    for bad, expected in ((z7_pw, "contraseña"), (z7_bad, "dañado")):
        try:
            game_loader.inspect_game_source(bad)
            raise AssertionError(f"{bad.name} should be rejected")
        except ValueError as exc:
            assert expected in str(exc), exc

    # XeFu pack as .7z
    z7_pack = work / "pack.7z"
    with py7zr.SevenZipFile(z7_pack, "w") as zf:
        for name in ("config_loader_xefu7.xex", "xefutitle7.xex"):
            zf.write(compat / name, f"Compatibility/{name}")
        zf.writestr(b"cfg", "Compatibility/Configs/56550010.bin")
    assert build_usb_package.list_available_xefu(z7_pack)["config_loader_xefu7.xex"]
    assert game_loader.find_matching_configs(z7_pack, "56550010") == ["56550010.bin"]
    print("[PASS] .7z games (files, nested ISO), cancel, password/corrupt errors, .7z XeFu pack")

    print("[PASS] XBE + XISO + Redump ISO + ZIP + ZIP-ISO + xefu1/5/7b/2021a packaging round-trip")


def _write_synthetic_compat_data(data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    entries = [
        {
            "Name": "The Simpsons: Hit & Run",
            "1": "untested",
            "1_1": "untested",
            "2": "untested",
            "3": "untested",
            "5": "untested",
            "6": "untested",
            "7": "Officially supported",
            "7b": "in-game",
            "19": "playable",
            "21a": "unplayable",
            "21b": "untested",
            "21c": "playable",
            "Tested By": "TesterA",
            "Known Issues": "Minor shadow glitch in 480p.",
        },
        {
            "Name": "Kung Fu Chaos",
            "1": "untested",
            "1_1": "untested",
            "2": "untested",
            "3": "untested",
            "5": "untested",
            "6": "playable",
            "7": "unplayable",
            "7b": "untested",
            "19": "playable",
            "21a": "playable",
            "21b": "playable",
            "21c": "playable",
            "Tested By": "TesterB",
            "Known Issues": "Fixed on 2019/2021 builds.",
        },
        {
            "Name": "Broken Title",
            "1": "unplayable",
            "1_1": "untested",
            "2": "untested",
            "3": "untested",
            "5": "untested",
            "6": "untested",
            "7": "Menus",
            "7b": "untested",
            "19": "untested",
            "21a": "untested",
            "21b": "untested",
            "21c": "unplayable",
            "Tested By": "TesterC",
            "Known Issues": "Freezes after press start.",
        },
    ]
    (data_dir / "consolemods_compat.json").write_text(json.dumps(entries), encoding="utf-8")
    mobcat = [
        {
            "Title_ID": "56550010",
            "Full_Name": "The Simpsons: Hit & Run",
            "Title_Name": "Simpsons Hit & Run",
            "AKA": "",
            "Region": "(1) USA",
        }
    ]
    (data_dir / "mobcat_titleids.json").write_text(json.dumps(mobcat), encoding="utf-8")
    return data_dir


def test_compat_db() -> None:
    work = ROOT / "build" / "test_out" / "compat"
    if work.exists():
        shutil.rmtree(work)
    _write_synthetic_compat_data(work)

    db = compat_db.CompatDatabase(work)
    assert db.load_from_cache()
    assert len(db.entries) == 3

    # Match via MobCat Title ID
    m = db.match_game(title_id_hex="56550010", xbe_title="Unknown Name", source_name="game.iso")
    assert m.entry is not None and m.entry.name == "The Simpsons: Hit & Run"
    assert m.method == "title_id" and m.confidence >= 0.98

    rec = db.recommend_xefu(m.entry, available_xefu=None, has_community_config=True)
    assert rec.recommended_filename == "config_loader_xefu7.xex"
    assert rec.overall_status == "official"
    assert any(fn == "xefu2021c.xex" and st == "playable" for fn, st, _ in rec.alternatives)

    # Recommendation switches away from unplayable XeFu 7 to xefu2021c when 7 is unplayable
    m2 = db.match_game(xbe_title="Kung Fu Chaos")
    assert m2.entry is not None
    rec2 = db.recommend_xefu(m2.entry)
    assert rec2.recommended_filename == "xefu2021c.xex"
    assert rec2.recommended_status == "playable"

    # Search & filter
    assert len(db.search(query="simpsons")) == 1
    assert len(db.search(status_filter="menus")) == 1

    # HTML importer
    sample_html = """
    <table class="wikitable">
      <tr><th>Name</th><th>1</th><th>5</th><th>7</th><th>21c</th><th>Tested By</th><th>Known Issues</th></tr>
      <tr><td>Halo 2</td><td style="background:#2563eb">Official</td><td>untested</td><td>Officially supported</td><td>playable</td><td>User1</td><td>None</td></tr>
      <tr><td>Jet Set Radio Future</td><td>untested</td><td style="background:#00ff00"></td><td>in-game</td><td>unplayable</td><td>User2</td><td>Slowdown in 99th Street</td></tr>
    </table>
    """
    html_file = work / "wiki.html"
    html_file.write_text(sample_html, encoding="utf-8")
    imported = db.import_consolemods_html(html_file)
    assert imported == 2
    halo = db.match_game(xbe_title="Halo 2")
    assert halo.entry is not None and halo.entry.status_for_profile("xefu.xex") == "official"
    jsrf = db.match_game(xbe_title="Jet Set Radio Future")
    assert jsrf.entry is not None and jsrf.entry.status_for_profile("xefu5.xex") == "playable"
    print("[PASS] compat_db matching, Title ID lookup, recommender, HTML importer, and search")


def test_gui_smoke() -> None:
    sys.path.insert(0, str(ROOT / "gui"))
    import app as gui_app  # noqa: E402

    compat_dir = _write_synthetic_compat_data(ROOT / "build" / "test_out" / "gui_compat")
    orig_settings_path = gui_app.SETTINGS_PATH
    gui_app.SETTINGS_PATH = ROOT / "build" / "test_out" / "test_settings.json"
    try:
        win = gui_app.XefuUsbApp(compat_data_dir=compat_dir, auto_sync_db=False)
        win._set_language("en")
        win.update_idletasks()
        assert win.build_btn.cget("text") == "Build Xbox 360 Package"
        assert len(patch_xefu.XEFU_PROFILES) == 13

        # Load synthetic Simpsons XISO and verify compatibility indicator + auto recommendation
        xiso_path = ROOT / "build" / "test_out" / "formats" / "shar.xiso"
        win._set_and_inspect_game(xiso_path)
        win.update_idletasks()
        assert win.current_compat_match is not None and win.current_compat_match.entry is not None
        assert win.selected_xefu_filename == "config_loader_xefu7.xex"
        assert "Officially Supported" in win.compat_pill.cget("text")

        # .7z is inspected in a background thread; titles must not leak from the previous game
        formats = ROOT / "build" / "test_out" / "formats"
        for name, title in (("shar_files.7z", "The Simpsons Hit & Run"), ("shar_wrapped_iso.7z", "shar_wrapped_iso")):
            win._set_and_inspect_game(formats / name)
            assert win.game_inspecting and win.build_btn.cget("state") == "disabled"
            deadline = time.time() + 20
            while win.game_inspecting and time.time() < deadline:
                win.update()
                time.sleep(0.01)
            assert win.current_game_error is None and win.build_btn.cget("state") == "normal"
            assert win.aurora_title_var.get() == title
        win._set_and_inspect_game(xiso_path)

        # Open Details & Browser dialogs briefly
        details = win._open_compat_details()
        details.update_idletasks()
        details.destroy()

        browser = win._open_compat_browser(initial_query="Simpsons")
        browser.update_idletasks()
        assert len(browser._filtered) == 1
        browser.destroy()

        win._set_language("es")
        win.update_idletasks()
        assert win.build_btn.cget("text") == "Armar paquete para Xbox 360"
        assert "Soporte oficial" in win.compat_pill.cget("text")
        win.destroy()
    finally:
        gui_app.SETTINGS_PATH = orig_settings_path
    print("[PASS] CustomTkinter bilingual (EN/ES) GUI + compatibility indicator & modals smoke test")


if __name__ == "__main__":
    test_all_xefu_variants()
    test_boot_logo()
    test_aurora_customization()
    test_formats_and_packager()
    test_compat_db()
    test_gui_smoke()
    print("ALL TESTS PASSED")
