from __future__ import annotations
import sqlite3
from contextlib import contextmanager
from app.config import DB_PATH


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _column_names(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS cameras (
          id INTEGER PRIMARY KEY,
          name TEXT NOT NULL,
          mount TEXT NOT NULL,
          rec_state TEXT NOT NULL DEFAULT '停录'
        );
        CREATE TABLE IF NOT EXISTS media_cards (
          id INTEGER PRIMARY KEY,
          camera_id INTEGER NOT NULL UNIQUE,
          label TEXT NOT NULL,
          slot_count INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS segments (
          id INTEGER PRIMARY KEY,
          camera_id INTEGER NOT NULL,
          slot_no INTEGER NOT NULL,
          seq INTEGER NOT NULL,
          state TEXT NOT NULL,
          frames INTEGER NOT NULL DEFAULT 0,
          index_state TEXT NOT NULL,
          opened_at TEXT,
          sealed_at TEXT,
          closure_attitude TEXT,
          closure_note TEXT,
          stopped_at TEXT
        );
        CREATE TABLE IF NOT EXISTS index_lines (
          id INTEGER PRIMARY KEY,
          segment_id INTEGER NOT NULL,
          state TEXT NOT NULL,
          at TEXT,
          closure_note TEXT
        );
        CREATE TABLE IF NOT EXISTS power_cuts (
          id INTEGER PRIMARY KEY,
          camera_id INTEGER NOT NULL,
          segment_id INTEGER,
          result TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS ring_rules (
          id INTEGER PRIMARY KEY,
          frames_per_seg INTEGER NOT NULL,
          full_policy TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS stop_receipts (
          id INTEGER PRIMARY KEY,
          camera_id INTEGER NOT NULL,
          segment_id INTEGER,
          op_id INTEGER,
          attitude TEXT NOT NULL,
          kind TEXT NOT NULL,
          frames INTEGER NOT NULL DEFAULT 0,
          sentence TEXT NOT NULL,
          at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS stop_ops (
          id INTEGER PRIMARY KEY,
          camera_id INTEGER NOT NULL,
          segment_id INTEGER,
          from_state TEXT NOT NULL,
          attitude TEXT NOT NULL,
          phase TEXT NOT NULL,
          fault TEXT,
          created_at TEXT NOT NULL,
          updated_at TEXT NOT NULL
        );
        """
    )
    # 轻量迁移：旧库补列（新库的 CREATE 已带这些列，这里全部幂等）。
    seg_cols = _column_names(conn, "segments")
    for col, ddl in (
        ("closure_attitude", "ALTER TABLE segments ADD COLUMN closure_attitude TEXT"),
        ("closure_note", "ALTER TABLE segments ADD COLUMN closure_note TEXT"),
        ("stopped_at", "ALTER TABLE segments ADD COLUMN stopped_at TEXT"),
    ):
        if col not in seg_cols:
            conn.execute(ddl)
    idx_cols = _column_names(conn, "index_lines")
    if "closure_note" not in idx_cols:
        conn.execute("ALTER TABLE index_lines ADD COLUMN closure_note TEXT")
