"""Shared SQLite helpers for the inventory service and the web app."""
import sqlite3
import time

DB_PATH = "inventory.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    slot  INTEGER UNIQUE,          -- home slot on the shelf
    tag   TEXT UNIQUE              -- BLE name of the tag on the item
);
CREATE TABLE IF NOT EXISTS slots (
    slot  INTEGER PRIMARY KEY,
    state TEXT NOT NULL,           -- 'empty', 'occupied' or 'unknown'
    since REAL NOT NULL            -- when the slot got this state
);
CREATE TABLE IF NOT EXISTS loans (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id        INTEGER NOT NULL REFERENCES items(id),
    user           TEXT NOT NULL,  -- member ID only, no names
    out_at         REAL NOT NULL,
    due_at         REAL NOT NULL,
    returned_at    REAL,           -- NULL while the item is on loan
    return_checked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    ts    REAL NOT NULL,
    topic TEXT NOT NULL,
    data  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       REAL NOT NULL,
    kind     TEXT NOT NULL,        -- taken_without_checkout, return_not_happened, wrong_slot
    item_id  INTEGER,
    slot     INTEGER,
    message  TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0
);
"""

# TODO: change to the items you use. (id, name, home slot, BLE tag name)
ITEMS = [
    (1, "Hammer", 1, "TOOL-01"),
    (2, "Cordless drill", 2, "TOOL-02"),
    (3, "Tape measure", 3, "TOOL-03"),
]


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init():
    conn = connect()
    with conn:
        conn.execute("PRAGMA journal_mode=WAL")  # lets the web app and the service use the file at once
        conn.executescript(SCHEMA)
        conn.executemany("INSERT OR IGNORE INTO items VALUES (?, ?, ?, ?)", ITEMS)
        conn.executemany("INSERT OR IGNORE INTO slots VALUES (?, 'unknown', ?)",
                         [(item[2], time.time()) for item in ITEMS])
    conn.close()


def active_loan(conn, item_id):
    return conn.execute("SELECT * FROM loans WHERE item_id = ? AND returned_at IS NULL",
                        (item_id,)).fetchone()


def add_alert(conn, kind, item_id, slot, message, after=None):
    """Store an alert and return it as a dict, or return None if it is a repeat.

    A repeat is an unresolved alert of the same kind for the same item, or one
    created after the time `after`.
    """
    now = time.time()
    after = now if after is None else after
    repeat = conn.execute(
        "SELECT 1 FROM alerts WHERE kind = ? AND item_id IS ? AND (resolved = 0 OR ts > ?)",
        (kind, item_id, after)).fetchone()
    if repeat:
        return None
    cur = conn.execute("INSERT INTO alerts (ts, kind, item_id, slot, message) VALUES (?, ?, ?, ?, ?)",
                       (now, kind, item_id, slot, message))
    return {"id": cur.lastrowid, "ts": now, "kind": kind, "item_id": item_id,
            "slot": slot, "message": message}
