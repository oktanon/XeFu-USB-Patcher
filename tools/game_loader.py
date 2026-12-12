#!/usr/bin/env python3
"""Pure-Python Original Xbox game loader: XBE metadata, XDVDFS (.iso/.xiso), .zip, .7z, and unpacked folders."""

from __future__ import annotations

import ctypes
import lzma
import os
import re
import shutil
import struct
import tempfile
import threading
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

SECTOR_SIZE = 2048
XDVDFS_MAGIC = b"MICROSOFT*XBOX*MEDIA"
XDVDFS_CANDIDATE_OFFSETS = (
    0x0,
    0x18300000,  # Redump / XGD1 standard DVD video-partition offset
    0x0FD90000,  # Alternate XGD1 split offset
    0x02080000,
)

ProgressCallback = Callable[[int, int, str], None]
LogCallback = Callable[[str], None]


class CancelledError(RuntimeError):
    """Raised when the user cancels extraction/packaging."""


@dataclass
class XbeInfo:
    title_id: int
    title_id_hex: str
    title_name: str
    region_mask: int
    region_label: str


@dataclass
class XdvdfsEntry:
    rel_path: str
    start_sector: int
    size: int
    attrs: int


@dataclass
class GameSourceInfo:
    source_path: Path
    format_kind: str  # "folder", "iso", "zip_files", "zip_iso", "7z_files", "7z_iso"
    format_label: str
    xbe_name: str
    xbe_info: Optional[XbeInfo]
    file_count: int
    total_bytes: int
    nested_iso_name: Optional[str] = None
    strip_prefix: str = ""


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise CancelledError("Operación cancelada por el usuario.")


