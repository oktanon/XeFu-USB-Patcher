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
    compat_key: str = ""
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
        compat_key="7",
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
        compat_key="7",
    ),
    XefuProfile(
        filename="xefu7b.xex",
        label="xefu7b.xex (Variante 7b)",
        description="Variante 7b para títulos específicos de 2007.",
        label_en="xefu7b.xex (7b variant)",
        description_en="7b variant for specific 2007 titles.",
        source_xefutitle="xefutitle7b.xex",
        dest_xefutitle="xefutitle7b.xex",
        compat_key="7b",
    ),
    XefuProfile(
        filename="xefu2021c.xex",
        label="xefu2021c.xex (Xbox One/Series 2021c)",
        description="Build de 2021 (c); versión más reciente del pack.",
        label_en="xefu2021c.xex (Xbox One/Series 2021c)",
        description_en="2021 (c) build; newest compatibility build in the pack.",
        source_xefutitle="xefutitle2021.xex",
        dest_xefutitle="xefutitle.xex",
        compat_key="21c",
    ),
    XefuProfile(
        filename="xefu2021b.xex",
        label="xefu2021b.xex (Xbox One/Series 2021b)",
        description="Build de 2021 (b); incluye mejoras de render/audio.",
        label_en="xefu2021b.xex (Xbox One/Series 2021b)",
        description_en="2021 (b) build; includes render/audio improvements.",
        source_xefutitle="xefutitle2021.xex",
        dest_xefutitle="xefutitle.xex",
        compat_key="21b",
    ),
    XefuProfile(
        filename="xefu2021a.xex",
        label="xefu2021a.xex (Xbox One/Series 2021a)",
        description="Build de 2021 (a); útil para juegos que fallan en XeFu 7.",
        label_en="xefu2021a.xex (Xbox One/Series 2021a)",
        description_en="2021 (a) build; useful for games that fail on XeFu 7.",
        source_xefutitle="xefutitle2021.xex",
        dest_xefutitle="xefutitle.xex",
        compat_key="21a",
    ),
    XefuProfile(
        filename="xefu2019.xex",
        label="xefu2019.xex (Xbox One 2019)",
        description="Build de Xbox One (2019); requiere xefutitle2019.xex -> xefutitle.xex.",
        label_en="xefu2019.xex (Xbox One 2019)",
        description_en="Xbox One (2019) build; uses xefutitle2019.xex -> xefutitle.xex.",
        source_xefutitle="xefutitle2019.xex",
        dest_xefutitle="xefutitle.xex",
        compat_key="19",
    ),
    XefuProfile(
        filename="xefu6.xex",
        label="xefu6.xex (XeFu 6 — 2006)",
        description="Build de finales de 2006; útil para títulos antiguos sin soporte posterior.",
        label_en="xefu6.xex (XeFu 6 — 2006)",
        description_en="Late-2006 build; useful for older titles broken in later builds.",
        source_xefutitle="xefutitle6.xex",
        dest_xefutitle="xefutitle6.xex",
        compat_key="6",
    ),
    XefuProfile(
        filename="xefu5.xex",
        label="xefu5.xex (XeFu 5 — 2006)",
        description="Build de mediados de 2006 con xefutitle5.xex.",
        label_en="xefu5.xex (XeFu 5 — 2006)",
        description_en="Mid-2006 build paired with xefutitle5.xex.",
        source_xefutitle="xefutitle5.xex",
        dest_xefutitle="xefutitle5.xex",
        compat_key="5",
    ),
    XefuProfile(
        filename="xefu3.xex",
        label="xefu3.xex (XeFu 3 — 2006)",
        description="Build inicial de 2006 autocontenido (no usa xefutitle externo).",
        label_en="xefu3.xex (XeFu 3 — 2006)",
        description_en="Early-2006 self-contained build (no external xefutitle).",
        source_xefutitle="",
        dest_xefutitle="",
        compat_key="3",
    ),
    XefuProfile(
        filename="xefu2.xex",
        label="xefu2.xex (XeFu 2 — 2005/2006)",
        description="Build temprano autocontenido (no usa xefutitle externo).",
        label_en="xefu2.xex (XeFu 2 — 2005/2006)",
        description_en="Early self-contained build (no external xefutitle).",
        source_xefutitle="",
        dest_xefutitle="",
        compat_key="2",
    ),
    XefuProfile(
        filename="xefu1_1.xex",
        label="xefu1_1.xex (XeFu 1.1 — 2005)",
        description="Revisión 1.1 autocontenida (no usa xefutitle externo).",
        label_en="xefu1_1.xex (XeFu 1.1 — 2005)",
        description_en="Self-contained 1.1 revision (no external xefutitle).",
        source_xefutitle="",
        dest_xefutitle="",
        compat_key="1_1",
    ),
    XefuProfile(
        filename="xefu.xex",
        label="xefu.xex (XeFu 1 — Lanzamiento 2005)",
        description="Primera versión oficial de 2005, autocontenida (sin xefutitle externo).",
        label_en="xefu.xex (XeFu 1 — 2005 launch)",
        description_en="Original 2005 launch build, self-contained (no external xefutitle).",
        source_xefutitle="",
        dest_xefutitle="",
        compat_key="1",
    ),
]

