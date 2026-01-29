"""SQLite storage helpers for Resonance Director."""

from __future__ import annotations

import sqlite3
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional

from resonance_director import config


def _connect() -> sqlite3.Connection:
    config.ensure_required_paths()
    conn = sqlite3.connect(str(config.RESONANCE_DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                start_ts REAL,
                end_ts REAL,
                created_at REAL,
                profile_path TEXT,
                muse_address TEXT,
                lsl_stream_name TEXT,
                ndjson_path TEXT,
                video_path TEXT,
                video_name TEXT,
                session_dir TEXT,
                session_number INTEGER,
                notes TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS state_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                ts REAL,
                rel_sec REAL,
                x REAL,
                q REAL,
                hce REAL,
                flow REAL,
                valid INTEGER
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS annotations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                ts REAL,
                rel_sec REAL,
                video_time REAL,
                note TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS peaks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                ts REAL,
                rel_sec REAL,
                video_time REAL,
                hce REAL,
                x REAL,
                q REAL,
                thumbnail_path TEXT
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_state_session ON state_summaries(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_peak_session ON peaks(session_id)")
        _ensure_session_columns(conn)
        _ensure_state_summary_columns(conn)
        conn.commit()


def _ensure_session_columns(conn: sqlite3.Connection) -> None:
    columns = {
        "created_at": "REAL",
        "video_name": "TEXT",
        "session_dir": "TEXT",
        "session_number": "INTEGER",
    }
    for name, col_type in columns.items():
        try:
            conn.execute(f"ALTER TABLE sessions ADD COLUMN {name} {col_type}")
        except sqlite3.OperationalError:
            continue


def _ensure_state_summary_columns(conn: sqlite3.Connection) -> None:
    columns = {
        "flow": "REAL",
    }
    for name, col_type in columns.items():
        try:
            conn.execute(f"ALTER TABLE state_summaries ADD COLUMN {name} {col_type}")
        except sqlite3.OperationalError:
            continue


def start_session(
    profile_path: str,
    muse_address: str,
    lsl_stream_name: Optional[str],
    ndjson_path: str,
    video_path: Optional[str] = None,
    video_name: Optional[str] = None,
    session_dir: Optional[str] = None,
    session_number: Optional[int] = None,
) -> str:
    session_id = str(uuid.uuid4())
    now = time.time()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO sessions (
                session_id, start_ts, end_ts, created_at,
                profile_path, muse_address, lsl_stream_name, ndjson_path,
                video_path, video_name, session_dir, session_number
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                now,
                None,
                now,
                profile_path,
                muse_address,
                lsl_stream_name,
                ndjson_path,
                video_path,
                video_name,
                session_dir,
                session_number,
            ),
        )
        conn.commit()
    return session_id


def end_session(session_id: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE sessions SET end_ts=? WHERE session_id=?", (time.time(), session_id))
        conn.commit()


def insert_state_summary(
    session_id: Optional[str],
    ts: float,
    rel_sec: float,
    x: Optional[float],
    q: Optional[float],
    hce: Optional[float],
    flow: Optional[float],
    valid: bool,
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO state_summaries (session_id, ts, rel_sec, x, q, hce, flow, valid)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, ts, rel_sec, x, q, hce, flow, 1 if valid else 0),
        )
        conn.commit()


def insert_annotation(
    session_id: Optional[str],
    ts: float,
    rel_sec: float,
    video_time: Optional[float],
    note: str,
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO annotations (session_id, ts, rel_sec, video_time, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, ts, rel_sec, video_time, note),
        )
        conn.commit()


def insert_peak(
    session_id: Optional[str],
    ts: float,
    rel_sec: float,
    video_time: Optional[float],
    hce: float,
    x: Optional[float],
    q: Optional[float],
    thumbnail_path: Optional[Path] = None,
) -> None:
    thumb = str(thumbnail_path) if thumbnail_path else None
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO peaks (session_id, ts, rel_sec, video_time, hce, x, q, thumbnail_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, ts, rel_sec, video_time, hce, x, q, thumb),
        )
        conn.commit()


def upsert_session_video(session_id: Optional[str], video_path: Optional[str]) -> None:
    if not session_id:
        return
    with _connect() as conn:
        conn.execute("UPDATE sessions SET video_path=? WHERE session_id=?", (video_path, session_id))
        conn.commit()


def update_session_dir(session_id: Optional[str], session_dir: Optional[str]) -> None:
    if not session_id:
        return
    with _connect() as conn:
        conn.execute("UPDATE sessions SET session_dir=? WHERE session_id=?", (session_dir, session_id))
        conn.commit()


def export_session_summary(session_id: Optional[str]) -> Dict[str, object]:
    if not session_id:
        return {}
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()
    return dict(row) if row else {}


def list_sessions(limit: int = 100) -> List[Dict[str, object]]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT session_id, start_ts, created_at, video_name, video_path, session_dir, session_number
            FROM sessions
            ORDER BY start_ts DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_session(session_id: str) -> Dict[str, object]:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
    return dict(row) if row else {}


__all__ = [
    "init_db",
    "start_session",
    "end_session",
    "insert_state_summary",
    "insert_annotation",
    "insert_peak",
    "upsert_session_video",
    "update_session_dir",
    "export_session_summary",
    "list_sessions",
    "get_session",
]
