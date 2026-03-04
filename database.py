import sqlite3
import json
import logging
from datetime import datetime
from config import DB_PATH

logger = logging.getLogger(__name__)


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS voice_dumps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT DEFAULT (datetime('now')),
            file_id TEXT,
            duration INTEGER,
            transcription TEXT NOT NULL,
            raw_response TEXT
        );

        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dump_id INTEGER REFERENCES voice_dumps(id),
            created_at TEXT DEFAULT (datetime('now')),
            category TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT,
            tags TEXT DEFAULT '[]',
            is_active INTEGER DEFAULT 1,
            due_at TEXT,
            recurrence TEXT,
            next_due TEXT,
            last_sent TEXT,
            ping_count INTEGER DEFAULT 0,
            max_pings INTEGER DEFAULT 5
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
    """)
    # Migrations for existing DBs
    for col, definition in [("ping_count", "INTEGER DEFAULT 0"), ("max_pings", "INTEGER DEFAULT 5")]:
        try:
            conn.execute(f"ALTER TABLE items ADD COLUMN {col} {definition}")
            conn.commit()
        except Exception:
            pass  # Column already exists

    conn.commit()
    conn.close()
    logger.info("Database initialized")


def save_dump(file_id, duration, transcription, raw_response):
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO voice_dumps (file_id, duration, transcription, raw_response) VALUES (?, ?, ?, ?)",
        (file_id, duration, transcription, raw_response)
    )
    dump_id = cur.lastrowid
    conn.commit()
    conn.close()
    return dump_id


def save_items(dump_id, items):
    conn = get_conn()
    for item in items:
        conn.execute("""
            INSERT INTO items (dump_id, category, title, content, tags, due_at, recurrence, next_due)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            dump_id,
            item.get("category", "note"),
            item.get("title", ""),
            item.get("content", ""),
            json.dumps(item.get("tags", [])),
            item.get("due_at"),
            item.get("recurrence"),
            item.get("due_at"),  # next_due starts as due_at for one-time; recurrings will update
        ))
    conn.commit()
    conn.close()


def get_items_by_category(category, limit=20):
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM items WHERE category = ? AND is_active = 1 ORDER BY created_at DESC LIMIT ?",
        (category, limit)
    ).fetchall()
    conn.close()
    return rows


def search_items(query, limit=20):
    conn = get_conn()
    rows = conn.execute(
        """SELECT * FROM items WHERE is_active = 1
        AND (title LIKE ? OR content LIKE ? OR tags LIKE ?)
        ORDER BY created_at DESC LIMIT ?""",
        (f"%{query}%", f"%{query}%", f"%{query}%", limit)
    ).fetchall()
    conn.close()
    return rows


def get_due_reminders():
    conn = get_conn()
    now = datetime.now().isoformat()
    rows = conn.execute(
        """SELECT * FROM items
        WHERE category IN ('reminder', 'task')
        AND is_active = 1
        AND next_due IS NOT NULL
        AND next_due <= ?""",
        (now,)
    ).fetchall()
    conn.close()
    return rows


def mark_reminder_sent(item_id, next_due, deactivate=False):
    conn = get_conn()
    now = datetime.now().isoformat()
    if deactivate:
        conn.execute(
            "UPDATE items SET last_sent = ?, is_active = 0, ping_count = 0 WHERE id = ?",
            (now, item_id)
        )
    else:
        conn.execute(
            "UPDATE items SET last_sent = ?, next_due = ?, ping_count = ping_count + 1 WHERE id = ?",
            (now, next_due, item_id)
        )
    conn.commit()
    conn.close()


def get_category_counts():
    conn = get_conn()
    rows = conn.execute(
        "SELECT category, COUNT(*) as count FROM items WHERE is_active = 1 GROUP BY category ORDER BY count DESC"
    ).fetchall()
    conn.close()
    return rows


def mark_item_done(item_id):
    conn = get_conn()
    conn.execute("UPDATE items SET is_active = 0 WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()


def get_item(item_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    conn.close()
    return row


def save_setting(key, value):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()


def get_setting(key):
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else None