PROFILE_BY_NAME: Dict[str, XefuProfile] = {p.filename: p for p in XEFU_PROFILES}
PROFILES_BY_COMPAT_KEY: Dict[str, List[XefuProfile]] = {}
for _p in XEFU_PROFILES:
    if _p.compat_key:
        PROFILES_BY_COMPAT_KEY.setdefault(_p.compat_key, []).append(_p)

# Keep CORE_PATCHES constant for backwards-compatibility / reference
CORE_PATCHES: List[Tuple[int, int, int, str]] = [
    (0x82107AE8, 0x48049E55, 0x60000000, "nop  (skip ObCreateSymbolicLink X: -> SystemPartition\\Compatibility)"),
    (0x82107B14, 0x48049E29, 0x60000000, "nop  (skip ObCreateSymbolicLink Y: -> Partition1\\Compatibility)"),
    (0x820C2870, 0x7D8802A6, 0x38600000, "li r3, 0 (stub XMountUtilityDrive: skip partition0 @ 0x800 & Cache%)"),
    (0x820C2874, 0x48002985, 0x4E800020, "blr      (return 0 from XMountUtilityDrive)"),
]


# xeBuild's hypervisor patches strip the low 3 bits (page protection) of every PTE, so XeFu's user-mode pages
# (PTE ...193, pp=11) become pp=00 = no user access and the first KeEnterUserMode fetch dies with 0xC0000005.
# DashLaunch only turns protection back on for paths under \\Device\\Harddisk0\\SystemPartition\\Compatibility
# (dll/hooks/loadPrep.c), which a USB launch never matches, so XeFu requests it itself through the same freeboot
# syscall: HvxGetVersions(0x72627472 'rbtr', 3 = SET_PROT_ON). Hypervisors without that backdoor ignore the key.
MEMPROTECT_ON_WORDS: List[Tuple[int, str]] = [
    (0x3C607262, "lis r3, 0x7262 (freeboot syscall key 'rbtr')"),
    (0x60637472, "ori r3, r3, 0x7472"),
    (0x38800003, "li r4, 3 (SET_PROT_ON)"),
    (0x38000000, "li r0, 0 (HvxGetVersions)"),
    (0x44000002, "sc (honor page protections, required by KeEnterUserMode)"),
]


# LaunchData slots shared by launcher/main.c, the patched XeFu and the patched xbox.xex (unused by stock XeFu).
LD_HIDE_SIGNOUT = 0x010  # u32: non-zero skips XeFu's profile sign-out / sign-in round trip
LD_XEFU_PATH = 0x018  # char[0x28]: "X:\\<xefu>.xex" for the patched xbox.xex to launch
LD_X_TARGET = 0x040

# Name of the patched xbox.xex inside the package. Deliberately not "xbox.xex": XeFu launches X:\xbox.xex itself to
# report errors, and an unpatched copy would re-point X:/Y: at the internal disk.
BOOT_LOGO_FILENAME = "xbox_logo.xex"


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


def _ppc_lis(rd: int, hi16: int) -> int:
    return (15 << 26) | ((rd & 31) << 21) | (hi16 & 0xFFFF)


def _ppc_addi(rd: int, ra: int, lo16: int) -> int:
    return (14 << 26) | ((rd & 31) << 21) | ((ra & 31) << 16) | (lo16 & 0xFFFF)


