"""
rtfm/parser.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RTFM v2 PDF parser — ground-up rewrite based on direct PDF inspection.

The book is entirely table-based. Each page contains one or more
pdfplumber tables whose first row is always a header cell.

Table types found in the PDF
─────────────────────────────
  1-col   ['TITLE']              then ['content block'] rows
           → code scripts, checklists, reference blocks

  2-col   ['TITLE', None]        then ['command', 'description'] rows
       OR  ['COL_A', 'COL_B']    then data rows (no title row)
           → standard command / reference tables

  3-col   [dump, 'TITLE', None]  then [None, 'command', 'description'] rows
           → tables where pdfplumber detects an extra left column
             that is a text-dump of the whole table; real data is
             in cols 1 and 2.

  4-col   same as 3-col with an extra overflow column on the right
           → e.g. PowerShell oneliner tables

  ≥5-col  decorative numbering rows inside larger tables
           → skipped entirely

Chapter & section detection
────────────────────────────
  Chapter title pages have ALL text coloured red and contain no tables.
  Section headers are 30 pt black small-caps text. Both are garbled by
  the PDF font's encoding. Names are hardcoded by page number based on
  direct inspection of the PDF.

Parse range: pages 16–194.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

try:
    import pdfplumber
except ImportError:
    pdfplumber = None  # type: ignore

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn

console = Console()

# ── Page-range constants ────────────────────────────────────────────────────

FIRST_CONTENT_PAGE = 16   # OSINT chapter
LAST_CONTENT_PAGE  = 194  # Tradecraft Concerns ends here

# ── Hardcoded chapter map (start page → category name) ─────────────────────

CHAPTER_MAP: list[tuple[int, str]] = [
    (13,  "Using the RTFM"),
    (16,  "OSINT"),
    (20,  "Windows"),
    (72,  "Mac OS"),
    (80,  "*Nix"),
    (119, "Networking"),
    (132, "Technologies"),
    (146, "Tools"),
    (164, "Programming"),
    (183, "Tips & Tricks"),
    (191, "Tradecraft Concerns"),
]

# ── Hardcoded section map (first page → section name) ──────────────────────

SECTION_MAP: list[tuple[int, str]] = [
    (14,  "RTFM How-To"),
    (17,  "Network"),
    (18,  "OSINT Resources"),
    (21,  "Windows OS Details"),
    (30,  "Windows System Enumeration"),
    (45,  "Windows Active Directory"),
    (47,  "Domain and User Enumeration"),
    (59,  "User Level Persistence"),
    (61,  "System Level Persistence"),
    (64,  "Windows Scripting"),
    (69,  "Privilege Escalation"),
    (73,  "Mac OS Details"),
    (75,  "Mac OS System Enumeration"),
    (81,  "Linux OS Details"),
    (85,  "Linux System Enumeration"),
    (93,  "Linux File Manipulation"),
    (96,  "Linux Persistence"),
    (98,  "Linux Scripting"),
    (104, "Linux Toolbox"),
    (117, "Solaris OS"),
    (120, "Common Ports"),
    (124, "IPv4"),
    (127, "IPv6"),
    (128, "Networking Commands"),
    (133, "Wireless"),
    (138, "Web"),
    (143, "Databases"),
    (147, "Nmap"),
    (150, "Wireshark"),
    (152, "Netcat"),
    (153, "Metasploit"),
    (160, "Ettercap"),
    (162, "Password Cracking"),
    (165, "ASCII & Regex"),
    (171, "Python"),
    (182, "Perl"),
    (184, "Tips & Tricks Techniques"),
    (189, "Tunneling"),
    (192, "Tradecraft Concerns"),
]


# ── Lookup helper ─────────────────────────────────────────────────────────────

def _lookup(sorted_map: list[tuple[int, str]], page: int) -> str:
    """Return the name whose start_page is the highest value <= *page*."""
    result = ""
    for start_page, name in sorted_map:
        if start_page <= page:
            result = name
        else:
            break
    return result


# ── Text cleaning ─────────────────────────────────────────────────────────────

def _clean(text: Optional[str]) -> str:
    """Normalise whitespace in a table cell value."""
    if not text:
        return ""
    # Collapse newlines to single space
    t = re.sub(r"\n+", " ", text)
    # Collapse runs of spaces/tabs
    t = re.sub(r"[ \t]{2,}", " ", t)
    return t.strip()


# ── Page-type detection ───────────────────────────────────────────────────────

def _is_chapter_page(page) -> bool:
    """
    True when the page is a chapter title page.
    These pages have ALL visible text coloured red (1.0, 0.0, 0.0) and
    contain no tables.
    """
    chars = [c for c in page.chars if c.get("text", "").strip()]
    if not chars:
        return False
    return all(c.get("non_stroking_color") == (1.0, 0.0, 0.0) for c in chars)


# ── Title extraction from row 0 ───────────────────────────────────────────────

def _extract_title(row: list) -> str:
    """
    Extract the table title from row[0] based on column count.

    1-col  row[0][0]  is always the title.
    2-col  row[0][0]  when row[0][1] is None/blank  (standard header row)
           ""         when row[0][1] has content     (column-name row, no title)
    3-col  row[0][1]  (col 0 is a full-table text dump; col 1 = title)
    4-col  row[0][1]  (same pattern, col 3 = overflow)
    5+col  ""         (decorative; skip)
    """
    n = len(row)
    if n == 1:
        return _clean(row[0])
    if n == 2:
        if not row[1] or not row[1].strip():
            return _clean(row[0])
        return ""  # column-name row ('PORT #', 'SERVICE') — no title embedded
    if n in (3, 4):
        return _clean(row[1]) if row[1] else ""
    return ""


# Regex for a command-like first token: starts with -, /, <, or a known CLI char
_CMD_START = re.compile(r'^[\-/<$#%\\]|^[a-z]')

def _looks_like_header(title: str) -> bool:
    """
    Return True when *title* looks like a proper table header rather than a
    continuation row from a cross-page table split.

    A valid header:
      - Is at least 2 characters long
      - Does not end with '?' (that's a checklist item)
      - Does not start with a command character (-, /, <, lowercase letter…)
      - Is not a long prose sentence (> 8 words suggests content, not a title)
    """
    if not title or len(title) < 2:
        return False
    if title.endswith("?"):
        return False
    if _CMD_START.match(title):
        return False
    if len(title.split()) > 8:
        return False
    return True


# ── Entry factory ─────────────────────────────────────────────────────────────

def _entry(title: str, command: str, description: str,
           category: str, technique: str, page: int) -> dict:
    return {
        "title":       title or technique or category,
        "command":     command,
        "description": description,
        "category":    category,
        "technique":   technique,
        "tags":        "",
        "page":        page,
    }


# ── Table parsing strategies ──────────────────────────────────────────────────

def _parse_1col(table: list[list], title: str,
                category: str, technique: str, page: int) -> list[dict]:
    """
    1-column tables: code blocks, checklists, reference lists.
    All content rows after the header are joined and stored as one entry.
    """
    parts: list[str] = []
    for row in table[1:]:
        cell = _clean(row[0]) if row and row[0] else ""
        if cell and cell != title:
            parts.append(cell)
    if not parts:
        return []
    return [_entry(title, "\n".join(parts), "", category, technique, page)]


def _parse_2col(table: list[list], title: str,
                category: str, technique: str, page: int) -> list[dict]:
    """
    2-column tables: ['command', 'description'] rows.
    *title* may be empty when the header row was a column-name row; in
    that case the section name (*technique*) is used as the title.
    """
    effective_title = title or technique
    entries: list[dict] = []
    for row in table[1:]:
        if not row or len(row) < 1:
            continue
        cmd  = _clean(row[0])
        desc = _clean(row[1]) if len(row) > 1 and row[1] else ""
        if not cmd:
            continue
        # Skip rows that are just a repeated title/header
        if cmd.upper() == effective_title.upper():
            continue
        entries.append(_entry(effective_title, cmd, desc, category, technique, page))
    return entries


def _parse_3col(table: list[list], title: str,
                category: str, technique: str, page: int) -> list[dict]:
    """
    3 or 4-column tables — two patterns:

    A) Dump pattern (most common):
       row[0][0] is a large text dump of the whole table content.
       Real data: col 1 = command, col 2 = description in rows 1+.

    B) Pure data table (Windows version lists, etc.):
       row[0] has normal column-header values ('ID', 'VERSION', …).
       Each data row is stored with all values joined.
    """
    row0     = table[0]
    n_cols   = len(row0)
    dump_cell = row0[0] or ""

    # Pattern A: col 0 of row 0 is a large block with newlines
    if "\n" in dump_cell and len(dump_cell) > 60:
        entries: list[dict] = []
        for row in table[1:]:
            if not row or len(row) < 2:
                continue
            cmd  = _clean(row[1]) if row[1] else ""
            desc = _clean(row[2]) if n_cols >= 3 and len(row) >= 3 and row[2] else ""
            if not cmd or cmd.upper() == title.upper():
                continue
            entries.append(_entry(title, cmd, desc, category, technique, page))
        return entries

    # Pattern B: pure data table
    headers = [_clean(c) for c in row0 if c]
    entries = []
    for row in table[1:]:
        vals = [_clean(c) for c in row if c]
        if not vals:
            continue
        cmd = " | ".join(
            f"{h}: {v}" for h, v in zip(headers, vals) if v
        )
        if cmd:
            entries.append(
                _entry(title or technique, cmd, "", category, technique, page)
            )
    return entries


# ── Main parser class ─────────────────────────────────────────────────────────

class RTFMParser:
    """Parse an RTFM v2 PDF and return a list of command-entry dicts
    compatible with ``db.insert_commands()``."""

    def __init__(self, debug: bool = False) -> None:
        if pdfplumber is None:
            raise ImportError(
                "pdfplumber is required.  Install with: pip install pdfplumber"
            )
        self.debug = debug

    # ── Public ────────────────────────────────────────────────────────────────

    def parse(self, pdf_path: str) -> list[dict]:
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        all_entries: list[dict] = []
        # Tracks the most recent valid title so cross-page table
        # continuations can inherit it instead of misreading the first
        # content row as a title.
        self._last_title: str = ""

        with pdfplumber.open(str(path)) as pdf:
            total_pages = len(pdf.pages)
            start_idx   = FIRST_CONTENT_PAGE - 1
            end_idx     = min(LAST_CONTENT_PAGE, total_pages)
            page_range  = range(start_idx, end_idx)

            with Progress(
                SpinnerColumn(),
                TextColumn("[bold green]Parsing RTFM v2 PDF..."),
                BarColumn(),
                TaskProgressColumn(),
                TextColumn(f"of {len(page_range)} pages"),
                console=console,
                transient=True,
            ) as prog:
                task = prog.add_task("parse", total=len(page_range))

                for idx in page_range:
                    page_num = idx + 1
                    page     = pdf.pages[idx]

                    # Chapter title pages carry no table data; reset title
                    if _is_chapter_page(page):
                        if self.debug:
                            console.print(
                                f"[bold red]P{page_num}[/bold red] CHAPTER TITLE — skip"
                            )
                        self._last_title = ""
                        prog.advance(task)
                        continue

                    tables = page.extract_tables()
                    if not tables:
                        prog.advance(task)
                        continue

                    category  = _lookup(CHAPTER_MAP, page_num)
                    technique = _lookup(SECTION_MAP,  page_num)

                    for table in tables:
                        entries = self._dispatch(table, page_num, category, technique)
                        all_entries.extend(entries)

                    prog.advance(task)

        return self._deduplicate(all_entries)

    # ── Internal ──────────────────────────────────────────────────────────────

    def _dispatch(self, table: list[list], page: int,
                  category: str, technique: str) -> list[dict]:
        """Route a single table to the correct parsing strategy."""
        if not table or not table[0]:
            return []

        n_cols = len(table[0])

        # Skip decorative numbering rows (5+ cols: ASCII table, shadow fields…)
        if n_cols >= 5:
            if self.debug:
                console.print(
                    f"[dim]P{page}: skip {n_cols}-col decorative table[/dim]"
                )
            return []

        raw_title = _extract_title(table[0])

        # Cross-page table continuation: the first row looks like a content
        # cell rather than a proper header. Reuse the previous table's title
        # and treat row[0] as a regular data row.
        if _looks_like_header(raw_title):
            title = raw_title
            self._last_title = title
            data_table = table          # row[0] is the header, skip it normally
        else:
            # No valid header — this is a continuation table.
            # Prepend a synthetic header row so the sub-parsers work uniformly.
            title = self._last_title or technique
            # Re-insert a synthetic header matching the column structure
            synthetic_header = [title] + [None] * (n_cols - 1)
            data_table = [synthetic_header] + table  # table already has content in row[0]

        if self.debug:
            console.print(
                f"[cyan]P{page}[/cyan] {n_cols}c "
                f"[yellow]{title[:45] or '(no title)'}[/yellow] "
                f"rows={len(data_table)}"
                + (" [dim](continuation)[/dim]" if data_table is not table else "")
            )

        if n_cols == 1:
            return _parse_1col(data_table, title, category, technique, page)
        if n_cols == 2:
            return _parse_2col(data_table, title, category, technique, page)
        return _parse_3col(data_table, title, category, technique, page)

    @staticmethod
    def _deduplicate(entries: list[dict]) -> list[dict]:
        """Remove entries with identical command text (case-insensitive)."""
        seen: set[str] = set()
        unique: list[dict] = []
        for e in entries:
            key = e["command"].strip().lower()
            if key and key not in seen:
                seen.add(key)
                unique.append(e)
        return unique
