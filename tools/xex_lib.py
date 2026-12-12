#!/usr/bin/env python3
"""Pure-Python XEX2 parser, LZX/Basic decompressor, Basic repacker, and SHA-1 verifier."""

from __future__ import annotations

import hashlib
import struct
from typing import Dict, List, Optional, Tuple

# XEX2 optional header IDs
HDR_RESOURCE_INFO = 0x000002FF
HDR_FILE_FORMAT_INFO = 0x000003FF
HDR_BASE_REFERENCE = 0x000080FF
HDR_ENTRY_POINT = 0x00010100
HDR_IMAGE_BASE_ADDRESS = 0x00010201
HDR_IMPORT_LIBRARIES = 0x000103FF
HDR_CHECKSUM_TIMESTAMP = 0x00018002
HDR_ORIGINAL_PE_NAME = 0x000183FF
HDR_STATIC_LIBRARIES = 0x000200FF
HDR_TLS_INFO = 0x00020104
HDR_DEFAULT_STACK_SIZE = 0x00020200
HDR_SYSTEM_FLAGS = 0x00030000
HDR_EXECUTION_INFO = 0x00040006
HDR_GAME_RATINGS = 0x00040310
HDR_LAN_KEY = 0x00040404
HDR_XBOX360_LOGO = 0x000405FF
HDR_EXPORTS_BY_NAME = 0x00E10402

ENCRYPTION_NONE = 0
ENCRYPTION_NORMAL = 1

COMPRESSION_NONE = 1  # Basic (data_size, zero_size) blocks (XEX2 enum value 1)
COMPRESSION_BASIC = 1
COMPRESSION_NORMAL = 2  # MS-LZX chained SHA-1 blocks

IMAGE_PAGE_SIZE_4KB = 0x10000000
ZERO_RUN_BYTES = 0x1000
HEADER_ALIGN_BYTES = 0x1000

OPT_NAMES = {
    HDR_RESOURCE_INFO: "ResourceInfo",
    HDR_FILE_FORMAT_INFO: "FileFormatInfo",
    HDR_BASE_REFERENCE: "BaseReference",
    HDR_ENTRY_POINT: "EntryPoint",
    HDR_IMAGE_BASE_ADDRESS: "ImageBaseAddress",
    HDR_IMPORT_LIBRARIES: "ImportLibraries",
    HDR_CHECKSUM_TIMESTAMP: "ChecksumTimestamp",
    HDR_ORIGINAL_PE_NAME: "OriginalPEName",
    HDR_STATIC_LIBRARIES: "StaticLibraries",
    HDR_TLS_INFO: "TLSInfo",
    HDR_DEFAULT_STACK_SIZE: "DefaultStackSize",
    HDR_SYSTEM_FLAGS: "SystemFlags",
    HDR_EXECUTION_INFO: "ExecutionInfo",
    HDR_GAME_RATINGS: "GameRatings",
    HDR_LAN_KEY: "LanKey",
    HDR_XBOX360_LOGO: "Xbox360Logo",
    HDR_EXPORTS_BY_NAME: "ExportsByName",
}

RETAIL_KEY = bytes.fromhex("20B185A59D28FDC340583FBB0896BF91")
DEVKIT_KEY = bytes(16)


def align_up(val: int, alignment: int) -> int:
    return (val + alignment - 1) & ~(alignment - 1)


def sha1(*parts: bytes) -> bytes:
    h = hashlib.sha1()
    for p in parts:
        h.update(p)
    return h.digest()


# --- Pure-Python MS-LZX Decompressor ---

