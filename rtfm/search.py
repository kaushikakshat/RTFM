"""
rtfm/search.py
Hybrid search: SQL LIKE pre-filter  +  rapidfuzz re-ranking.

For --exact mode, only the SQL layer is used (faster, precise).
For fuzzy mode (default), a larger candidate pool is fetched from the DB
then each result is scored with fuzz.partial_ratio and re-ranked.
"""

from typing import Optional

from rapidfuzz import fuzz

from . import config, db


def search(
    query:     str            = "",
    category:  Optional[str] = None,
    technique: Optional[str] = None,
    tag:       Optional[str] = None,
    exact:     bool          = False,
    limit:     int           = 20,
) -> list[dict]:
    """
    Return up to *limit* matching command dicts.

    Parameters
    ----------
    query     : Free-text search string.
    category  : Filter by category (substring, case-insensitive).
    technique : Filter by technique (substring, case-insensitive).
    tag       : Filter by tag (substring, case-insensitive).
    exact     : If True, use only SQL LIKE matching (no fuzzy scoring).
    limit     : Maximum number of results to return.
    """
    threshold = int(config.get("fuzzy_threshold") or 60)

    cat  = category  or ""
    tech = technique or ""
    tg   = tag       or ""

    # ── Exact / no-query mode: pure SQL ──────────────────────────────────────
    if exact or not query:
        results = db.search_db(
            query=query, category=cat, technique=tech, tag=tg,
            limit=limit,
        )
        return results

    # ── Fuzzy mode ────────────────────────────────────────────────────────────
    # 1. Broad SQL pre-filter (returns up to 500 candidates)
    candidates = db.search_db(
        query=query, category=cat, technique=tech, tag=tg,
        limit=500,
    )

    # 2. If too few candidates from SQL, widen to all rows matching cat/tech/tag
    if len(candidates) < 15:
        candidates = db.search_db(
            query="", category=cat, technique=tech, tag=tg,
            limit=2000,
        )

    if not candidates:
        return []

    # 3. Score each candidate
    q_lower = query.lower()

    def _score(cmd: dict) -> int:
        haystack = " ".join(filter(None, [
            cmd.get("title",       ""),
            cmd.get("command",     ""),
            cmd.get("description", ""),
            cmd.get("tags",        ""),
        ])).lower()
        # partial_ratio handles substring matches well; WRatio handles
        # transpositions and out-of-order words.
        return max(
            fuzz.partial_ratio(q_lower, haystack),
            fuzz.WRatio(q_lower, haystack),
        )

    scored = [(cmd, _score(cmd)) for cmd in candidates]
    scored = [(cmd, s) for cmd, s in scored if s >= threshold]
    scored.sort(key=lambda x: x[1], reverse=True)

    return [cmd for cmd, _ in scored[:limit]]
