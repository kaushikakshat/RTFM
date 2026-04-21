"""
rtfm/db.py
SQLite-backed storage for commands, bookmarks, and history.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import config


# ── Connection helper ─────────────────────────────────────────────────────────

@contextmanager
def _conn():
    db_path = config.get("db_path")
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


# ── Schema ────────────────────────────────────────────────────────────────────

_SCHEMA = """
CREATE TABLE IF NOT EXISTS commands (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL,
    command     TEXT    NOT NULL,
    description TEXT    DEFAULT '',
    category    TEXT    DEFAULT '',
    technique   TEXT    DEFAULT '',
    tags        TEXT    DEFAULT '',
    page        INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS bookmarks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    command_id  INTEGER NOT NULL UNIQUE,
    created_at  TEXT    NOT NULL,
    FOREIGN KEY (command_id) REFERENCES commands(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    command_id  INTEGER NOT NULL,
    viewed_at   TEXT    NOT NULL,
    FOREIGN KEY (command_id) REFERENCES commands(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_cmd_category  ON commands(category);
CREATE INDEX IF NOT EXISTS idx_cmd_technique ON commands(technique);
"""


def init_db() -> None:
    """Create tables if they don't exist yet."""
    config.init_dirs()
    with _conn() as con:
        con.executescript(_SCHEMA)


def is_initialized() -> bool:
    """Return True if the database has at least one command row."""
    db_path = config.get("db_path")
    if not Path(db_path).exists():
        return False
    try:
        with _conn() as con:
            row = con.execute("SELECT COUNT(*) FROM commands").fetchone()
            return row[0] > 0
    except sqlite3.OperationalError:
        return False


# ── Commands ──────────────────────────────────────────────────────────────────

def clear_commands() -> None:
    with _conn() as con:
        con.execute("DELETE FROM commands")


def insert_commands(entries: list[dict]) -> None:
    with _conn() as con:
        con.executemany(
            """INSERT INTO commands (title, command, description, category, technique, tags, page)
               VALUES (:title, :command, :description, :category, :technique, :tags, :page)""",
            entries,
        )


def get_command(command_id: int) -> Optional[dict]:
    with _conn() as con:
        row = con.execute("SELECT * FROM commands WHERE id = ?", (command_id,)).fetchone()
        return dict(row) if row else None


def get_categories() -> list[str]:
    with _conn() as con:
        rows = con.execute(
            "SELECT DISTINCT category FROM commands WHERE category != '' ORDER BY category"
        ).fetchall()
        return [r[0] for r in rows]


def get_techniques(category: Optional[str] = None) -> list[tuple[str, str]]:
    with _conn() as con:
        if category:
            rows = con.execute(
                "SELECT DISTINCT category, technique FROM commands "
                "WHERE category = ? AND technique != '' ORDER BY technique",
                (category,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT DISTINCT category, technique FROM commands "
                "WHERE technique != '' ORDER BY category, technique"
            ).fetchall()
        return [(r[0], r[1]) for r in rows]


def search_db(
    query: str = "",
    category: str = "",
    technique: str = "",
    tag: str = "",
    limit: int = 200,
) -> list[dict]:
    """SQL-level search with LIKE filtering."""
    conditions: list[str] = []
    params: list = []

    if query:
        conditions.append(
            "(title LIKE ? OR command LIKE ? OR description LIKE ? OR tags LIKE ?)"
        )
        q = f"%{query}%"
        params.extend([q, q, q, q])
    if category:
        conditions.append("LOWER(category) LIKE ?")
        params.append(f"%{category.lower()}%")
    if technique:
        conditions.append("LOWER(technique) LIKE ?")
        params.append(f"%{technique.lower()}%")
    if tag:
        conditions.append("LOWER(tags) LIKE ?")
        params.append(f"%{tag.lower()}%")

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = f"SELECT * FROM commands {where} ORDER BY category, technique LIMIT ?"
    params.append(limit)

    with _conn() as con:
        rows = con.execute(sql, params).fetchall()
        return [dict(r) for r in rows]


# ── Bookmarks ─────────────────────────────────────────────────────────────────

def add_bookmark(command_id: int) -> bool:
    """Return False if already bookmarked."""
    try:
        with _conn() as con:
            con.execute(
                "INSERT INTO bookmarks (command_id, created_at) VALUES (?, ?)",
                (command_id, datetime.now().isoformat()),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def remove_bookmark(command_id: int) -> bool:
    with _conn() as con:
        cur = con.execute("DELETE FROM bookmarks WHERE command_id = ?", (command_id,))
        return cur.rowcount > 0


def is_bookmarked(command_id: int) -> bool:
    with _conn() as con:
        return (
            con.execute(
                "SELECT 1 FROM bookmarks WHERE command_id = ?", (command_id,)
            ).fetchone()
            is not None
        )


def get_bookmarks() -> list[dict]:
    with _conn() as con:
        rows = con.execute(
            """SELECT c.*, b.created_at AS bookmarked_at
               FROM commands c
               JOIN bookmarks b ON c.id = b.command_id
               ORDER BY b.created_at DESC"""
        ).fetchall()
        return [dict(r) for r in rows]


# ── History ───────────────────────────────────────────────────────────────────

def add_history(command_id: int) -> None:
    limit = int(config.get("history_limit") or 50)
    with _conn() as con:
        con.execute(
            "INSERT INTO history (command_id, viewed_at) VALUES (?, ?)",
            (command_id, datetime.now().isoformat()),
        )
        # Trim to configured limit
        con.execute(
            """DELETE FROM history
               WHERE id NOT IN (
                   SELECT id FROM history ORDER BY viewed_at DESC LIMIT ?
               )""",
            (limit,),
        )


def get_history(limit: int = 20) -> list[dict]:
    with _conn() as con:
        rows = con.execute(
            """SELECT c.*, h.viewed_at
               FROM commands c
               JOIN history h ON c.id = h.command_id
               ORDER BY h.viewed_at DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def clear_history() -> None:
    with _conn() as con:
        con.execute("DELETE FROM history")