class _BitReader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0
        self.buf = 0
        self.bits = 0

    def ensure(self, n: int) -> None:
        while self.bits < n:
            if self.pos + 2 <= len(self.data):
                w = self.data[self.pos] | (self.data[self.pos + 1] << 8)
                self.pos += 2
            elif self.pos < len(self.data):
                w = self.data[self.pos]
                self.pos += 1
            else:
                w = 0
            self.buf = (self.buf << 16) | w
            self.bits += 16

    def peek(self, n: int) -> int:
        self.ensure(n)
        return (self.buf >> (self.bits - n)) & ((1 << n) - 1)

    def skip(self, n: int) -> None:
        self.bits -= n

    def read(self, n: int) -> int:
        if n == 0:
            return 0
        v = self.peek(n)
        self.bits -= n
        return v

    def align(self) -> None:
        rem = self.bits & 15
        if rem:
            self.bits -= rem

    def read_u32_le(self) -> int:
        raw = self.read_bytes(4)
        return struct.unpack("<I", raw)[0]

    def read_bytes(self, n: int) -> bytes:
        self.align()
        out = bytearray()
        while self.bits >= 16 and len(out) < n:
            self.bits -= 16
            w = (self.buf >> self.bits) & 0xFFFF
            out.append(w & 0xFF)
            if len(out) < n:
                out.append((w >> 8) & 0xFF)
        rem = n - len(out)
        if rem > 0:
            out.extend(self.data[self.pos : self.pos + rem])
            self.pos += rem
        return bytes(out)


def _build_huff(lengths: List[int]) -> Optional[Tuple[List[Tuple[int, int]], int]]:
    max_bits = max(lengths) if lengths else 0
    if max_bits == 0:
        return None
    bl_count = [0] * (max_bits + 1)
    for l in lengths:
        if l:
            bl_count[l] += 1
    code = 0
    next_code = [0] * (max_bits + 1)
    for b in range(1, max_bits + 1):
        code = (code + bl_count[b - 1]) << 1
        next_code[b] = code
    table = [(-1, 0)] * (1 << max_bits)
    for sym, l in enumerate(lengths):
        if l:
            c = next_code[l]
            next_code[l] += 1
            shift = max_bits - l
            base = c << shift
            for i in range(1 << shift):
                table[base | i] = (sym, l)
    return table, max_bits


def _decode_sym(br: _BitReader, huff: Tuple[List[Tuple[int, int]], int]) -> int:
    table, table_bits = huff
    sym, length = table[br.peek(table_bits)]
    if sym < 0 or length == 0:
        raise ValueError("Invalid LZX Huffman symbol")
    br.skip(length)
    return sym


def _read_lengths(br: _BitReader, lens: List[int], first: int, last: int) -> None:
    pre = [br.read(4) for _ in range(20)]
    pre_h = _build_huff(pre)
    i = first
    while i < last:
        s = _decode_sym(br, pre_h)
        if s == 17:
            z = br.read(4) + 4
            for _ in range(z):
                lens[i] = 0
                i += 1
        elif s == 18:
            z = br.read(5) + 20
            for _ in range(z):
                lens[i] = 0
                i += 1
        elif s == 19:
            z = br.read(1) + 4
            v = (lens[i] - _decode_sym(br, pre_h)) % 17
            for _ in range(z):
                lens[i] = v
                i += 1
        else:
            lens[i] = (lens[i] - s) % 17
            i += 1


_EXTRA_BITS = [
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6,
    7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13, 14, 14,
    15, 15, 16, 16, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17, 17,
    17, 17, 17,
]
_POS_BASE: List[int] = []
_b = 0
for _eb in _EXTRA_BITS:
    _POS_BASE.append(_b)
    _b += 1 << _eb

_NUM_POS_SLOTS = {15: 30, 16: 32, 17: 34, 18: 36, 19: 38, 20: 42, 21: 50}