def _ppc_load_addr(rd: int, va: int) -> List[int]:
    lo = va & 0xFFFF
    hi = ((va >> 16) + (1 if (lo & 0x8000) else 0)) & 0xFFFF
    return [_ppc_lis(rd, hi), _ppc_addi(rd, rd, lo)]


def _ppc_branch(from_va: int, to_va: int, link: bool = False) -> int:
    delta = (to_va - from_va) & 0xFFFFFFFF
    if delta & 0x80000000:
        delta -= 0x100000000
    if not (-0x02000000 <= delta < 0x02000000) or (delta & 3):
        raise ValueError(f"PPC branch target out of range: 0x{from_va:08X} -> 0x{to_va:08X}")
    return (18 << 26) | (delta & 0x03FFFFFC) | (1 if link else 0)


def _ppc_beq(from_va: int, to_va: int) -> int:
    delta = to_va - from_va
    if not (-0x8000 <= delta < 0x8000) or (delta & 3):
        raise ValueError(f"PPC beq target out of range: 0x{from_va:08X} -> 0x{to_va:08X}")
    return (16 << 26) | (12 << 21) | (2 << 16) | (delta & 0xFFFC)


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
    ob_del_thunks = [va for va, kind, ord_num in imps.get("xboxkrnl.exe", []) if ord_num == 0x104 and kind == 1]
    rtl_init_thunks = [va for va, kind, ord_num in imps.get("xboxkrnl.exe", []) if ord_num == 0x12C and kind == 1]
    get_ld_thunks = [va for va, kind, ord_num in imps.get("xam.xex", []) if ord_num == 0x1A8 and kind == 1]
    logon_thunks = [va for va, kind, ord_num in imps.get("xam.xex", []) if ord_num == 0x20B and kind == 1]
    if not logon_thunks:
        raise ValueError("Binary missing required XamUserLogon import")
    logon_va = logon_thunks[0]
    if not ob_thunks or not ob_del_thunks or not rtl_init_thunks or not get_ld_thunks:
        raise ValueError("Binary missing required ObCreateSymbolicLink/ObDeleteSymbolicLink/RtlInitAnsiString/GetLaunchData imports")
    ob_link_va = ob_thunks[0]
    ob_del_va = ob_del_thunks[0]
    rtl_init_va = rtl_init_thunks[0]
    get_ld_va = get_ld_thunks[0]

    off_sys = img.find(b"\\Device\\Harddisk0\\SystemPartition\\Compatibility\x00")
    off_p1 = img.find(b"\\Device\\Harddisk0\\Partition1\\Compatibility\x00")
    off_p0 = img.find(b"\\Device\\Harddisk0\\partition0\x00")
    off_d = img.find(b"\\??\\d:\x00")
    off_link_x = img.find(b"\\??\\X:\x00")
    off_link_y = img.find(b"\\??\\Y:\x00")
    off_link_c = img.find(b"\\??\\cache:\x00")
    if min(off_sys, off_p1, off_p0, off_d, off_link_x, off_link_y, off_link_c) < 0:
        raise ValueError("Missing expected Compatibility/partition0/d:/X:/Y:/cache: strings (not a supported XeFu)")

    s_sys = base + off_sys
    s_p1 = base + off_p1
    s_p0 = base + off_p0
    p0_ptr_off = img.find(struct.pack(">I", s_p0))
    if p0_ptr_off < 4:
        raise ValueError("Could not locate ANSI_STRING struct for partition0")
    p0_ansi = base + p0_ptr_off - 4
    s_d = base + off_d
    s_link_x = base + off_link_x
    s_link_y = base + off_link_y
    s_link_c = base + off_link_c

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

    # Locate LaunchData static buffer passed to XamLoaderGetLaunchData (xam.xex!0x1A8) just before \??\d: ref
    d_va = refs[s_d][0]
    ld_buf_va: int | None = None
    lis_track: Dict[int, int] = {}
    for va in range(d_va - 0x120, d_va, 4):
        w = read_u32(va)
        op = (w >> 26) & 0x3F
        if op == 15 and ((w >> 16) & 31) == 0:
            simm = w & 0xFFFF
            if simm >= 0x8000:
                simm -= 0x10000
            lis_track[(w >> 21) & 31] = (simm << 16) & 0xFFFFFFFF
        elif op == 14:
            ra = (w >> 16) & 31
            simm = w & 0xFFFF
            if simm >= 0x8000:
                simm -= 0x10000
            if ra in lis_track:
                lis_track[(w >> 21) & 31] = (lis_track[ra] + simm) & 0xFFFFFFFF
        elif _bl_target(va, w) == get_ld_va:
            ld_buf_va = lis_track.get(30) or lis_track.get(3)
            break
    if ld_buf_va is None:
        raise ValueError(f"Could not locate g_LaunchData buffer before 0x{d_va:08X}")

    # Locate bl right after ObCreateSymbolicLink(\??\d:, ...) to insert the USB symlink trampoline
    hook_bl_va: int | None = None
    hook_tgt_va: int | None = None
    for va in range(d_va, d_va + 0x90, 4):
        w = read_u32(va)
        if _bl_target(va, w) == ob_link_va:
            hook_bl_va = va + 4
            hook_orig = read_u32(hook_bl_va)
            hook_tgt_va = _bl_target(hook_bl_va, hook_orig)
            break
    if hook_bl_va is None or hook_tgt_va is None:
        raise ValueError(f"Could not locate post-d: branch-and-link site after 0x{d_va:08X}")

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

    # Locate XamUserLogon(zeros, 0x33) and XamUserLogon(saved_xuids, 0x31): li r5,0; li r4,flags; addi r3,r1,N; bl
    logon_sites: List[int] = []
    for flags in (0x33, 0x31):
        found = [
            va
            for va in range(tsec["va"] + 12, tsec["va"] + tsec["vsize"] - 3, 4)
            if _bl_target(va, read_u32(va)) == logon_va
            and read_u32(va - 8) == 0x38800000 | flags
            and read_u32(va - 12) == 0x38A00000
        ]
        if len(found) != 1:
            raise ValueError(f"Expected one XamUserLogon(0x{flags:X}) call, found {len(found)}")
        logon_sites.append(found[0])

    # Guard against already-patched binaries even if XMountUtilityDrive stubbed separately
    tramp_va = xmud + 8
    if _bl_target(hook_bl_va, hook_orig) == tramp_va:
        raise ValueError(f"Binary appears already patched (0x{hook_bl_va:08X} already targets trampoline)")

    patches: List[Tuple[int, int, int, str]] = [
        (x_bl, x_word, 0x60000000, "nop  (skip ObCreateSymbolicLink X: -> SystemPartition\\Compatibility)"),
        (y_bl, y_word, 0x60000000, "nop  (skip ObCreateSymbolicLink Y: -> Partition1\\Compatibility)"),
        (xmud, xmud_w0, 0x38600000, "li r3, 0 (stub XMountUtilityDrive: skip partition0 @ 0x800 & Cache%)"),
        (xmud + 4, xmud_w1, 0x4E800020, "blr      (return 0 from XMountUtilityDrive)"),
    ]

    # Build USB symlink trampoline inside dead body of XMountUtilityDrive (re-links X:, Y:, cache: from LaunchData)
    tramp_words: List[Tuple[int, str]] = [
        (0x7C0802A6, "mflr r0"),
        (0x9421FF90, "stwu r1, -0x70(r1)"),
        (0x90010068, "stw r0, 0x68(r1)"),
    ]
    tramp_words.extend(MEMPROTECT_ON_WORDS)

    link_specs = [
        ("X:", s_link_x, ld_buf_va + 0x040),
        ("Y:", s_link_y, ld_buf_va + 0x0D0),
        ("cache:", s_link_c, ld_buf_va + 0x160),
    ]
    for label, link_va, target_va in link_specs:
        for w in _ppc_load_addr(4, target_va):
            tramp_words.append((w, f"load target ptr for {label} (0x{target_va:08X})"))
        tramp_words.append((0x88040000, f"lbz r0, 0(r4) [{label} check]"))
        tramp_words.append((0x28000000, "cmplwi cr0, r0, 0"))
        beq_idx = len(tramp_words)
        tramp_words.append((0, f"beq skip_{label}"))

        tramp_words.append((0x38610058, "addi r3, r1, 0x58 (target ANSI_STRING)"))
        cur_va = tramp_va + len(tramp_words) * 4
        tramp_words.append((_ppc_branch(cur_va, rtl_init_va, link=True), "bl RtlInitAnsiString(target)"))

        for w in _ppc_load_addr(4, link_va):
            tramp_words.append((w, f"load link str {label} (0x{link_va:08X})"))
        tramp_words.append((0x38610050, "addi r3, r1, 0x50 (link ANSI_STRING)"))
        cur_va = tramp_va + len(tramp_words) * 4
        tramp_words.append((_ppc_branch(cur_va, rtl_init_va, link=True), "bl RtlInitAnsiString(link)"))

        tramp_words.append((0x38610050, "addi r3, r1, 0x50"))
        cur_va = tramp_va + len(tramp_words) * 4
        tramp_words.append((_ppc_branch(cur_va, ob_del_va, link=True), f"bl ObDeleteSymbolicLink({label})"))

        tramp_words.append((0x38610050, "addi r3, r1, 0x50"))
        tramp_words.append((0x38810058, "addi r4, r1, 0x58"))
        cur_va = tramp_va + len(tramp_words) * 4
        tramp_words.append((_ppc_branch(cur_va, ob_link_va, link=True), f"bl ObCreateSymbolicLink({label})"))

        skip_va = tramp_va + len(tramp_words) * 4
        beq_va = tramp_va + beq_idx * 4
        tramp_words[beq_idx] = (_ppc_beq(beq_va, skip_va), f"beq cr0, 0x{skip_va:08X} (skip {label} if empty)")

    tramp_words.append((0x80010068, "lwz r0, 0x68(r1)"))
    tramp_words.append((0x7C0803A6, "mtlr r0"))
    tramp_words.append((0x38210070, "addi r1, r1, 0x70"))
    end_b_va = tramp_va + len(tramp_words) * 4
    tramp_words.append((_ppc_branch(end_b_va, hook_tgt_va, link=False), f"b 0x{hook_tgt_va:08X} (continue boot)"))

    # XeFu signs every profile out (XamUserLogon(zeros, 0x33)) and back in (XamUserLogon(saved, 0x31)), which pops the
    # "signed out" notification. Route both calls through a gate that returns early when LaunchData asks for it.
    gate_va = tramp_va + len(tramp_words) * 4
    flag_va = ld_buf_va + LD_HIDE_SIGNOUT
    gate_words: List[Tuple[int, str]] = [
        (_ppc_load_addr(11, flag_va)[0], "lis r11, LaunchData.hide_signout@ha"),
        (0x816B0000 | (flag_va & 0xFFFF), "lwz r11, LaunchData.hide_signout@l(r11)"),
        (0x280B0000, "cmplwi cr0, r11, 0"),
        (0x4C820020, "bnelr (keep profiles signed in)"),
        (_ppc_branch(gate_va + 16, logon_va), "b XamUserLogon"),
    ]

    if (len(tramp_words) + len(gate_words)) * 4 > 0x200:
        raise ValueError("Trampoline + sign-out gate exceed XMountUtilityDrive body budget")

    for i, (new_word, desc) in enumerate(gate_words):
        va = gate_va + i * 4
        patches.append((va, read_u32(va), new_word, f"gate: {desc}"))
    for va, desc in zip(logon_sites, ("sign-out", "sign-in")):
        patches.append((va, read_u32(va), _ppc_branch(va, gate_va, link=True), f"bl gate ({desc})"))

    for i, (new_word, desc) in enumerate(tramp_words):
        va = tramp_va + i * 4
        patches.append((va, read_u32(va), new_word, f"tramp: {desc}"))

    patches.append(
        (
            hook_bl_va,
            hook_orig,
            _ppc_branch(hook_bl_va, tramp_va, link=True),
            f"bl 0x{tramp_va:08X} (re-link X:, Y:, cache: from LaunchData before 0x{hook_tgt_va:08X})",
        )
    )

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


