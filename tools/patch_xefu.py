#!/usr/bin/env python3
"""Patch XeFu executables (xefu7, config_loader_xefu7, xefu7b, xefu2019, xefu2021a/b/c) for USB execution."""

from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xex_lib


@dataclass(frozen=True)
class XefuProfile:
    filename: str
    label: str
    description: str
    label_en: str
    description_en: str
    source_xefutitle: str
    dest_xefutitle: str
    supports_configs: bool = False

    def get_label(self, lang: str = "en") -> str:
        return self.label if lang == "es" else self.label_en

    def get_description(self, lang: str = "en") -> str:
        return self.description if lang == "es" else self.description_en


XEFU_PROFILES: List[XefuProfile] = [
    XefuProfile(
        filename="config_loader_xefu7.xex",
        label="config_loader_xefu7.xex (Recomendado)",
        description="XeFu 7 con carga de Configs\\*.bin de la comunidad (mejor compatibilidad).",
        label_en="config_loader_xefu7.xex (Recommended)",
        description_en="XeFu 7 with community Configs\\*.bin loader (best compatibility).",
        source_xefutitle="xefutitle7.xex",
        dest_xefutitle="xefutitle7.xex",
        supports_configs=True,
    ),
    XefuProfile(
        filename="xefu7.xex",
        label="xefu7.xex (2007 estándar)",
        description="XeFu 7 clásico de Xbox 360.",
        label_en="xefu7.xex (2007 standard)",
        description_en="Classic Xbox 360 XeFu 7 build.",
        source_xefutitle="xefutitle7.xex",
        dest_xefutitle="xefutitle7.xex",
    ),
    XefuProfile(
        filename="xefu7b.xex",
        label="xefu7b.xex (Variante 7b)",
        description="Variante 7b para títulos específicos de 2007.",
        label_en="xefu7b.xex (7b variant)",
        description_en="7b variant for specific 2007 titles.",
        source_xefutitle="xefutitle7b.xex",
        dest_xefutitle="xefutitle7b.xex",
    ),
    XefuProfile(
        filename="xefu2019.xex",
        label="xefu2019.xex (Xbox One 2019)",
        description="Build de Xbox One (2019); requiere xefutitle2019.xex -> xefutitle.xex.",
        label_en="xefu2019.xex (Xbox One 2019)",
        description_en="Xbox One (2019) build; uses xefutitle2019.xex -> xefutitle.xex.",
        source_xefutitle="xefutitle2019.xex",
        dest_xefutitle="xefutitle.xex",
    ),
    XefuProfile(
        filename="xefu2021a.xex",
        label="xefu2021a.xex (Xbox One/Series 2021a)",
        description="Build de 2021 (a); útil para juegos que fallan en XeFu 7.",
        label_en="xefu2021a.xex (Xbox One/Series 2021a)",
        description_en="2021 (a) build; useful for games that fail on XeFu 7.",
        source_xefutitle="xefutitle2021.xex",
        dest_xefutitle="xefutitle.xex",
    ),
    XefuProfile(
        filename="xefu2021b.xex",
        label="xefu2021b.xex (Xbox One/Series 2021b)",
        description="Build de 2021 (b); incluye mejoras de render/audio.",
        label_en="xefu2021b.xex (Xbox One/Series 2021b)",
        description_en="2021 (b) build; includes render/audio improvements.",
        source_xefutitle="xefutitle2021.xex",
        dest_xefutitle="xefutitle.xex",
    ),
    XefuProfile(
        filename="xefu2021c.xex",
        label="xefu2021c.xex (Xbox One/Series 2021c)",
        description="Build de 2021 (c); versión más reciente del pack.",
        label_en="xefu2021c.xex (Xbox One/Series 2021c)",
        description_en="2021 (c) build; newest compatibility build in the pack.",
        source_xefutitle="xefutitle2021.xex",
        dest_xefutitle="xefutitle.xex",
    ),
]

PROFILE_BY_NAME: Dict[str, XefuProfile] = {p.filename: p for p in XEFU_PROFILES}

# Keep CORE_PATCHES constant for backwards-compatibility / reference
CORE_PATCHES: List[Tuple[int, int, int, str]] = [
    (0x82107AE8, 0x48049E55, 0x60000000, "nop  (skip ObCreateSymbolicLink X: -> SystemPartition\\Compatibility)"),
    (0x82107B14, 0x48049E29, 0x60000000, "nop  (skip ObCreateSymbolicLink Y: -> Partition1\\Compatibility)"),
    (0x820C2870, 0x7D8802A6, 0x38600000, "li r3, 0 (stub XMountUtilityDrive: skip partition0 @ 0x800 & Cache%)"),
    (0x820C2874, 0x48002985, 0x4E800020, "blr      (return 0 from XMountUtilityDrive)"),
]