def decompress_lzx_chunks(chunks: List[bytes], window_size: int, output_size: int) -> bytes:
    win_bits = window_size.bit_length() - 1
    if win_bits not in _NUM_POS_SLOTS or (1 << win_bits) != window_size:
        raise ValueError(f"Unsupported LZX window size: 0x{window_size:x}")
    main_count = 256 + _NUM_POS_SLOTS[win_bits] * 8
    window = bytearray(window_size)
    wpos = 0
    r0 = r1 = r2 = 1
    main_lens = [0] * main_count
    len_lens = [0] * 249
    block_type = 0
    block_rem = 0
    main_h = len_h = align_h = None
    out = bytearray()
    header_read = False

    for chunk in chunks:
        br = _BitReader(chunk)
        frame_out = min(32768, output_size - len(out))
        if frame_out <= 0:
            break
        if not header_read:
            header_read = True
            if br.read(1):
                _ = br.read(16)
                _ = br.read(16)
        produced = 0
        while produced < frame_out:
            if block_rem == 0:
                if block_type == 3 and (br.pos & 1):
                    br.pos += 1
                block_type = br.read(3)
                block_rem = (br.read(16) << 8) | br.read(8)
                if block_type == 2:
                    align_h = _build_huff([br.read(3) for _ in range(8)])
                if block_type in (1, 2):
                    _read_lengths(br, main_lens, 0, 256)
                    _read_lengths(br, main_lens, 256, main_count)
                    main_h = _build_huff(main_lens)
                    _read_lengths(br, len_lens, 0, 249)
                    len_h = _build_huff(len_lens)
                elif block_type == 3:
                    br.align()
                    r0 = br.read_u32_le()
                    r1 = br.read_u32_le()
                    r2 = br.read_u32_le()
                else:
                    raise ValueError(f"Unsupported LZX block type {block_type}")

            run = min(block_rem, frame_out - produced)
            if block_type == 3:
                raw = br.read_bytes(run)
                for byte in raw:
                    window[wpos] = byte
                    wpos = (wpos + 1) & (window_size - 1)
                out.extend(raw)
                produced += run
                block_rem -= run
            else:
                rem = run
                while rem > 0:
                    sym = _decode_sym(br, main_h)
                    if sym < 256:
                        window[wpos] = sym
                        wpos = (wpos + 1) & (window_size - 1)
                        out.append(sym)
                        rem -= 1
                        produced += 1
                        block_rem -= 1
                    else:
                        sym -= 256
                        match_len = sym & 7
                        if match_len == 7:
                            match_len += _decode_sym(br, len_h)
                        match_len += 2
                        pos_slot = sym >> 3
                        if pos_slot == 0:
                            match_off = r0
                        elif pos_slot == 1:
                            match_off = r1
                            r1 = r0
                            r0 = match_off
                        elif pos_slot == 2:
                            match_off = r2
                            r2 = r0
                            r0 = match_off
                        else:
                            eb = _EXTRA_BITS[pos_slot]
                            if block_type == 2 and eb >= 3:
                                v = br.read(eb - 3) << 3
                                a = _decode_sym(br, align_h)
                                match_off = _POS_BASE[pos_slot] + v + a - 2
                            else:
                                v = br.read(eb)
                                match_off = _POS_BASE[pos_slot] + v - 2
                            r2 = r1
                            r1 = r0
                            r0 = match_off
                        for _ in range(match_len):
                            b = window[(wpos - match_off) & (window_size - 1)]
                            window[wpos] = b
                            wpos = (wpos + 1) & (window_size - 1)
                            out.append(b)
                        rem -= match_len
                        produced += match_len
                        block_rem -= match_len

    if len(out) != output_size:
        raise ValueError(f"LZX decompressed 0x{len(out):x} bytes, expected 0x{output_size:x}")
    return bytes(out)