def sanitize_folder_name(name: str, max_len: int = 42) -> str:
    """Sanitize a game title into a Windows & FATX/FAT32 safe folder name."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().rstrip(". ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = "XboxClassicGame"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    return cleaned or "XboxClassicGame"


def decode_region_mask(mask: int) -> str:
    regions = []
    if mask & 0x01:
        regions.append("NTSC-U")
    if mask & 0x02:
        regions.append("NTSC-J")
    if mask & 0x04:
        regions.append("PAL")
    if len(regions) == 3:
        return "Region Free (NTSC/PAL)"
    if regions:
        return " / ".join(regions)
    if mask & 0x80000000:
        return "Devkit"
    return f"0x{mask:08X}"


def parse_xbe_metadata(data: bytes) -> Optional[XbeInfo]:
    """Parse Title ID, Title Name, and Region from an Original Xbox .xbe header."""
    if len(data) < 0x120 or data[:4] != b"XBEH":
        return None
    base_addr = struct.unpack_from("<I", data, 0x104)[0]
    cert_addr = struct.unpack_from("<I", data, 0x118)[0]
    if cert_addr < base_addr:
        return None
    cert_off = cert_addr - base_addr
    if cert_off + 0xAC > len(data):
        return None

    title_id = struct.unpack_from("<I", data, cert_off + 0x08)[0]
    raw_name = data[cert_off + 0x0C : cert_off + 0x5C]
    title_name = raw_name.decode("utf-16-le", errors="replace").split("\x00", 1)[0].strip()
    region_mask = struct.unpack_from("<I", data, cert_off + 0xA0)[0]
    return XbeInfo(
        title_id=title_id,
        title_id_hex=f"{title_id:08X}",
        title_name=title_name or f"Title {title_id:08X}",
        region_mask=region_mask,
        region_label=decode_region_mask(region_mask),
    )


def _safe_rel_parts(parts: Tuple[str, ...]) -> Tuple[str, ...]:
    safe: List[str] = []
    for p in parts:
        if not p or p in (".", "..") or "/" in p or "\\" in p or ":" in p:
            raise ValueError(f"Unsafe archive/ISO entry component: {p!r}")
        safe.append(p)
    return tuple(safe)


class XdvdfsReader:
    """Pure-Python XDVDFS reader supporting raw XISO and Redump full-DVD Original Xbox ISOs."""

    def __init__(self, iso_path: Path) -> None:
        self.iso_path = iso_path
        self._fp = open(iso_path, "rb")
        self.file_size = iso_path.stat().st_size
        self.base_offset, self.root_sector, self.root_size = self._detect_volume()
        self._entries: Optional[List[XdvdfsEntry]] = None

    def close(self) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None

    def __enter__(self) -> "XdvdfsReader":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _detect_volume(self) -> Tuple[int, int, int]:
        for base in XDVDFS_CANDIDATE_OFFSETS:
            vol_off = base + 32 * SECTOR_SIZE
            if vol_off + SECTOR_SIZE > self.file_size:
                continue
            self._fp.seek(vol_off)
            sec = self._fp.read(SECTOR_SIZE)
            if len(sec) < SECTOR_SIZE:
                continue
            if sec[:20] == XDVDFS_MAGIC and sec[0x7EC : 0x7EC + 20] == XDVDFS_MAGIC:
                root_sector, root_size = struct.unpack_from("<II", sec, 20)
                return base, root_sector, root_size
        raise ValueError(
            f"'{self.iso_path.name}' no contiene una partición XDVDFS válida de Xbox original "
            "(no se encontró MICROSOFT*XBOX*MEDIA)."
        )

    def _read_sector_span(self, sector: int, size: int) -> bytes:
        off = self.base_offset + sector * SECTOR_SIZE
        if off < 0 or off + size > self.file_size:
            raise ValueError(f"Sector span out of bounds: sector={sector}, size={size}")
        self._fp.seek(off)
        return self._fp.read(size)

    def _walk_dir(self, sector: int, size: int, prefix: Tuple[str, ...], out: List[XdvdfsEntry], seen: set) -> None:
        if sector == 0 or size == 0:
            return
        if (sector, size) in seen:
            return
        seen.add((sector, size))
        buf = self._read_sector_span(sector, size)

        stack = [0]
        visited_nodes = set()
        while stack:
            pos = stack.pop()
            if pos in visited_nodes or pos + 14 > len(buf):
                continue
            visited_nodes.add(pos)

            left, right, start_sec, file_sz, attrs, name_len = struct.unpack_from("<HHIIBB", buf, pos)
            if left == 0xFFFF and right == 0xFFFF:
                continue
            if pos + 14 + name_len > len(buf):
                continue

            raw_name = buf[pos + 14 : pos + 14 + name_len].decode("latin1", errors="replace")
            if left and left != 0xFFFF:
                l_off = left * 4
                if l_off < len(buf):
                    stack.append(l_off)
            if right and right != 0xFFFF:
                r_off = right * 4
                if r_off < len(buf):
                    stack.append(r_off)

            if not raw_name:
                continue
            parts = _safe_rel_parts(prefix + (raw_name,))
            if attrs & 0x10:
                if start_sec and file_sz:
                    self._walk_dir(start_sec, file_sz, parts, out, seen)
            else:
                out.append(
                    XdvdfsEntry(
                        rel_path="/".join(parts),
                        start_sector=start_sec,
                        size=file_sz,
                        attrs=attrs,
                    )
                )

    def list_files(self) -> List[XdvdfsEntry]:
        if self._entries is None:
            entries: List[XdvdfsEntry] = []
            self._walk_dir(self.root_sector, self.root_size, (), entries, set())
            entries.sort(key=lambda e: e.rel_path.lower())
            self._entries = entries
        return self._entries

    def read_file(self, rel_path: str, max_bytes: Optional[int] = None) -> bytes:
        target = rel_path.lower()
        for entry in self.list_files():
            if entry.rel_path.lower() == target:
                to_read = entry.size if max_bytes is None else min(entry.size, max_bytes)
                return self._read_sector_span(entry.start_sector, to_read)
        raise FileNotFoundError(f"No se encontró '{rel_path}' dentro de la imagen ISO.")

    def extract_all(
        self,
        dest_dir: Path,
        progress_cb: Optional[ProgressCallback] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> None:
        entries = self.list_files()
        total_bytes = sum(e.size for e in entries)
        copied = 0
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_resolved = dest_dir.resolve()

        chunk_sz = 1024 * 1024
        for entry in entries:
            _check_cancel(cancel_event)
            out_path = (dest_dir / entry.rel_path).resolve()
            if dest_resolved not in out_path.parents and out_path != dest_resolved:
                raise ValueError(f"Unsafe output path: {entry.rel_path}")
            out_path.parent.mkdir(parents=True, exist_ok=True)

            self._fp.seek(self.base_offset + entry.start_sector * SECTOR_SIZE)
            remaining = entry.size
            with open(out_path, "wb") as out_f:
                while remaining > 0:
                    _check_cancel(cancel_event)
                    buf = self._fp.read(min(chunk_sz, remaining))
                    if not buf:
                        raise EOFError(f"Lectura incompleta extrayendo '{entry.rel_path}'")
                    out_f.write(buf)
                    remaining -= len(buf)
                    copied += len(buf)
                    if progress_cb is not None:
                        progress_cb(copied, total_bytes, entry.rel_path)
            if entry.size == 0 and progress_cb is not None:
                progress_cb(copied, total_bytes, entry.rel_path)


def _pick_xbe_candidate(rel_paths: List[str]) -> Tuple[str, str]:
    """Return (full_rel_path, strip_prefix) preferring root default.xbe, then shallowest default.xbe, then *.xbe."""
    if not rel_paths:
        return "", ""
    xbes = [p for p in rel_paths if p.lower().endswith(".xbe")]
    if not xbes:
        return "", ""

    def score(p: str) -> Tuple[int, int, str]:
        parts = PurePosixPath(p).parts
        is_default = 0 if parts[-1].lower() == "default.xbe" else 1
        return (is_default, len(parts), p.lower())

    best = min(xbes, key=score)
    parts = PurePosixPath(best).parts
    strip_prefix = "/".join(parts[:-1])
    return best, strip_prefix


_FAT32_MAX_FILE = 4 * 1024 ** 3 - 1
_XBE_HEADER_BYTES = 65536


class _PeekDone(Exception):
    """Internal: enough of a .7z member was decompressed, stop early."""


@contextmanager
def open_7z(path: Path) -> Iterator[Any]:
    """Open a .7z archive, turning py7zr failures into readable errors."""
    try:
        import py7zr
        from py7zr.exceptions import ArchiveError, PasswordRequired, UnsupportedCompressionMethodError
    except ImportError as exc:
        raise ValueError("Falta el componente para leer .7z (py7zr). Ejecutá setup.bat de nuevo.") from exc
    try:
        with py7zr.SevenZipFile(path, "r") as zf:
            if zf.needs_password():
                raise PasswordRequired()
            yield zf
    except PasswordRequired as exc:
        raise ValueError(f"'{path.name}' tiene contraseña. Descomprimilo a mano y elegí la carpeta o el .iso.") from exc
    except UnsupportedCompressionMethodError as exc:
        raise ValueError(
            f"'{path.name}' usa un método de compresión .7z no soportado. "
            "Descomprimilo con 7-Zip y elegí la carpeta o el .iso."
        ) from exc
    except (ArchiveError, lzma.LZMAError, EOFError) as exc:
        raise ValueError(f"El archivo '{path.name}' está dañado o no es un .7z válido ({exc}).") from exc


def extract_7z(
    path: Path,
    out_path_for: Callable[[str], Path],
    targets: Optional[List[str]] = None,
    total_bytes: int = 0,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> None:
    """Stream .7z members to out_path_for(member_name), with progress and cancellation."""
    with open_7z(path) as zf:
        from py7zr.io import Py7zIO, WriterFactory

        # py7zr decompresses independent blocks in parallel threads
        lock = threading.Lock()
        copied = 0
        opened: List[Any] = []

        class DiskWriter(Py7zIO):
            def __init__(self, name: str) -> None:
                self._label = PurePosixPath(name).name
                out_fp = out_path_for(name)
                out_fp.parent.mkdir(parents=True, exist_ok=True)
                self._fp = open(out_fp, "wb")
                opened.append(self._fp)
                self._size = 0

            def write(self, data: Any) -> int:
                nonlocal copied
                _check_cancel(cancel_event)
                self._fp.write(data)
                self._size += len(data)
                with lock:
                    copied += len(data)
                    if progress_cb is not None:
                        progress_cb(copied, total_bytes, self._label)
                return len(data)

            def read(self, size: Optional[int] = None) -> bytes:
                return b""

            def seek(self, offset: int, whence: int = 0) -> int:
                return 0

            def flush(self) -> None:
                self._fp.flush()

            def size(self) -> int:
                return self._size

            def close(self) -> None:
                self._fp.close()

        class DiskFactory(WriterFactory):
            def create(self, filename: str) -> Py7zIO:
                return DiskWriter(filename)

        try:
            zf.extract(targets=targets, factory=DiskFactory())
        finally:
            # py7zr doesn't close writers when it fails midway, and Windows can't delete open files
            for fp in opened:
                fp.close()


def _peek_7z_member(path: Path, name: str, limit: int) -> bytes:
    """Return the first `limit` bytes of a member, stopping decompression once they are available."""
    buf = bytearray()
    try:
        with open_7z(path) as zf:
            from py7zr.io import Py7zIO, WriterFactory

            class PeekWriter(Py7zIO):
                def write(self, data: Any) -> int:
                    buf.extend(data[: limit - len(buf)])
                    if len(buf) >= limit:
                        raise _PeekDone()
                    return len(data)

                def read(self, size: Optional[int] = None) -> bytes:
                    return b""

                def seek(self, offset: int, whence: int = 0) -> int:
                    return 0

                def flush(self) -> None:
                    pass

                def size(self) -> int:
                    return len(buf)

            class PeekFactory(WriterFactory):
                def create(self, filename: str) -> Py7zIO:
                    return PeekWriter()

            zf.extract(targets=[name], factory=PeekFactory())
    except _PeekDone:
        pass
    return bytes(buf)


def _filesystem_name(path: Path) -> str:
    if os.name != "nt":
        return ""
    buf = ctypes.create_unicode_buffer(64)
    root = path.resolve().anchor
    ok = ctypes.windll.kernel32.GetVolumeInformationW(
        ctypes.c_wchar_p(root), None, 0, None, None, None, buf, len(buf)
    )
    return buf.value.upper() if ok else ""


def _pick_temp_parent(needed: int, dest_dir: Path) -> Path:
    """Choose where a nested ISO is unpacked: the system temp folder, or the output drive if temp is too full."""
    margin = 64 * 1024 * 1024
    for candidate in (Path(tempfile.gettempdir()), dest_dir.parent):
        if shutil.disk_usage(candidate).free < needed + margin:
            continue
        if needed > _FAT32_MAX_FILE and _filesystem_name(candidate) == "FAT32":
            continue
        return candidate
    raise ValueError(
        f"No hay espacio para descomprimir la ISO interna ({needed / 1024 ** 3:.1f} GB). "
        "Liberá espacio en el disco del sistema, o descomprimí la ISO a mano y elegila directamente."
    )


def _resolve_member_path(dest_dir: Path, rel: str) -> Path:
    dest_resolved = dest_dir.resolve()
    out_fp = (dest_dir / "/".join(_safe_rel_parts(PurePosixPath(rel).parts))).resolve()
    if dest_resolved not in out_fp.parents:
        raise ValueError(f"Unsafe archive path: {rel}")
    return out_fp


# Reading default.xbe from a solid .7z can mean decompressing everything stored before it,
# so keep the last results (the GUI, the packager and the extractor all inspect the same file).
_7z_info_cache: Dict[Tuple[str, int, int], "GameSourceInfo"] = {}


def _inspect_7z(path: Path) -> GameSourceInfo:
    st = path.stat()
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    cached = _7z_info_cache.get(key)
    if cached is not None:
        return cached

    with open_7z(path) as zf:
        files = [(f.filename, f.uncompressed) for f in zf.list() if f.is_file]
    best_rel, strip_prefix = _pick_xbe_candidate([n for n, _ in files])
    if best_rel:
        pref = strip_prefix + "/" if strip_prefix else ""
        scoped = [sz for n, sz in files if n.startswith(pref)]
        info = GameSourceInfo(
            source_path=path,
            format_kind="7z_files",
            format_label="Archivo .7z (archivos del juego)",
            xbe_name=PurePosixPath(best_rel).name,
            xbe_info=parse_xbe_metadata(_peek_7z_member(path, best_rel, _XBE_HEADER_BYTES)),
            file_count=len(scoped),
            total_bytes=sum(scoped),
            strip_prefix=strip_prefix,
        )
    else:
        isos = [(n, sz) for n, sz in files if n.lower().endswith((".iso", ".xiso"))]
        if not isos:
            raise ValueError(f"El archivo '{path.name}' no contiene ningún .xbe ni imagen .iso/.xiso.")
        iso_name, iso_size = max(isos, key=lambda e: e[1])
        info = GameSourceInfo(
            source_path=path,
            format_kind="7z_iso",
            format_label=f"Archivo .7z (contiene {PurePosixPath(iso_name).name})",
            xbe_name="default.xbe",
            xbe_info=None,
            file_count=1,
            total_bytes=iso_size,
            nested_iso_name=iso_name,
        )
    _7z_info_cache.clear()
    _7z_info_cache[key] = info
    return info


def inspect_game_source(path: Path) -> GameSourceInfo:
    """Inspect a game folder, .iso/.xiso, .zip, or .7z without extracting the whole archive."""
    if not path.exists():
        raise FileNotFoundError(f"No existe la ruta: {path}")

    if path.is_dir():
        all_files: List[Tuple[str, Path, int]] = []
        for root, _, files in os.walk(path):
            for fn in files:
                fp = Path(root) / fn
                rel = fp.relative_to(path).as_posix()
                all_files.append((rel, fp, fp.stat().st_size))
        best_rel, strip_prefix = _pick_xbe_candidate([r for r, _, _ in all_files])
        if not best_rel:
            raise ValueError(f"La carpeta '{path.name}' no contiene ningún ejecutable .xbe (default.xbe).")
        best_fp = next(fp for r, fp, _ in all_files if r == best_rel)
        # Only count files inside strip_prefix if we are flattening a wrapper folder
        if strip_prefix:
            pref = strip_prefix + "/"
            scoped = [(r, fp, sz) for r, fp, sz in all_files if r.startswith(pref)]
        else:
            scoped = all_files
        xbe_bytes = best_fp.read_bytes()[:65536]
        xbe_info = parse_xbe_metadata(xbe_bytes)
        xbe_name = PurePosixPath(best_rel).name
        return GameSourceInfo(
            source_path=path,
            format_kind="folder",
            format_label="Carpeta descomprimida",
            xbe_name=xbe_name,
            xbe_info=xbe_info,
            file_count=len(scoped),
            total_bytes=sum(sz for _, _, sz in scoped),
            strip_prefix=strip_prefix,
        )

    suffix = path.suffix.lower()
    if suffix in (".iso", ".xiso"):
        with XdvdfsReader(path) as reader:
            entries = reader.list_files()
            best_rel, strip_prefix = _pick_xbe_candidate([e.rel_path for e in entries])
            if not best_rel:
                raise ValueError(f"La imagen '{path.name}' no contiene ningún .xbe.")
            xbe_bytes = reader.read_file(best_rel, max_bytes=65536)
            xbe_info = parse_xbe_metadata(xbe_bytes)
            iso_kind = "Redump/XGD1 ISO" if reader.base_offset != 0 else "XISO"
            return GameSourceInfo(
                source_path=path,
                format_kind="iso",
                format_label=f"Imagen {iso_kind} (offset 0x{reader.base_offset:X})",
                xbe_name=PurePosixPath(best_rel).name,
                xbe_info=xbe_info,
                file_count=len(entries),
                total_bytes=sum(e.size for e in entries),
                strip_prefix="",
            )

    if suffix == ".zip":
        with zipfile.ZipFile(path, "r") as zf:
            infos = [zi for zi in zf.infolist() if not zi.is_dir()]
            names = [zi.filename.replace("\\", "/") for zi in infos]
            best_rel, strip_prefix = _pick_xbe_candidate(names)
            if best_rel:
                with zf.open(best_rel, "r") as xf:
                    xbe_bytes = xf.read(65536)
                xbe_info = parse_xbe_metadata(xbe_bytes)
                if strip_prefix:
                    pref = strip_prefix + "/"
                    scoped = [zi for zi in infos if zi.filename.replace("\\", "/").startswith(pref)]
                else:
                    scoped = infos
                return GameSourceInfo(
                    source_path=path,
                    format_kind="zip_files",
                    format_label="Archivo .zip (archivos del juego)",
                    xbe_name=PurePosixPath(best_rel).name,
                    xbe_info=xbe_info,
                    file_count=len(scoped),
                    total_bytes=sum(zi.file_size for zi in scoped),
                    strip_prefix=strip_prefix,
                )

            iso_candidates = [zi for zi in infos if zi.filename.lower().endswith((".iso", ".xiso"))]
            if iso_candidates:
                iso_zi = max(iso_candidates, key=lambda z: z.file_size)
                return GameSourceInfo(
                    source_path=path,
                    format_kind="zip_iso",
                    format_label=f"Archivo .zip (contiene {PurePosixPath(iso_zi.filename).name})",
                    xbe_name="default.xbe",
                    xbe_info=None,
                    file_count=1,
                    total_bytes=iso_zi.file_size,
                    nested_iso_name=iso_zi.filename,
                )
            raise ValueError(f"El archivo '{path.name}' no contiene ningún .xbe ni imagen .iso/.xiso.")

    if suffix == ".7z":
        return _inspect_7z(path)

    raise ValueError(
        f"Formato no soportado ('{path.suffix or path.name}'). "
        "Usá una carpeta descomprimida, .iso, .xiso, .zip o .7z."
    )


def _copy_file_chunked(
    src: Path,
    dst: Path,
    copied_ref: List[int],
    total_bytes: int,
    rel_label: str,
    progress_cb: Optional[ProgressCallback],
    cancel_event: Optional[threading.Event],
) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    chunk_sz = 1024 * 1024
    with open(src, "rb") as sf, open(dst, "wb") as df:
        while True:
            _check_cancel(cancel_event)
            buf = sf.read(chunk_sz)
            if not buf:
                break
            df.write(buf)
            copied_ref[0] += len(buf)
            if progress_cb is not None:
                progress_cb(copied_ref[0], total_bytes, rel_label)
    if src.stat().st_size == 0 and progress_cb is not None:
        progress_cb(copied_ref[0], total_bytes, rel_label)


def extract_game_source(
    source_path: Path,
    dest_game_dir: Path,
    progress_cb: Optional[ProgressCallback] = None,
    log_cb: Optional[LogCallback] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[str, Optional[XbeInfo]]:
    """Copy or extract the game source into dest_game_dir, returning (xbe_name, xbe_info)."""
    info = inspect_game_source(source_path)
    dest_game_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_game_dir.resolve()

    if info.format_kind == "folder":
        src_root = source_path / info.strip_prefix if info.strip_prefix else source_path
        files_to_copy: List[Tuple[Path, str, int]] = []
        for root, _, files in os.walk(src_root):
            for fn in files:
                fp = Path(root) / fn
                rel = fp.relative_to(src_root).as_posix()
                files_to_copy.append((fp, rel, fp.stat().st_size))
        total = sum(sz for _, _, sz in files_to_copy)
        copied_ref = [0]
        if log_cb:
            log_cb(f"Copiando {len(files_to_copy)} archivos desde carpeta ({total / (1024 * 1024):.1f} MB)...")
        for fp, rel, _ in files_to_copy:
            _check_cancel(cancel_event)
            out_fp = (dest_game_dir / rel).resolve()
            if dest_resolved not in out_fp.parents and out_fp != dest_resolved:
                raise ValueError(f"Unsafe path: {rel}")
            _copy_file_chunked(fp, out_fp, copied_ref, total, rel, progress_cb, cancel_event)
        return info.xbe_name, info.xbe_info

    if info.format_kind == "iso":
        if log_cb:
            log_cb(f"Extrayendo XDVDFS desde {source_path.name} ({info.format_label})...")
        with XdvdfsReader(source_path) as reader:
            reader.extract_all(dest_game_dir, progress_cb=progress_cb, cancel_event=cancel_event)
        return info.xbe_name, info.xbe_info

    if info.format_kind == "zip_files":
        with zipfile.ZipFile(source_path, "r") as zf:
            infos = [zi for zi in zf.infolist() if not zi.is_dir()]
            pref = (info.strip_prefix + "/") if info.strip_prefix else ""
            scoped = [zi for zi in infos if not pref or zi.filename.replace("\\", "/").startswith(pref)]
            total = sum(zi.file_size for zi in scoped)
            copied = 0
            chunk_sz = 1024 * 1024
            if log_cb:
                log_cb(f"Extrayendo {len(scoped)} archivos desde {source_path.name}...")
            for zi in scoped:
                _check_cancel(cancel_event)
                rel = zi.filename.replace("\\", "/")
                if pref:
                    rel = rel[len(pref) :]
                parts = _safe_rel_parts(PurePosixPath(rel).parts)
                out_fp = (dest_game_dir / "/".join(parts)).resolve()
                if dest_resolved not in out_fp.parents and out_fp != dest_resolved:
                    raise ValueError(f"Unsafe zip path: {rel}")
                out_fp.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(zi, "r") as zsrc, open(out_fp, "wb") as dst:
                    while True:
                        _check_cancel(cancel_event)
                        buf = zsrc.read(chunk_sz)
                        if not buf:
                            break
                        dst.write(buf)
                        copied += len(buf)
                        if progress_cb is not None:
                            progress_cb(copied, total, "/".join(parts))
                if zi.file_size == 0 and progress_cb is not None:
                    progress_cb(copied, total, "/".join(parts))
        return info.xbe_name, info.xbe_info

    if info.format_kind == "7z_files":
        pref = (info.strip_prefix + "/") if info.strip_prefix else ""
        with open_7z(source_path) as zf:
            names = [f.filename for f in zf.list() if f.is_file and f.filename.startswith(pref)]
        for name in names:
            _resolve_member_path(dest_game_dir, name[len(pref) :])
        if log_cb:
            log_cb(f"Extrayendo {len(names)} archivos desde {source_path.name}...")
        extract_7z(
            source_path,
            lambda name: _resolve_member_path(dest_game_dir, name[len(pref) :]),
            targets=names,
            total_bytes=info.total_bytes,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )
        return info.xbe_name, info.xbe_info

    if info.format_kind in ("zip_iso", "7z_iso"):
        assert info.nested_iso_name is not None
        with tempfile.TemporaryDirectory(
            prefix="xefu_iso_", dir=_pick_temp_parent(info.total_bytes, dest_game_dir)
        ) as tmp:
            tmp_iso = Path(tmp) / "game.iso"
            if log_cb:
                log_cb(f"Descomprimiendo ISO interna '{info.nested_iso_name}' desde {source_path.suffix}...")
            if info.format_kind == "7z_iso":
                extract_7z(
                    source_path,
                    lambda _name: tmp_iso,
                    targets=[info.nested_iso_name],
                    total_bytes=info.total_bytes,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                )
            else:
                with zipfile.ZipFile(source_path, "r") as zf:
                    zi = zf.getinfo(info.nested_iso_name)
                    total = zi.file_size
                    copied = 0
                    with zf.open(zi, "r") as zsrc, open(tmp_iso, "wb") as dst:
                        while True:
                            _check_cancel(cancel_event)
                            buf = zsrc.read(2 * 1024 * 1024)
                            if not buf:
                                break
                            dst.write(buf)
                            copied += len(buf)
                            if progress_cb is not None:
                                progress_cb(copied, total, f"[ZIP] {PurePosixPath(info.nested_iso_name).name}")
            iso_info = inspect_game_source(tmp_iso)
            if log_cb:
                log_cb(f"Extrayendo archivos XDVDFS desde {PurePosixPath(info.nested_iso_name).name}...")
            with XdvdfsReader(tmp_iso) as reader:
                reader.extract_all(dest_game_dir, progress_cb=progress_cb, cancel_event=cancel_event)
            return iso_info.xbe_name, iso_info.xbe_info

    raise ValueError(f"Formato desconocido: {info.format_kind}")


def find_matching_configs(compat_source: Path, title_id_hex: str) -> List[str]:
    """Return matching Configs/*.bin filenames for a Title ID from a folder, .zip or .7z pack."""
    if not title_id_hex or not compat_source.exists():
        return []
    tid = title_id_hex.upper()
    matches: List[str] = []
    if compat_source.is_dir():
        cfg_dir = compat_source / "Configs"
        if not cfg_dir.is_dir():
            cfg_dir = compat_source / "Compatibility" / "Configs"
        if cfg_dir.is_dir():
            for p in sorted(cfg_dir.glob("*.bin")):
                if p.name.upper().startswith(tid):
                    matches.append(p.name)
    elif compat_source.suffix.lower() in (".zip", ".7z"):
        try:
            if compat_source.suffix.lower() == ".7z":
                with open_7z(compat_source) as sz:
                    names = sz.namelist()
            else:
                with zipfile.ZipFile(compat_source, "r") as zf:
                    names = zf.namelist()
        except (zipfile.BadZipFile, ValueError):
            names = []
        for name in sorted(names):
            norm = "/" + name.replace("\\", "/")
            if "/configs/" in norm.lower() and norm.lower().endswith(".bin"):
                base = PurePosixPath(norm).name
                if base.upper().startswith(tid):
                    matches.append(base)
    return matches


def list_windows_usb_drives() -> List[Dict[str, object]]:
    """List connected Windows removable/USB drives (plus external fixed drives != C:) with free space."""
    if os.name != "nt":
        return []
    kernel32 = ctypes.windll.kernel32
    mask = kernel32.GetLogicalDrives()
    drives: List[Dict[str, object]] = []
    for i in range(26):
        if not (mask & (1 << i)):
            continue
        letter = chr(ord("A") + i)
        root = f"{letter}:\\"
        dtype = kernel32.GetDriveTypeW(ctypes.c_wchar_p(root))
        # 2 = DRIVE_REMOVABLE (USB flash), 3 = DRIVE_FIXED (USB HDDs often report 3; exclude C:)
        if dtype != 2 and not (dtype == 3 and letter != "C"):
            continue
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        vol_buf = ctypes.create_unicode_buffer(261)
        ok = kernel32.GetVolumeInformationW(
            ctypes.c_wchar_p(root), vol_buf, len(vol_buf), None, None, None, None, 0
        )
        label = vol_buf.value.strip() if ok and vol_buf.value.strip() else ("USB" if dtype == 2 else "Disco")
        free_gb = usage.free / (1024 ** 3)
        total_gb = usage.total / (1024 ** 3)
        kind = "USB" if dtype == 2 else "Disco"
        drives.append(
            {
                "root": root,
                "letter": letter,
                "label": label,
                "kind": kind,
                "is_removable": dtype == 2,
                "free_gb": free_gb,
                "total_gb": total_gb,
                "display": f"{root} [{kind}] {label} ({free_gb:.1f} GB libres)",
            }
        )
    drives.sort(key=lambda d: (0 if d["is_removable"] else 1, d["letter"]))
    return drives
