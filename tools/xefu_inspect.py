#!/usr/bin/env python3
"""Inspect an Xbox 360 XEX2 binary (headers, PE sections, imports, strings, SHA-1 digests)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import xex_lib

KNOWN_ORDINALS = {
    "xboxkrnl.exe": {
        0x003: "DbgPrint",
        0x00D: "ExCreateThread",
        0x010: "ExGetXConfigSetting",
        0x015: "ExRegisterTitleTerminateNotification",
        0x019: "ExTerminateThread",
        0x01B: "ExThreadObjectType",
        0x03B: "IoDismountVolume",
        0x05A: "KeDelayExecutionThread",
        0x083: "KeQueryPerformanceFrequency",
        0x084: "KeQuerySystemTime",
        0x097: "KeSetAffinityThread",
        0x09D: "KeSetEvent",
        0x0B0: "KeWaitForSingleObject",
        0x0CC: "NtAllocateVirtualMemory",
        0x0CF: "NtClose",
        0x0D1: "NtCreateEvent",
        0x0D2: "NtCreateFile",
        0x0E4: "NtQueryDirectoryFile",
        0x0E8: "NtQueryInformationFile",
        0x0EF: "NtQueryVolumeInformationFile",
        0x0F0: "NtReadFile",
        0x0F7: "NtSetInformationFile",
        0x0FD: "NtWaitForSingleObjectEx",
        0x0FF: "NtWriteFile",
        0x103: "ObCreateSymbolicLink",
        0x104: "ObDeleteSymbolicLink",
        0x105: "ObDereferenceObject",
        0x110: "ObReferenceObjectByHandle",
        0x158: "XboxKrnlVersion",
        0x192: "XeCryptSha",
        0x193: "XexExecutableModuleHandle",
        0x195: "XexGetModuleHandle",
        0x196: "XexGetModuleSection",
        0x197: "XexGetProcedureAddress",
        0x1AE: "ExLoadedCommandLine",
        0x1AF: "ExLoadedImageName",
    },
    "xam.xex": {
        0x191: "XamInputGetState",
        0x192: "XamInputSetState",
        0x1A4: "XamLoaderLaunchTitle",
        0x1A5: "XamLoaderLaunchTitleEx",
        0x1A6: "XamLoaderSetLaunchData",
        0x1A7: "XamLoaderGetLaunchDataSize",
        0x1A8: "XamLoaderGetLaunchData",
        0x1A9: "XamLoaderTerminateTitle",
        0x210: "XamUserGetSigninState",
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xex", type=Path, help="Path to .xex file")
    parser.add_argument("--strings", action="store_true", help="Print interesting path strings")
    args = parser.parse_args()

    raw = args.xex.read_bytes()
    xex = xex_lib.XexImage(raw)
    print(f"File: {args.xex} ({len(raw)} bytes)")
    print(
        f"  ModuleFlags: 0x{xex.module_flags:08X}  PEOffset: 0x{xex.pe_offset:X}  "
        f"Base: 0x{xex.base_address:08X}  Entry: 0x{xex.entry_point:08X}"
    )
    print(
        f"  ImageSize: 0x{xex.image_size:X}  PageSize: 0x{xex.page_size:X} ({xex.page_desc_count} descs)  "
        f"Enc: {xex.encryption_type}  Comp: {xex.compression_type}"
    )
    print(f"  SystemFlags: 0x{xex.system_flags:08X}  OrigPEName: {xex.original_pe_name()}")
    exec_info = xex.execution_info()
    if exec_info:
        media_id, ver, base_ver, title_id = exec_info
        print(
            f"  TitleID: 0x{title_id:08X}  MediaID: 0x{media_id:08X}  "
            f"Version: 0x{ver:08X}  BaseVersion: 0x{base_ver:08X}"
        )

    info = xex_lib.verify_xex(raw)
    print(
        f"  Verify: section_digest={'OK' if info['section_digest_ok'] else 'FAIL'}  "
        f"header_digest={'OK' if info['header_digest_ok'] else 'FAIL'}"
    )

    img = xex.decompress_image()
    sections = xex.parse_pe_sections(img)
    print(f"  PE Sections ({len(sections)}):")
    for sec in sections:
        print(
            f"    {sec['name']:10s} va=0x{sec['va']:08X} vsize=0x{sec['vsize']:06X} flags=0x{sec['flags']:08X}"
        )

    imports = xex.parse_imports(img)
    print(f"  Import Libraries ({len(imports)}):")
    for lib, entries in imports.items():
        ords = sorted({ord_num for _, _, ord_num in entries})
        names = [KNOWN_ORDINALS.get(lib, {}).get(o, f"0x{o:X}") for o in ords[:12]]
        suffix = f" ... (+{len(ords) - 12} more)" if len(ords) > 12 else ""
        print(f"    {lib} ({len(ords)} ordinals): {', '.join(names)}{suffix}")

    if args.strings:
        pat = re.compile(rb"[ -~]{4,120}")
        kws = (b"partition", b"harddisk", b"compat", b"xbox", b"cdrom", b"cache", b"\\??\\", b"default.xbe")
        print("  Path Strings:")
        for m in pat.finditer(img):
            s = m.group(0)
            sl = s.lower()
            if any(k in sl for k in kws):
                print(f"    0x{xex.base_address + m.start():08X}: {s.decode('latin1')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
