#!/usr/bin/env python3
"""ConsoleMods Original Xbox compatibility database: mirror sync, HTML import, Title ID matching, and XeFu recommender."""

from __future__ import annotations

import difflib
import json
import os
import re
import sys
import tempfile
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_xefu

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = ROOT_DIR / "data"

CONSOLEMODS_COMPAT_URL = "https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List"
CONSOLEMODS_XEFU_URL = "https://consolemods.org/wiki/Xbox_360:Xenon_Fusion_Emulator"

MIRROR_COMPAT_URL = (
    "https://raw.githubusercontent.com/portellam/xbox-and-xbox-360-title-data/master/"
    "databases/json/consolemods.org_xbox_360_original_xbox_games_compatibility_list_table_6.json"
)
MIRROR_MOBCAT_URL = (
    "https://raw.githubusercontent.com/portellam/xbox-and-xbox-360-title-data/master/"
    "databases/json/MobCat's_Original_Xbox_Title_ID_Database.json"
)

XEFU_COLUMNS: Tuple[str, ...] = ("1", "1_1", "2", "3", "5", "6", "7", "7b", "19", "21a", "21b", "21c")

XEFU_PRIORITY_ORDER: Tuple[str, ...] = (
    "config_loader_xefu7.xex",
    "xefu7.xex",
    "xefu2021c.xex",
    "xefu2021b.xex",
    "xefu2021a.xex",
    "xefu2019.xex",
    "xefu7b.xex",
    "xefu6.xex",
    "xefu5.xex",
    "xefu3.xex",
    "xefu2.xex",
    "xefu1_1.xex",
    "xefu.xex",
)


@dataclass(frozen=True)
class StatusMeta:
    key: str
    rank: int
    bg: Tuple[str, str]  # (light, dark) pill background
    fg: str
    label_en: str
    label_es: str
    short_en: str
    short_es: str

    def get_label(self, lang: str = "en") -> str:
        return self.label_es if lang == "es" else self.label_en

    def get_short(self, lang: str = "en") -> str:
        return self.short_es if lang == "es" else self.short_en


STATUS_META: Dict[str, StatusMeta] = {
    "official": StatusMeta(
        key="official",
        rank=5,
        bg=("#1d4ed8", "#2563eb"),
        fg="#ffffff",
        label_en="Officially Supported",
        label_es="Soporte oficial",
        short_en="Official",
        short_es="Oficial",
    ),
    "playable": StatusMeta(
        key="playable",
        rank=4,
        bg=("#15803d", "#16a34a"),
        fg="#ffffff",
        label_en="Playable",
        label_es="Jugable",
        short_en="Playable",
        short_es="Jugable",
    ),
    "ingame": StatusMeta(
        key="ingame",
        rank=3,
        bg=("#b45309", "#d97706"),
        fg="#ffffff",
        label_en="In-Game (Issues)",
        label_es="In-Game (Con fallos)",
        short_en="In-Game",
        short_es="In-Game",
    ),
    "menus": StatusMeta(
        key="menus",
        rank=2,
        bg=("#c2410c", "#ea580c"),
        fg="#ffffff",
        label_en="Menus Only",
        label_es="Solo menús",
        short_en="Menus",
        short_es="Menús",
    ),
    "unplayable": StatusMeta(
        key="unplayable",
        rank=1,
        bg=("#b91c1c", "#dc2626"),
        fg="#ffffff",
        label_en="Unplayable",
        label_es="Injugable",
        short_en="Unplayable",
        short_es="Injugable",
    ),
    "untested": StatusMeta(
        key="untested",
        rank=0,
        bg=("#4b5563", "#4b5563"),
        fg="#ffffff",
        label_en="Untested",
        label_es="Sin probar",
        short_en="Untested",
        short_es="Sin probar",
    ),
    "unknown": StatusMeta(
        key="unknown",
        rank=-1,
        bg=("#6b7280", "#374151"),
        fg="#ffffff",
        label_en="Not in List",
        label_es="Sin coincidencia",
        short_en="Unknown",
        short_es="Desconocido",
    ),
}


def get_status_meta(status: str) -> StatusMeta:
    return STATUS_META.get(status, STATUS_META["unknown"])