def _aes_cbc_decrypt(key: bytes, data: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError as exc:
        raise RuntimeError(
            "Encrypted XEX2 requires the 'cryptography' package; install it or provide an unencrypted XEX2."
        ) from exc
    cipher = Cipher(algorithms.AES(key), modes.CBC(bytes(16)))
    dec = cipher.decryptor()
    return dec.update(data) + dec.finalize()


def _decrypt_file_key(sec_aes_key: bytes, regions: int) -> bytes:
    # Retail vs Devkit selection (devkit key is all zeros or uses devkit master key)
    # Try retail master key first; if caller explicitly checks magic it will validate.
    return _aes_cbc_decrypt(RETAIL_KEY, sec_aes_key)


# --- XEX2 Parsing & Verification ---

class XexImage:
    def __init__(self, raw: bytes) -> None:
        self.raw = raw
        if len(raw) < 24 or raw[:4] != b"XEX2":
            raise ValueError("Not a valid XEX2 file")
        _, self.module_flags, self.pe_offset, _, self.security_offset, self.header_count = struct.unpack_from(
            ">4sIIIII", raw, 0
        )
        self.opt_headers: Dict[int, int] = {}
        self.opt_order: List[int] = []
        pos = 24
        for _ in range(self.header_count):
            k, v = struct.unpack_from(">II", raw, pos)
            pos += 8
            self.opt_headers[k] = v
            self.opt_order.append(k)

        self.sec_size, self.image_size = struct.unpack_from(">II", raw, self.security_offset)
        self.image_info_size, self.image_flags, self.load_address = struct.unpack_from(
            ">III", raw, self.security_offset + 0x108
        )
        self.section_digest = raw[self.security_offset + 0x114 : self.security_offset + 0x128]
        self.import_table_count = struct.unpack_from(">I", raw, self.security_offset + 0x128)[0]
        self.import_table_digest = raw[self.security_offset + 0x12C : self.security_offset + 0x140]
        self.aes_key = raw[self.security_offset + 0x150 : self.security_offset + 0x160]
        self.export_table = struct.unpack_from(">I", raw, self.security_offset + 0x160)[0]
        self.header_digest = raw[self.security_offset + 0x164 : self.security_offset + 0x178]
        self.game_regions, self.media_flags, self.page_desc_count = struct.unpack_from(
            ">III", raw, self.security_offset + 0x178
        )
        self.page_size = 0x1000 if (self.image_flags & IMAGE_PAGE_SIZE_4KB) else 0x10000
        self.page_descriptors: List[Tuple[int, bytes]] = []
        p_off = self.security_offset + 0x184
        for _ in range(self.page_desc_count):
            val = struct.unpack_from(">I", raw, p_off)[0]
            h = raw[p_off + 4 : p_off + 24]
            self.page_descriptors.append((val, h))
            p_off += 24

        ffi_off = self.opt_headers[HDR_FILE_FORMAT_INFO]
        self.ffi_size, self.encryption_type, self.compression_type = struct.unpack_from(">IHH", raw, ffi_off)
        self.ffi_off = ffi_off

    @property
    def base_address(self) -> int:
        return self.opt_headers.get(HDR_IMAGE_BASE_ADDRESS, self.load_address)

    @property
    def entry_point(self) -> int:
        return self.opt_headers.get(HDR_ENTRY_POINT, 0)

    @property
    def system_flags(self) -> int:
        return self.opt_headers.get(HDR_SYSTEM_FLAGS, 0)

    def execution_info(self) -> Optional[Tuple[int, int, int, int]]:
        off = self.opt_headers.get(HDR_EXECUTION_INFO)
        if off is None:
            return None
        media_id, ver, base_ver, title_id = struct.unpack_from(">IIII", self.raw, off)
        return media_id, ver, base_ver, title_id

    def original_pe_name(self) -> Optional[str]:
        off = self.opt_headers.get(HDR_ORIGINAL_PE_NAME)
        if off is None:
            return None
        sz = struct.unpack_from(">I", self.raw, off)[0]
        return self.raw[off + 4 : off + sz].rstrip(b"\x00").decode("latin1", errors="replace")

    def decompress_image(self) -> bytes:
        payload = self.raw[self.pe_offset :]
        if self.encryption_type == ENCRYPTION_NONE:
            plain_payload = payload
        elif self.encryption_type == ENCRYPTION_NORMAL:
            file_key = _decrypt_file_key(self.aes_key, self.game_regions)
            plain_payload = _aes_cbc_decrypt(file_key, payload)
        else:
            raise ValueError(f"Unsupported encryption type: {self.encryption_type}")

        if self.compression_type == COMPRESSION_BASIC:
            blocks = []
            for off in range(8, self.ffi_size, 8):
                ds, zs = struct.unpack_from(">II", self.raw, self.ffi_off + off)
                blocks.append((ds, zs))
            out = bytearray()
            pos = 0
            for ds, zs in blocks:
                out.extend(plain_payload[pos : pos + ds])
                out.extend(bytes(zs))
                pos += ds
            if len(out) < self.image_size:
                out.extend(bytes(self.image_size - len(out)))
            elif len(out) > self.image_size:
                out = out[: self.image_size]
            return bytes(out)

        if self.compression_type == COMPRESSION_NORMAL:
            win_sz, blk_sz = struct.unpack_from(">II", self.raw, self.ffi_off + 8)
            blk_hash = self.raw[self.ffi_off + 16 : self.ffi_off + 36]
            chunks: List[bytes] = []
            cur = 0
            while blk_sz:
                block = plain_payload[cur : cur + blk_sz]
                if len(block) != blk_sz:
                    raise ValueError("Truncated LZX block in XEX2")
                if self.encryption_type == ENCRYPTION_NONE and sha1(block) != blk_hash:
                    raise ValueError(f"LZX block SHA-1 mismatch at payload+0x{cur:x}")
                next_sz = struct.unpack_from(">I", block, 0)[0]
                blk_hash = block[4:24]
                p = 24
                while p + 2 <= len(block):
                    csz = struct.unpack_from(">H", block, p)[0]
                    if csz == 0:
                        break
                    chunks.append(block[p + 2 : p + 2 + csz])
                    p += 2 + csz
                cur += blk_sz
                blk_sz = next_sz
            return decompress_lzx_chunks(chunks, win_sz, self.image_size)

        raise ValueError(f"Unsupported compression type: {self.compression_type}")

    def parse_pe_sections(self, image: bytes) -> List[Dict]:
        lfanew = struct.unpack_from("<I", image, 0x3C)[0]
        if image[lfanew : lfanew + 4] != b"PE\x00\x00":
            raise ValueError("Decompressed image does not contain a valid PE header")
        nsec = struct.unpack_from("<H", image, lfanew + 6)[0]
        opt_sz = struct.unpack_from("<H", image, lfanew + 20)[0]
        spos = lfanew + 24 + opt_sz
        sections = []
        base = self.base_address
        for _ in range(nsec):
            name = image[spos : spos + 8].rstrip(b"\x00").decode("latin1", errors="replace")
            vsz, va, rsz, roff, _, _, _, _, flags = struct.unpack_from("<IIIIIIHHI", image, spos + 8)
            sections.append(
                {
                    "name": name,
                    "va": base + va,
                    "rva": va,
                    "vsize": vsz,
                    "rsize": rsz,
                    "roff": roff,
                    "flags": flags,
                }
            )
            spos += 40
        return sections

    def parse_imports(self, image: bytes) -> Dict[str, List[Tuple[int, int, int]]]:
        ioff = self.opt_headers.get(HDR_IMPORT_LIBRARIES)
        if ioff is None:
            return {}
        _, str_sz, str_cnt = struct.unpack_from(">III", self.raw, ioff)
        spos = ioff + 12
        libs: List[str] = []
        while spos < ioff + 12 + str_sz:
            end = self.raw.index(b"\x00", spos)
            s = self.raw[spos:end].decode("latin1")
            if s:
                libs.append(s)
            spos = (end + 4) & ~3
        pos = ioff + 12 + str_sz
        base = self.base_address
        result: Dict[str, List[Tuple[int, int, int]]] = {}
        for _ in range(str_cnt):
            rec_sz = struct.unpack_from(">I", self.raw, pos)[0]
            name_idx, rec_cnt = struct.unpack_from(">HH", self.raw, pos + 36)
            lib = libs[name_idx]
            entries = []
            for r in range(rec_cnt):
                va = struct.unpack_from(">I", self.raw, pos + 40 + r * 4)[0]
                val = struct.unpack_from(">I", image, va - base)[0]
                kind = (val >> 24) & 0xFF
                ordinal = val & 0xFFFF
                entries.append((va, kind, ordinal))
            result.setdefault(lib, []).extend(entries)
            pos += rec_sz
        return result


def compute_page_descriptors(
    image: bytes, existing_descs: List[Tuple[int, bytes]], page_size: int
) -> Tuple[bytes, bytes]:
    """Recompute SHA-1 digests for existing page descriptor layout (preserving page counts and flags)."""
    slices: List[Tuple[int, int, int]] = []
    off = 0
    for val, _ in existing_descs:
        n_pages = val >> 4
        sz = n_pages * page_size
        slices.append((off, sz, val))
        off += sz
    if off != len(image):
        raise ValueError(f"Page descriptors total 0x{off:x}, image size is 0x{len(image):x}")

    next_digest = bytes(20)
    out_descs: List[bytes] = []
    for o, sz, val in reversed(slices):
        desc = struct.pack(">I", val) + next_digest
        out_descs.append(desc)
        next_digest = sha1(image[o : o + sz], desc)
    out_descs.reverse()
    return b"".join(out_descs), next_digest


def build_basic_compression_blocks(image: bytes) -> Tuple[List[List[int]], bytes]:
    """Split image into 4 KB (data_size, zero_size) blocks; last block must not end in zeros."""
    blocks: List[List[int]] = []
    zero_page = bytes(ZERO_RUN_BYTES)
    for offset in range(0, len(image), ZERO_RUN_BYTES):
        chunk = image[offset : offset + ZERO_RUN_BYTES]
        if chunk == zero_page and blocks:
            blocks[-1][1] += ZERO_RUN_BYTES
        elif blocks and not blocks[-1][1]:
            blocks[-1][0] += ZERO_RUN_BYTES
        else:
            blocks.append([len(chunk), 0])
    if blocks:
        # Critical Xbox 360 kernel rule: last block must not end in zeros; loader zero-fills tail.
        blocks[-1][1] = 0

    data = bytearray()
    offset = 0
    for ds, zs in blocks:
        data.extend(image[offset : offset + ds])
        offset += ds + zs
    return blocks, bytes(data)


def repack_basic_xex(orig_xex_bytes: bytes, patched_image: bytes) -> bytes:
    """Repack a patched memory image into an unencrypted Basic-compressed XEX2, preserving all headers."""
    xex = XexImage(orig_xex_bytes)
    if len(patched_image) != xex.image_size:
        raise ValueError(
            f"Patched image size 0x{len(patched_image):x} does not match expected 0x{xex.image_size:x}"
        )

    blocks, image_data = build_basic_compression_blocks(patched_image)
    new_ffi = struct.pack(">IHH", 8 + 8 * len(blocks), ENCRYPTION_NONE, COMPRESSION_BASIC) + b"".join(
        struct.pack(">II", ds, zs) for ds, zs in blocks
    )
    new_descs, new_sec_digest = compute_page_descriptors(patched_image, xex.page_descriptors, xex.page_size)

    # Identify variable-length optional headers stored after security_info (low byte == 0xFF)
    header = bytearray(orig_xex_bytes[: xex.pe_offset])
    old_ffi_off = xex.ffi_off
    old_ffi_sz = struct.unpack_from(">I", header, old_ffi_off)[0]

    if len(new_ffi) <= old_ffi_sz:
        # Fast path: fits inside existing FileFormatInfo slot without touching adjacent headers
        header[old_ffi_off : old_ffi_off + old_ffi_sz] = new_ffi + bytes(old_ffi_sz - len(new_ffi))
    else:
        # Rebuild optional header data region starting at exact end of security_info (4-byte aligned in XEX2)
        data_start = xex.security_offset + xex.sec_size
        offset_keys = []
        for k in xex.opt_order:
            low = k & 0xFF
            v = xex.opt_headers[k]
            if low == 0xFF or low > 1 or k in (HDR_EXECUTION_INFO, HDR_TLS_INFO, HDR_GAME_RATINGS, HDR_LAN_KEY):
                if data_start <= v < xex.pe_offset:
                    offset_keys.append((v, k))
        offset_keys.sort()

        blobs: Dict[int, bytes] = {}
        for _, (off, k) in enumerate(offset_keys):
            if k == HDR_FILE_FORMAT_INFO:
                blobs[k] = new_ffi
            else:
                low = k & 0xFF
                sz = struct.unpack_from(">I", header, off)[0] if low == 0xFF else (low * 4)
                blobs[k] = bytes(header[off : off + sz])

        # Place everything except ImportLibraries starting at data_start, and ImportLibraries at the aligned end
        non_imp = [(off, k) for off, k in offset_keys if k != HDR_IMPORT_LIBRARIES]
        imp_blob = blobs.get(HDR_IMPORT_LIBRARIES, b"")
        body = bytearray()
        new_offsets: Dict[int, int] = {}
        for _, k in non_imp:
            new_offsets[k] = data_start + len(body)
            b = blobs[k]
            body.extend(b)
            body.extend(bytes(align_up(len(b), 4) - len(b)))

        new_pe_off = align_up(data_start + len(body) + len(imp_blob), HEADER_ALIGN_BYTES)
        new_header = bytearray(new_pe_off)
        new_header[:data_start] = header[:data_start]
        new_header[data_start : data_start + len(body)] = body
        if imp_blob:
            imp_off = new_pe_off - len(imp_blob)
            new_header[imp_off:] = imp_blob
            new_offsets[HDR_IMPORT_LIBRARIES] = imp_off

        # Patch pe_offset and optional header table offsets
        struct.pack_into(">I", new_header, 8, new_pe_off)
        pos = 24
        for k in xex.opt_order:
            if k in new_offsets:
                struct.pack_into(">II", new_header, pos, k, new_offsets[k])
            pos += 8
        header = new_header

    # Write updated section_digest, zero-cleared signature (optional on RGH, kept or untouched? Keep RSA bytes),
    # and recompute header_digest over header[sec_off + 0x17C : pe_off] + header[: sec_off + 8].
    sec_off = xex.security_offset
    header[sec_off + 0x114 : sec_off + 0x128] = new_sec_digest
    header[sec_off + 0x184 : sec_off + 0x184 + len(new_descs)] = new_descs

    # Zero-out RSA signature? No need, RGH ignores RSA; keeping RSA untouched avoids altering unrelated fields,
    # while header_digest covers everything outside RSA (sec_off+0x17C..pe_off and 0..sec_off+8).
    new_header_digest = sha1(header[sec_off + 0x17C :], header[: sec_off + 8])
    header[sec_off + 0x164 : sec_off + 0x178] = new_header_digest

    return bytes(header) + image_data


def extract_optional_header_spans(xex: XexImage) -> List[Tuple[int, int, int, bytes]]:
    """Return sorted list of (offset, size, key, raw_bytes) for all non-inline optional headers."""
    sec_end = xex.security_offset + xex.sec_size
    spans: List[Tuple[int, int, int, bytes]] = []
    for k in xex.opt_order:
        low = k & 0xFF
        v = xex.opt_headers[k]
        if low == 0xFF or low > 1 or k in (HDR_EXECUTION_INFO, HDR_TLS_INFO, HDR_GAME_RATINGS, HDR_LAN_KEY):
            if v < sec_end or v >= xex.pe_offset:
                raise ValueError(f"Optional header 0x{k:08X} offset 0x{v:X} outside [0x{sec_end:X}, 0x{xex.pe_offset:X})")
            sz = struct.unpack_from(">I", xex.raw, v)[0] if low == 0xFF else (low * 4)
            if v + sz > xex.pe_offset:
                raise ValueError(f"Optional header 0x{k:08X} span 0x{v:X}+0x{sz:X} exceeds pe_offset 0x{xex.pe_offset:X}")
            spans.append((v, sz, k, xex.raw[v : v + sz]))
    spans.sort(key=lambda s: s[0])
    for i in range(1, len(spans)):
        prev_off, prev_sz, prev_k, _ = spans[i - 1]
        cur_off, _, cur_k, _ = spans[i]
        if prev_off + prev_sz > cur_off:
            raise ValueError(
                f"Overlapping optional headers: 0x{prev_k:08X} (0x{prev_off:X}+0x{prev_sz:X}) > "
                f"0x{cur_k:08X} (0x{cur_off:X})"
            )
    return spans


def verify_xex(xex_bytes: bytes, expected_image: Optional[bytes] = None) -> Dict[str, object]:
    """Verify XEX2 structure, optional headers, decompression, page SHA-1 chain, section digest, and header digest."""
    xex = XexImage(xex_bytes)
    extract_optional_header_spans(xex)
    img = xex.decompress_image()
    if expected_image is not None and img != expected_image:
        raise ValueError("Decompressed image does not match expected_image")

    # Verify PE header is intact
    _ = xex.parse_pe_sections(img)

    # Verify page descriptor SHA-1 chain and section_digest
    _, computed_sec_digest = compute_page_descriptors(img, xex.page_descriptors, xex.page_size)
    if computed_sec_digest != xex.section_digest:
        raise ValueError(
            f"section_digest mismatch: computed {computed_sec_digest.hex()}, header {xex.section_digest.hex()}"
        )

    # Verify header_digest
    sec_off = xex.security_offset
    computed_hdr_digest = sha1(
        xex_bytes[sec_off + 0x17C : xex.pe_offset],
        xex_bytes[: sec_off + 8],
    )
    if computed_hdr_digest != xex.header_digest:
        raise ValueError(
            f"header_digest mismatch: computed {computed_hdr_digest.hex()}, header {xex.header_digest.hex()}"
        )

    # Verify Basic compression invariant (last block must not end in zeros)
    if xex.compression_type == COMPRESSION_BASIC:
        last_off = xex.ffi_off + xex.ffi_size - 8
        last_ds, last_zs = struct.unpack_from(">II", xex_bytes, last_off)
        if last_zs != 0:
            raise ValueError(f"Last Basic compression block ends in {last_zs} zero bytes (kernel rejects this)")

    return {
        "image_size": xex.image_size,
        "pe_offset": xex.pe_offset,
        "base_address": xex.base_address,
        "entry_point": xex.entry_point,
        "encryption": xex.encryption_type,
        "compression": xex.compression_type,
        "page_count": xex.page_desc_count,
        "section_digest_ok": True,
        "header_digest_ok": True,
    }


def build_xdbf_title_database(title_name: str) -> bytes:
    """Build an Xbox 360 XDBF string-table resource carrying the title name for Aurora/Dashboard."""
    # Truncate UTF-8 safely to 64 bytes so XDBF always fits inside page 0 (< 0x800).
    encoded = title_name.strip().encode("utf-8")[:64]
    while encoded:
        try:
            encoded.decode("utf-8")
            break
        except UnicodeDecodeError:
            encoded = encoded[:-1]
    if not encoded:
        encoded = b"Xbox Classic"

    strings = struct.pack(">HH", 0x8000, len(encoded)) + encoded
    xstr = struct.pack(">4sIIH", b"XSTR", 1, 2 + len(strings), 1) + strings
    xstc = struct.pack(">4sIII", b"XSTC", 1, 4, 1)  # 1 = English default language
    entries = struct.pack(">HQII", 1, 0x58535443, 0, len(xstc))
    entries += struct.pack(">HQII", 3, 1, len(xstc), len(xstr))
    content_bytes = len(xstc) + len(xstr)
    free = struct.pack(">II", content_bytes, 0xFFFFFFFF - content_bytes)
    return struct.pack(">4sIIIII", b"XDBF", 0x10000, 2, 2, 1, 1) + entries + free + xstc + xstr


def customize_launcher_xex(raw_xex: bytes, title_name: str, title_id: Optional[int] = None) -> bytes:
    """Update default.xex's XDBF title name and optional Title ID for Aurora display."""
    xex = XexImage(raw_xex)
    img = bytearray(xex.decompress_image())
    header_work = bytearray(raw_xex)

    res_off = xex.opt_headers.get(HDR_RESOURCE_INFO)
    if res_off is None:
        raise ValueError("Launcher XEX has no ResourceInfo optional header")
    res_sz = struct.unpack_from(">I", header_work, res_off)[0]
    if res_sz < 20:
        raise ValueError(f"Unexpected ResourceInfo size {res_sz}")
    res_va, old_xdbf_sz = struct.unpack_from(">II", header_work, res_off + 12)
    res_img_off = res_va - xex.base_address
    if res_img_off < 0x100 or res_img_off + 200 > 0x800:
        raise ValueError(f"ResourceInfo VA 0x{res_va:08X} outside safe PE header slack")

    xdbf = build_xdbf_title_database(title_name)
    max_avail = 0x800 - res_img_off
    if len(xdbf) > max_avail:
        raise ValueError(f"XDBF size {len(xdbf)} exceeds available header slack {max_avail}")

    # Clear old XDBF region and write the new one
    clear_len = max(old_xdbf_sz, len(xdbf))
    img[res_img_off : res_img_off + clear_len] = bytes(clear_len)
    img[res_img_off : res_img_off + len(xdbf)] = xdbf

    # Update ResourceInfo entry (name = 8-hex TitleID, size = len(xdbf))
    exec_off = xex.opt_headers.get(HDR_EXECUTION_INFO)
    if title_id is None:
        if exec_off is not None:
            title_id = struct.unpack_from(">I", header_work, exec_off + 12)[0]
        else:
            title_id = 0x58454655
    struct.pack_into(">8sII", header_work, res_off + 4, f"{title_id:08X}".encode("ascii"), res_va, len(xdbf))

    if exec_off is not None:
        struct.pack_into(">I", header_work, exec_off + 12, title_id & 0xFFFFFFFF)

    patched_img = bytes(img)
    out_xex = repack_basic_xex(bytes(header_work), patched_img)
    verify_xex(out_xex, expected_image=patched_img)
    return out_xex