def _find_addi_refs(
    img: bytes, base: int, text_va: int, text_sz: int, target_vas: List[int]
) -> Dict[int, List[int]]:
    refs: Dict[int, List[int]] = {t: [] for t in target_vas}
    lis_val: Dict[int, Tuple[int, int]] = {}
    start = text_va - base
    for off in range(start, start + text_sz, 4):
        va = base + off
        insn = struct.unpack_from(">I", img, off)[0]
        op = (insn >> 26) & 0x3F
        if op == 15:  # addis / lis
            r_d = (insn >> 21) & 31
            r_a = (insn >> 16) & 31
            simm = insn & 0xFFFF
            if simm >= 0x8000:
                simm -= 0x10000
            if r_a == 0:
                lis_val[r_d] = (simm << 16, va)
        elif op == 14:  # addi
            r_a = (insn >> 16) & 31
            simm = insn & 0xFFFF
            if simm >= 0x8000:
                simm -= 0x10000
            if r_a in lis_val and va - lis_val[r_a][1] <= 80:
                addr = (lis_val[r_a][0] + simm) & 0xFFFFFFFF
                if addr in refs:
                    refs[addr].append(va)
    return refs


def _bl_target(va: int, word: int) -> int | None:
    if ((word >> 26) & 0x3F) != 18 or (word & 1) == 0:
        return None
    li = word & 0x03FFFFFC
    if li & 0x02000000:
        li -= 0x04000000
    return (va + li) & 0xFFFFFFFF


def discover_patch_sites(
    xex: xex_lib.XexImage, img: bytes, force_mount_d: bool = False
) -> List[Tuple[int, int, int, str]]:
    """Dynamically locate and verify all XeFu patch sites by PPC instruction & import signatures."""
    base = xex.base_address
    if base != 0x82000000:
        raise ValueError(f"Unsupported base address 0x{base:08X} (expected 0x82000000)")

    secs = {s["name"]: s for s in xex.parse_pe_sections(img)}
    if ".text" not in secs:
        raise ValueError("Missing .text section in decompressed image")
    tsec = secs[".text"]

    imps = xex.parse_imports(img)
    ob_thunks = [va for va, kind, ord_num in imps.get("xboxkrnl.exe", []) if ord_num == 0x103 and kind == 1]
    if not ob_thunks:
        raise ValueError("Binary does not import ObCreateSymbolicLink thunk (not a supported XeFu)")
    ob_link_va = ob_thunks[0]

    off_sys = img.find(b"\\Device\\Harddisk0\\SystemPartition\\Compatibility\x00")
    off_p1 = img.find(b"\\Device\\Harddisk0\\Partition1\\Compatibility\x00")
    off_p0 = img.find(b"\\Device\\Harddisk0\\partition0\x00")
    off_d = img.find(b"\\??\\d:\x00")
    if min(off_sys, off_p1, off_p0, off_d) < 0:
        raise ValueError("Missing expected Compatibility/partition0/d: strings (not a supported XeFu)")

    s_sys = base + off_sys
    s_p1 = base + off_p1
    s_p0 = base + off_p0
    p0_ptr_off = img.find(struct.pack(">I", s_p0))
    if p0_ptr_off < 4:
        raise ValueError("Could not locate ANSI_STRING struct for partition0")
    p0_ansi = base + p0_ptr_off - 4
    s_d = base + off_d

    refs = _find_addi_refs(img, base, tsec["va"], tsec["vsize"], [s_sys, s_p1, p0_ansi, s_d])
    if len(refs[s_sys]) != 1 or len(refs[s_p1]) != 1 or len(refs[p0_ansi]) < 2 or not refs[s_d]:
        raise ValueError(
            f"Unexpected reference counts (sys={len(refs[s_sys])}, p1={len(refs[s_p1])}, "
            f"p0={len(refs[p0_ansi])}, d={len(refs[s_d])})"
        )

    def read_u32(va: int) -> int:
        return struct.unpack_from(">I", img, va - base)[0]

    x_bl = refs[s_sys][0] + 0x10
    y_bl = refs[s_p1][0] + 0x10
    x_word = read_u32(x_bl)
    y_word = read_u32(y_bl)

    if _bl_target(x_bl, x_word) != ob_link_va:
        raise ValueError(
            f"Instruction at 0x{x_bl:08X} (0x{x_word:08X}) is not a call to ObCreateSymbolicLink "
            "(already patched or unsupported XeFu)"
        )
    if _bl_target(y_bl, y_word) != ob_link_va:
        raise ValueError(
            f"Instruction at 0x{y_bl:08X} (0x{y_word:08X}) is not a call to ObCreateSymbolicLink "
            "(already patched or unsupported XeFu)"
        )

    # Locate XMountUtilityDrive prologue (mflr r12; bl __savegprlr_*) before the 2nd partition0 reference
    p0_ref2 = refs[p0_ansi][1]
    xmud = None
    for probe in range(p0_ref2, p0_ref2 - 0x140, -4):
        w0 = read_u32(probe)
        w1 = read_u32(probe + 4)
        if w0 == 0x7D8802A6 and _bl_target(probe + 4, w1) is not None:
            xmud = probe
            xmud_w0, xmud_w1 = w0, w1
            break
    if xmud is None:
        raise ValueError(
            f"Could not locate unpatched XMountUtilityDrive prologue before 0x{p0_ref2:08X} "
            "(already patched or unsupported XeFu)"
        )

    patches: List[Tuple[int, int, int, str]] = [
        (x_bl, x_word, 0x60000000, "nop  (skip ObCreateSymbolicLink X: -> SystemPartition\\Compatibility)"),
        (y_bl, y_word, 0x60000000, "nop  (skip ObCreateSymbolicLink Y: -> Partition1\\Compatibility)"),
        (xmud, xmud_w0, 0x38600000, "li r3, 0 (stub XMountUtilityDrive: skip partition0 @ 0x800 & Cache%)"),
        (xmud + 4, xmud_w1, 0x4E800020, "blr      (return 0 from XMountUtilityDrive)"),
    ]

    if force_mount_d:
        d_beq = refs[s_d][0] - 0x0C
        d_word = read_u32(d_beq)
        if d_word != 0x419A006C:
            raise ValueError(
                f"Expected beq cr6,+0x6C (0x419A006C) at 0x{d_beq:08X}, found 0x{d_word:08X}"
            )
        patches.append((d_beq, d_word, 0x60000000, "nop  (force ObCreateSymbolicLink \\??\\d: from g_XbePath dir)"))

    return patches