def normalize_status(raw: str) -> str:
    """Normalize ConsoleMods table cell values into canonical status keys."""
    s = re.sub(r"\s+", " ", (raw or "").strip().lower())
    if not s or s in ("?", "-", "n/a", "untested", "unknown", "sin probar"):
        return "untested"
    if "official" in s:
        return "official"
    if "unplayable" in s or "broken" in s or "doesn't boot" in s or "crash" in s:
        return "unplayable"
    if "playable" in s:
        return "playable"
    if "in-game" in s or "ingame" in s or "in game" in s:
        return "ingame"
    if "menu" in s or "intro" in s or "title screen" in s:
        return "menus"
    return "untested"


def _strip_diacritics(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


_REGION_TAG_RE = re.compile(
    r"\((?:usa|europe|japan|world|ntsc|pal|en(?:,[a-z]{2})*|rev\s*\d+|v\d[^)]*|disc\s*\d+|beta|sample)\)|\[[^\]]+\]",
    re.IGNORECASE,
)


def normalize_title(name: str, strip_all_parens: bool = False) -> str:
    """Normalize a game title for robust cross-database matching."""
    s = _strip_diacritics(name or "").lower()
    if strip_all_parens:
        s = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", s)
    else:
        s = _REGION_TAG_RE.sub(" ", s)
    s = s.replace("&", " and ")
    s = re.sub(r"['’`™®©]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _strip_leading_article(norm: str) -> str:
    return norm[4:] if norm.startswith("the ") else norm


@dataclass
class CompatEntry:
    name: str
    statuses: Dict[str, str]
    tested_by: str = ""
    known_issues: str = ""
    _norm: str = field(default="", init=False, repr=False)
    _norm_bare: str = field(default="", init=False, repr=False)
    _tokens: frozenset = field(default_factory=frozenset, init=False, repr=False)

    def __post_init__(self) -> None:
        self._norm = normalize_title(self.name, strip_all_parens=False)
        self._norm_bare = _strip_leading_article(normalize_title(self.name, strip_all_parens=True))
        self._tokens = frozenset(self._norm_bare.split()) if self._norm_bare else frozenset()

    def status_for_column(self, col: str) -> str:
        return self.statuses.get(col, "untested")

    def status_for_profile(self, filename: str) -> str:
        prof = patch_xefu.PROFILE_BY_NAME.get(filename)
        if not prof or not prof.compat_key:
            return "unknown"
        return self.statuses.get(prof.compat_key, "untested")

    def best_status(self) -> str:
        best_key = "untested"
        best_rank = -1
        for col in XEFU_COLUMNS:
            st = self.statuses.get(col, "untested")
            rk = get_status_meta(st).rank
            if rk > best_rank:
                best_rank = rk
                best_key = st
        return best_key

    def best_column(self) -> Optional[str]:
        best_col: Optional[str] = None
        best_rank = 0
        for prof in patch_xefu.XEFU_PROFILES:
            if not prof.compat_key:
                continue
            st = self.statuses.get(prof.compat_key, "untested")
            rk = get_status_meta(st).rank
            if rk > best_rank:
                best_rank = rk
                best_col = prof.compat_key
        return best_col


@dataclass
class CompatMatch:
    entry: Optional[CompatEntry]
    confidence: float
    method: str  # "title_id", "xbe_title", "filename", "manual", "none"
    matched_via: str
    candidates: List[Tuple[CompatEntry, float]]
    title_id_info: Optional[Dict[str, str]] = None


@dataclass
class XefuRecommendation:
    recommended_filename: str
    recommended_status: str
    reason_key: str
    best_overall_filename: str
    best_overall_status: str
    is_available_in_pack: bool
    alternatives: List[Tuple[str, str, bool]]  # [(filename, status, is_available)]
    overall_status: str


class _ConsoleModsHtmlParser(HTMLParser):
    """Parse saved ConsoleMods Xbox 360 Original Xbox Compatibility List HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: List[List[List[Tuple[str, str]]]] = []
        self._in_table = False
        self._table_depth = 0
        self._in_row = False
        self._in_cell = False
        self._cur_table: List[List[Tuple[str, str]]] = []
        self._cur_row: List[Tuple[str, str]] = []
        self._cell_chunks: List[str] = []
        self._cell_hints: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "table":
            if not self._in_table:
                self._in_table = True
                self._table_depth = 1
                self._cur_table = []
            else:
                self._table_depth += 1
        elif self._in_table and self._table_depth == 1:
            if t == "tr":
                self._in_row = True
                self._cur_row = []
            elif t in ("th", "td") and self._in_row:
                self._in_cell = True
                self._cell_chunks = []
                self._cell_hints = [
                    attr_map.get("style", ""),
                    attr_map.get("class", ""),
                    attr_map.get("title", ""),
                ]
            elif self._in_cell and t == "img":
                alt = attr_map.get("alt") or attr_map.get("title") or ""
                if alt:
                    self._cell_chunks.append(" " + alt + " ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "table" and self._in_table:
            self._table_depth -= 1
            if self._table_depth <= 0:
                self._in_table = False
                if self._cur_table:
                    self.tables.append(self._cur_table)
                self._cur_table = []
        elif self._in_table and self._table_depth == 1:
            if t in ("th", "td") and self._in_cell:
                txt = re.sub(r"\s+", " ", "".join(self._cell_chunks)).strip()
                hint = " ".join(self._cell_hints)
                self._cur_row.append((txt, hint))
                self._in_cell = False
            elif t == "tr" and self._in_row:
                if self._cur_row:
                    self._cur_table.append(self._cur_row)
                self._in_row = False

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cell_chunks.append(data)


def _status_from_cell(text: str, hint: str) -> str:
    st = normalize_status(text)
    if st != "untested":
        return st
    h = (hint or "").lower()
    if "official" in h:
        return "official"
    # MediaWiki color heuristics used on ConsoleMods compatibility tables (check exact/word tokens to avoid #00f matching #00ff00)
    if re.search(r"(?:#0000ff|#2563eb|#1d4ed8|#00f(?![0-9a-f])|\b(?:blue|deepskyblue|dodgerblue)\b|rgb\(\s*0,\s*0,\s*255\s*\))", h):
        return "official"
    if re.search(r"(?:#00ff00|#008000|#16a34a|#15803d|#0f0(?![0-9a-f])|\b(?:lime|lightgreen|green)\b|rgb\(\s*0,\s*(?:255|128),\s*0\s*\))", h):
        return "playable"
    if re.search(r"(?:#ffff00|#d97706|#b45309|#ff0(?![0-9a-f])|\b(?:yellow|gold)\b|rgb\(\s*255,\s*255,\s*0\s*\))", h):
        return "ingame"
    if re.search(r"(?:#ffa500|#ea580c|\b(?:orange|darkorange)\b|rgb\(\s*255,\s*165,\s*0\s*\))", h):
        return "menus"
    if re.search(r"(?:#ff0000|#dc2626|#b91c1c|#f00(?![0-9a-f])|\b(?:red|crimson|tomato)\b|rgb\(\s*255,\s*0,\s*0\s*\))", h):
        return "unplayable"
    return "untested"


def _map_html_header_to_col(hdr: str) -> Optional[str]:
    h = re.sub(r"\s+", " ", hdr.strip().lower()).replace("xefu", "").strip()
    aliases = {
        "1": "1",
        "1.0": "1",
        "v1": "1",
        "1_1": "1_1",
        "1.1": "1_1",
        "2": "2",
        "3": "3",
        "5": "5",
        "6": "6",
        "7": "7",
        "7b": "7b",
        "19": "19",
        "2019": "19",
        "21a": "21a",
        "2021a": "21a",
        "21b": "21b",
        "2021b": "21b",
        "21c": "21c",
        "2021c": "21c",
    }
    if h in aliases:
        return aliases[h]
    for k, v in aliases.items():
        if re.fullmatch(rf"(?:xefu\s*)?{re.escape(k)}", hdr.strip().lower()):
            return v
    return None


def parse_consolemods_html(html_text: str) -> List[CompatEntry]:
    """Extract compatibility rows from a saved ConsoleMods wiki HTML page."""
    parser = _ConsoleModsHtmlParser()
    parser.feed(html_text)
    best_entries: List[CompatEntry] = []

    for table in parser.tables:
        if len(table) < 2:
            continue
        header_row = [txt for txt, _ in table[0]]
        name_idx: Optional[int] = None
        tested_idx: Optional[int] = None
        issues_idx: Optional[int] = None
        col_indices: Dict[int, str] = {}

        for idx, hdr in enumerate(header_row):
            low = hdr.strip().lower()
            if name_idx is None and any(k in low for k in ("name", "title", "game")):
                name_idx = idx
            elif "tested" in low:
                tested_idx = idx
            elif "issue" in low or "note" in low:
                issues_idx = idx
            else:
                mapped = _map_html_header_to_col(hdr)
                if mapped:
                    col_indices[idx] = mapped

        if name_idx is None or len(col_indices) < 4:
            continue

        entries: List[CompatEntry] = []
        for row in table[1:]:
            if len(row) <= name_idx:
                continue
            name = row[name_idx][0].strip()
            if not name:
                continue
            statuses: Dict[str, str] = {c: "untested" for c in XEFU_COLUMNS}
            for idx, col_key in col_indices.items():
                if idx < len(row):
                    statuses[col_key] = _status_from_cell(row[idx][0], row[idx][1])
            tested_by = row[tested_idx][0].strip() if tested_idx is not None and tested_idx < len(row) else ""
            issues = row[issues_idx][0].strip() if issues_idx is not None and issues_idx < len(row) else ""
            if issues.lower() == "none":
                issues = ""
            entries.append(CompatEntry(name=name, statuses=statuses, tested_by=tested_by, known_issues=issues))

        if len(entries) > len(best_entries):
            best_entries = entries

    if not best_entries:
        raise ValueError(
            "No compatibility table with XeFu columns was found in the HTML file. "
            "Save the full ConsoleMods Original Xbox Games Compatibility List page as HTML."
        )
    return best_entries


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + "_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _raw_rows_to_entries(raw_rows: List[Dict[str, Any]]) -> List[CompatEntry]:
    entries: List[CompatEntry] = []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("Name") or row.get("name") or "").strip()
        if not name:
            continue
        statuses_in = row.get("statuses")
        if isinstance(statuses_in, dict):
            statuses = {c: normalize_status(str(statuses_in.get(c, "untested"))) for c in XEFU_COLUMNS}
        else:
            statuses = {c: normalize_status(str(row.get(c, "untested"))) for c in XEFU_COLUMNS}
        tested_by = str(row.get("Tested By") or row.get("tested_by") or "").strip()
        issues = str(row.get("Known Issues") or row.get("known_issues") or "").strip()
        if issues.lower() == "none":
            issues = ""
        if tested_by.lower() == "unknown":
            tested_by = ""
        entries.append(CompatEntry(name=name, statuses=statuses, tested_by=tested_by, known_issues=issues))
    return entries


def _build_title_id_index(raw_mobcat: Any) -> Dict[str, Dict[str, str]]:
    """Compress MobCat's Title ID list into {TID_HEX: {full_name, title_name, aka, region}}."""
    if isinstance(raw_mobcat, dict) and all(isinstance(v, dict) for v in raw_mobcat.values()):
        # Already indexed cache format
        out: Dict[str, Dict[str, str]] = {}
        for tid, info in raw_mobcat.items():
            out[tid.upper()] = {
                "full_name": str(info.get("full_name", "")),
                "title_name": str(info.get("title_name", "")),
                "aka": str(info.get("aka", "")),
                "region": str(info.get("region", "")),
            }
        return out

    if not isinstance(raw_mobcat, list):
        return {}

    index: Dict[str, Dict[str, str]] = {}
    for item in raw_mobcat:
        if not isinstance(item, dict):
            continue
        tid = str(item.get("Title_ID") or "").strip().upper()
        if not tid:
            continue
        full_name = str(item.get("Full_Name") or "").strip()
        title_name = str(item.get("Title_Name") or "").strip()
        aka = str(item.get("AKA") or "").strip()
        region = str(item.get("Region") or "").strip()
        if tid not in index:
            index[tid] = {
                "full_name": full_name,
                "title_name": title_name,
                "aka": aka,
                "region": region,
            }
        else:
            # Prefer non-empty AKA / longer full_name across regional duplicates
            if aka and not index[tid]["aka"]:
                index[tid]["aka"] = aka
            if len(full_name) > len(index[tid]["full_name"]):
                index[tid]["full_name"] = full_name
    return index


class CompatDatabase:
    """Offline-cached ConsoleMods compatibility database + MobCat Title ID matcher."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.compat_cache_path = self.data_dir / "consolemods_compat.json"
        self.mobcat_cache_path = self.data_dir / "mobcat_titleids.json"
        self.entries: List[CompatEntry] = []
        self.title_id_map: Dict[str, Dict[str, str]] = {}
        self.updated_at: str = ""
        self.source: str = ""

    @property
    def is_loaded(self) -> bool:
        return len(self.entries) > 0

    def load_from_cache(self) -> bool:
        """Load cached compatibility and MobCat Title ID JSONs from data_dir."""
        loaded_compat = False
        if self.compat_cache_path.is_file():
            try:
                raw = json.loads(self.compat_cache_path.read_text(encoding="utf-8"))
                if isinstance(raw, dict) and isinstance(raw.get("entries"), list):
                    self.entries = _raw_rows_to_entries(raw["entries"])
                    self.updated_at = str(raw.get("updated_at") or "")
                    self.source = str(raw.get("source") or "Cache")
                    loaded_compat = len(self.entries) > 0
                elif isinstance(raw, list):
                    self.entries = _raw_rows_to_entries(raw)
                    self.updated_at = ""
                    self.source = "Cache"
                    loaded_compat = len(self.entries) > 0
            except Exception:
                self.entries = []

        if self.mobcat_cache_path.is_file():
            try:
                raw_tid = json.loads(self.mobcat_cache_path.read_text(encoding="utf-8"))
                self.title_id_map = _build_title_id_index(raw_tid)
            except Exception:
                self.title_id_map = {}

        return loaded_compat

    def _save_entries_to_cache(self, entries: List[CompatEntry], source: str) -> None:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        payload = {
            "source": source,
            "updated_at": now,
            "entries": [
                {
                    "name": e.name,
                    "statuses": e.statuses,
                    "tested_by": e.tested_by,
                    "known_issues": e.known_issues,
                }
                for e in entries
            ],
        }
        _atomic_write_json(self.compat_cache_path, payload)
        self.entries = entries
        self.updated_at = now
        self.source = source

    def download_from_mirror(self, timeout: int = 20) -> int:
        """Download ConsoleMods snapshot + MobCat Title IDs from the open GitHub mirror and cache them."""
        headers = {"User-Agent": "XeFu-USB-Patcher/1.1"}
        req_compat = urllib.request.Request(MIRROR_COMPAT_URL, headers=headers)
        with urllib.request.urlopen(req_compat, timeout=timeout) as resp:
            raw_compat = json.loads(resp.read().decode("utf-8"))
        entries = _raw_rows_to_entries(raw_compat if isinstance(raw_compat, list) else [])
        if not entries:
            raise ValueError("Downloaded compatibility mirror JSON is empty or invalid.")

        # Try downloading MobCat Title ID database as well (optional enhancement; keep compat even if this fails)
        try:
            req_tid = urllib.request.Request(MIRROR_MOBCAT_URL, headers=headers)
            with urllib.request.urlopen(req_tid, timeout=timeout) as resp:
                raw_tid = json.loads(resp.read().decode("utf-8"))
            tid_index = _build_title_id_index(raw_tid)
            if tid_index:
                _atomic_write_json(self.mobcat_cache_path, tid_index)
                self.title_id_map = tid_index
        except Exception:
            pass

        self._save_entries_to_cache(entries, "GitHub mirror (portellam / ConsoleMods)")
        return len(entries)

    def import_consolemods_html(self, html_path: Path) -> int:
        """Import a locally saved ConsoleMods Original Xbox Compatibility List HTML page."""
        text = html_path.read_text(encoding="utf-8", errors="replace")
        entries = parse_consolemods_html(text)
        self._save_entries_to_cache(entries, f"ConsoleMods HTML ({html_path.name})")
        return len(entries)

    def _score_pair(self, query_norm: str, query_bare: str, query_tokens: frozenset, entry: CompatEntry) -> float:
        if not query_bare or not entry._norm_bare:
            return 0.0
        if query_norm and query_norm == entry._norm:
            return 1.0
        if query_bare == entry._norm_bare:
            return 0.98

        # Sequenced similarity on normalized bare title
        seq_ratio = difflib.SequenceMatcher(None, query_bare, entry._norm_bare).ratio()

        # Token Jaccard similarity
        if query_tokens and entry._tokens:
            inter = len(query_tokens & entry._tokens)
            union = len(query_tokens | entry._tokens)
            jaccard = inter / union if union else 0.0
        else:
            jaccard = 0.0

        score = 0.65 * seq_ratio + 0.35 * jaccard

        # Meaningful substring containment bonus (avoid short word false positives)
        shorter, longer = (
            (query_bare, entry._norm_bare) if len(query_bare) <= len(entry._norm_bare) else (entry._norm_bare, query_bare)
        )
        if len(shorter) >= 6 and shorter in longer:
            ratio_len = len(shorter) / len(longer)
            if ratio_len >= 0.55:
                score = max(score, 0.80 + 0.14 * ratio_len)

        return min(score, 0.95)

    def match_game(
        self,
        title_id_hex: Optional[str] = None,
        xbe_title: Optional[str] = None,
        source_name: Optional[str] = None,
    ) -> CompatMatch:
        """Match an Original Xbox game using Title ID (via MobCat), XBE Title Name, and filename."""
        tid_clean = (title_id_hex or "").strip().upper()
        tid_info = self.title_id_map.get(tid_clean) if tid_clean else None

        if not self.entries:
            return CompatMatch(
                entry=None,
                confidence=0.0,
                method="none",
                matched_via="",
                candidates=[],
                title_id_info=tid_info,
            )

        queries: List[Tuple[str, str]] = []
        if tid_info:
            for field_name in ("full_name", "title_name", "aka"):
                val = (tid_info.get(field_name) or "").strip()
                if val:
                    queries.append((val, "title_id"))
        if xbe_title and xbe_title.strip():
            queries.append((xbe_title.strip(), "xbe_title"))
        if source_name and source_name.strip():
            queries.append((source_name.strip(), "filename"))

        if not queries:
            return CompatMatch(None, 0.0, "none", "", [], tid_info)

        # Evaluate each query and keep highest confidence score per entry
        best_per_entry: Dict[int, Tuple[CompatEntry, float, str, str]] = {}
        for q_raw, method in queries:
            q_norm = normalize_title(q_raw, strip_all_parens=False)
            q_bare = _strip_leading_article(normalize_title(q_raw, strip_all_parens=True))
            if not q_bare:
                continue
            q_tokens = frozenset(q_bare.split())
            for idx, entry in enumerate(self.entries):
                sc = self._score_pair(q_norm, q_bare, q_tokens, entry)
                # Slight tie-break bonus for Title ID lookup over raw filename
                prev = best_per_entry.get(idx)
                if prev is None or sc > prev[1] or (sc == prev[1] and method == "title_id" and prev[2] != "title_id"):
                    best_per_entry[idx] = (entry, sc, method, q_raw)

        ranked = sorted(best_per_entry.values(), key=lambda x: x[1], reverse=True)
        top_candidates = [(e, sc) for e, sc, _, _ in ranked[:5]]

        if ranked and ranked[0][1] >= 0.72:
            best_entry, best_score, best_method, via = ranked[0]
            return CompatMatch(
                entry=best_entry,
                confidence=best_score,
                method=best_method,
                matched_via=via,
                candidates=top_candidates,
                title_id_info=tid_info,
            )

        return CompatMatch(
            entry=None,
            confidence=ranked[0][1] if ranked else 0.0,
            method="none",
            matched_via="",
            candidates=top_candidates,
            title_id_info=tid_info,
        )

    def recommend_xefu(
        self,
        entry: Optional[CompatEntry],
        available_xefu: Optional[Dict[str, bool]] = None,
        has_community_config: bool = False,
    ) -> XefuRecommendation:
        """Select the best XeFu executable and gather viable alternatives for a game entry."""
        has_pack_info = bool(available_xefu and any(available_xefu.values()))

        def is_avail(fn: str) -> bool:
            return True if not has_pack_info else bool(available_xefu.get(fn, False))

        if entry is None:
            default_fn = "config_loader_xefu7.xex"
            if has_pack_info and not is_avail(default_fn):
                for fn in XEFU_PRIORITY_ORDER:
                    if is_avail(fn):
                        default_fn = fn
                        break
            return XefuRecommendation(
                recommended_filename=default_fn,
                recommended_status="unknown",
                reason_key="rec_reason_default",
                best_overall_filename=default_fn,
                best_overall_status="unknown",
                is_available_in_pack=is_avail(default_fn),
                alternatives=[],
                overall_status="unknown",
            )

        overall_status = entry.best_status()
        priority_index = {fn: i for i, fn in enumerate(XEFU_PRIORITY_ORDER)}

        def sort_key(fn: str) -> Tuple[int, int, int]:
            st = entry.status_for_profile(fn)
            rk = get_status_meta(st).rank
            # Bonus when Configs\*.bin matches and profile supports config loader on viable XeFu 7
            cfg_bonus = 1 if (has_community_config and fn == "config_loader_xefu7.xex" and rk >= 3) else 0
            return (-rk, -cfg_bonus, priority_index.get(fn, 999))

        ranked_all = sorted(XEFU_PRIORITY_ORDER, key=sort_key)
        best_overall_fn = ranked_all[0]
        best_overall_st = entry.status_for_profile(best_overall_fn)

        rec_fn = best_overall_fn
        if has_pack_info and not is_avail(best_overall_fn):
            avail_candidates = [fn for fn in ranked_all if is_avail(fn)]
            if avail_candidates:
                best_avail = avail_candidates[0]
                if get_status_meta(entry.status_for_profile(best_avail)).rank >= 2:
                    rec_fn = best_avail

        rec_st = entry.status_for_profile(rec_fn)
        rec_avail = is_avail(rec_fn)

        if has_community_config and rec_fn == "config_loader_xefu7.xex" and get_status_meta(rec_st).rank >= 3:
            reason_key = "rec_reason_config"
        elif rec_st == "official":
            reason_key = "rec_reason_official"
        elif rec_st == "playable":
            reason_key = "rec_reason_playable"
        elif rec_st == "ingame":
            reason_key = "rec_reason_ingame"
        elif rec_st == "menus":
            reason_key = "rec_reason_menus"
        elif rec_st == "unplayable":
            reason_key = "rec_reason_unplayable"
        else:
            reason_key = "rec_reason_untested"

        # Build concise list of viable alternatives (different from rec_fn)
        min_alt_rank = 3 if get_status_meta(best_overall_st).rank >= 3 else 2
        seen_compat_keys = {patch_xefu.PROFILE_BY_NAME[rec_fn].compat_key}
        alternatives: List[Tuple[str, str, bool]] = []
        for fn in ranked_all:
            if fn == rec_fn:
                continue
            prof = patch_xefu.PROFILE_BY_NAME[fn]
            st = entry.status_for_profile(fn)
            rk = get_status_meta(st).rank
            if rk < min_alt_rank:
                continue
            # Avoid showing both config_loader_xefu7 and xefu7 in compact alternatives line
            if prof.compat_key in seen_compat_keys:
                continue
            seen_compat_keys.add(prof.compat_key)
            alternatives.append((fn, st, is_avail(fn)))

        return XefuRecommendation(
            recommended_filename=rec_fn,
            recommended_status=rec_st,
            reason_key=reason_key,
            best_overall_filename=best_overall_fn,
            best_overall_status=best_overall_st,
            is_available_in_pack=rec_avail,
            alternatives=alternatives,
            overall_status=overall_status,
        )

    def search(self, query: str = "", status_filter: str = "all") -> List[CompatEntry]:
        """Filter compatibility entries by normalized substring and optional best status."""
        q_bare = _strip_leading_article(normalize_title(query, strip_all_parens=True)) if query.strip() else ""
        q_tokens = q_bare.split() if q_bare else []
        results: List[CompatEntry] = []
        for entry in self.entries:
            if status_filter != "all" and entry.best_status() != status_filter:
                continue
            if q_bare:
                if q_bare not in entry._norm_bare and not all(tok in entry._norm_bare for tok in q_tokens):
                    continue
            results.append(entry)
        return results