def discover_boot_logo_sites(xex: xex_lib.XexImage, img: bytes) -> List[Tuple[int, int, int, str]]:
    """Return verified patches that turn xbox.xex into a USB boot-logo stage (logo -> XeFu chosen by the launcher)."""
    base = xex.base_address

    def read_u32(va: int) -> int:
        return struct.unpack_from(">I", img, va - base)[0]

    if base != 0x82000000 or len(img) < 0x52000:
        raise ValueError("Unsupported xbox.xex")
    imps = xex.parse_imports(img)
    thunks = {
        (lib, ord_num): va for lib, entries in imps.items() for va, kind, ord_num in entries if kind == 1
    }
    try:
        rtl_init = thunks[("xboxkrnl.exe", 0x12C)]
        ob_create = thunks[("xboxkrnl.exe", 0x103)]
        ob_delete = thunks[("xboxkrnl.exe", 0x104)]
        set_ld = thunks[("xam.xex", 0x1A6)]
        launch_ex = thunks[("xam.xex", 0x1A5)]
    except KeyError as exc:
        raise ValueError(f"Unsupported xbox.xex (missing import {exc})") from exc
    off_link_x = img.find(b"\\??\\X:\x00")
    if off_link_x < 0:
        raise ValueError("Unsupported xbox.xex (missing X: link name)")

    # Signature checks on the instructions around every patched spot of the known build
    expected_words = {
        0x82021354: 0x2F030000,  # cmpwi cr6, r3, 0
        0x82021520: 0x807A0004,  # lwz r3, 4(r26): keep the logo frame on screen
        0x8202153C: 0x7F63DB78,  # mr r3, r27 (LaunchData)
    }
    expected_calls = {
        0x82021588: 0x82020750,  # link X:/Y: to the internal disk
        0x82021340: 0x82021100,  # read the XBE title and pick a XeFu
        0x8202154C: set_ld,
        0x8202156C: launch_ex,
    }
    if any(read_u32(va) != w for va, w in expected_words.items()) or any(
        _bl_target(va, read_u32(va)) != t for va, t in expected_calls.items()
    ):
        raise ValueError("Unsupported or already patched xbox.xex")

    new: List[Tuple[int, int, str]] = [
        (0x82021588, 0x38600000, "li r3, 0 (skip X:/Y: links to the internal disk)"),
        (0x82021544, 0x60000000, "nop (keep launcher's LaunchData+0x08)"),
        (0x82021548, 0x60000000, "nop (keep launcher's LaunchData+0x0C region flags)"),
        (0x82021564, 0x387B0000 | LD_XEFU_PATH, "addi r3, r27, LD_XEFU_PATH"),
        (0x82021568, 0x38C00000, "li r6, 0 (launch flags)"),
    ]
    # Replace title lookup, Xbox Live checks and dialogs: point X: at the USB, then go straight to the launch
    va = 0x82021340

    def emit(word: int, desc: str) -> None:
        nonlocal va
        new.append((va, word, desc))
        va += 4

    emit(0x38610058, "addi r3, r1, 0x58 (target)")
    emit(0x389B0000 | LD_X_TARGET, "addi r4, r27, LD_X_TARGET")
    emit(_ppc_branch(va, rtl_init, link=True), "bl RtlInitAnsiString")
    emit(0x38610050, "addi r3, r1, 0x50 (link)")
    for w in _ppc_load_addr(4, base + off_link_x):
        emit(w, "load link name X:")
    emit(_ppc_branch(va, rtl_init, link=True), "bl RtlInitAnsiString")
    emit(0x38610050, "addi r3, r1, 0x50")
    emit(_ppc_branch(va, ob_delete, link=True), "bl ObDeleteSymbolicLink(X:)")
    emit(0x38610050, "addi r3, r1, 0x50")
    emit(0x38810058, "addi r4, r1, 0x58")
    emit(_ppc_branch(va, ob_create, link=True), "bl ObCreateSymbolicLink(X:)")
    emit(0x3BA00001, "li r29, 1 (LaunchData valid)")
    emit(_ppc_branch(va, 0x82021520), "b keep-logo-and-launch")
    return [(site, read_u32(site), word, desc) for site, word, desc in new]


def patch_boot_logo(raw_xex: bytes) -> bytes:
    """Patch the pack's xbox.xex so it shows the Xbox logo from USB and then launches the packaged XeFu."""
    xex = xex_lib.XexImage(raw_xex)
    patched = bytearray(xex.decompress_image())
    for va, _, word, _ in discover_boot_logo_sites(xex, bytes(patched)):
        struct.pack_into(">I", patched, va - xex.base_address, word)
    out_xex = xex_lib.repack_basic_xex(raw_xex, bytes(patched))
    xex_lib.verify_xex(out_xex, expected_image=bytes(patched))
    return out_xex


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