def apply_patches(raw_xex: bytes, force_mount_d: bool = False) -> Tuple[bytes, bytes, bytes]:
    """Validate original XeFu XEX2, patch instruction words, and repack as Basic-compressed XEX2.

    Returns (orig_image, patched_image, patched_xex_bytes).
    """
    xex = xex_lib.XexImage(raw_xex)
    orig_image = xex.decompress_image()
    patches = discover_patch_sites(xex, orig_image, force_mount_d=force_mount_d)

    patched = bytearray(orig_image)
    for va, _, new_word, _ in patches:
        off = va - xex.base_address
        struct.pack_into(">I", patched, off, new_word)

    patched_image = bytes(patched)
    out_xex = xex_lib.repack_basic_xex(raw_xex, patched_image)
    xex_lib.verify_xex(out_xex, expected_image=patched_image)
    return orig_image, patched_image, out_xex


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_xex", type=Path, help="Path to original XeFu .xex")
    parser.add_argument("output_xex", type=Path, nargs="?", help="Output path for patched .xex")
    parser.add_argument(
        "--force-mount-d",
        action="store_true",
        help="Also nop the xefutitle flag branch so XeFu always re-links \\??\\d:",
    )
    parser.add_argument("--verify-only", action="store_true", help="Only verify input XEX2 integrity and patch sites")
    args = parser.parse_args()

    raw = args.input_xex.read_bytes()
    info = xex_lib.verify_xex(raw)
    print(f"[verify] {args.input_xex}: OK (image=0x{info['image_size']:X}, pages={info['page_count']})")

    if args.verify_only:
        xex = xex_lib.XexImage(raw)
        img = xex.decompress_image()
        sites = discover_patch_sites(xex, img, force_mount_d=args.force_mount_d)
        for va, orig, new_w, desc in sites:
            print(f"  0x{va:08X}: 0x{orig:08X} -> 0x{new_w:08X} [MATCH] - {desc}")
        return 0

    if args.output_xex is None:
        parser.error("output_xex is required unless --verify-only is set")

    _, _, out_xex = apply_patches(raw, force_mount_d=args.force_mount_d)
    args.output_xex.parent.mkdir(parents=True, exist_ok=True)
    args.output_xex.write_bytes(out_xex)
    print(f"[patched] Wrote {args.output_xex} ({len(out_xex)} bytes, SHA-1 chains verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
