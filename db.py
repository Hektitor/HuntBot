import os
import sqlite3

from config import DB_PATH

def open_db(db_path: str = DB_PATH, *, autocommit: bool = False) -> sqlite3.Connection:
    conn = sqlite3.connect(
        db_path,
        timeout=120.0,
        isolation_level=None if autocommit else "DEFERRED",
    )
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: str = DB_PATH) -> None:
    with open_db(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS conditions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                condition_id INTEGER NOT NULL,
                completed_by TEXT,
                UNIQUE(item_id, condition_id),
                FOREIGN KEY(item_id) REFERENCES items(id),
                FOREIGN KEY(condition_id) REFERENCES conditions(id)
            );
            CREATE TABLE IF NOT EXISTS hunt_steps (
                step_id INTEGER PRIMARY KEY AUTOINCREMENT,
                step_name TEXT NOT NULL UNIQUE,
                reset_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS archived_tests (
                step_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                condition_name TEXT NOT NULL,
                tested_by TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (step_id) REFERENCES hunt_steps(step_id)
            );
            """
        )
        # Keep lowercase 'none' consistent with norm_key()
        conn.execute("INSERT OR IGNORE INTO conditions (name) VALUES ('none');")
        conn.commit()


def vacuum_db(db_path: str = DB_PATH) -> None:
    # VACUUM cannot run inside an open transaction in sqlite3
    conn = open_db(db_path, autocommit=True)
    try:
        conn.execute("VACUUM;")
    finally:
        conn.close()

