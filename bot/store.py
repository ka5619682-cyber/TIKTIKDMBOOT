"""SQLite storage: tokens, conversations, messages, orders."""
import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS tokens (
  business_id TEXT PRIMARY KEY, access_token TEXT, refresh_token TEXT,
  expires_at REAL, refresh_expires_at REAL);
CREATE TABLE IF NOT EXISTS messages (
  message_id TEXT PRIMARY KEY, conversation_id TEXT, role TEXT, text TEXT,
  ts REAL, answered INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, ts);
CREATE TABLE IF NOT EXISTS conversations (
  conversation_id TEXT PRIMARY KEY, business_id TEXT, customer TEXT,
  state TEXT DEFAULT '{}', paused_until REAL DEFAULT 0, order_id INTEGER);
CREATE TABLE IF NOT EXISTS orders (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT, created_at REAL,
  payload TEXT, pushed INTEGER DEFAULT 0, push_error TEXT);
"""


def _connect():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DATA_DIR / "bot.db", timeout=10)
    con.row_factory = sqlite3.Row
    return con


@contextmanager
def db():
    con = _connect()
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init():
    with db() as con:
        con.executescript(SCHEMA)


# tokens
def save_token(business_id, access_token, refresh_token, expires_in, refresh_expires_in):
    now = time.time()
    with db() as con:
        con.execute(
            "INSERT OR REPLACE INTO tokens VALUES (?,?,?,?,?)",
            (business_id, access_token, refresh_token, now + expires_in, now + refresh_expires_in),
        )


def get_token(business_id=None):
    with db() as con:
        if business_id:
            return con.execute("SELECT * FROM tokens WHERE business_id=?", (business_id,)).fetchone()
        return con.execute("SELECT * FROM tokens LIMIT 1").fetchone()


# messages
def add_message(message_id, conversation_id, role, text, ts=None) -> bool:
    """Insert; returns False if this message_id was already seen (webhook retry)."""
    with db() as con:
        cur = con.execute(
            "INSERT OR IGNORE INTO messages(message_id, conversation_id, role, text, ts, answered) VALUES (?,?,?,?,?,?)",
            (message_id, conversation_id, role, text, ts or time.time(), 1 if role == "assistant" else 0),
        )
        return cur.rowcount == 1


def history(conversation_id, limit=40):
    with db() as con:
        rows = con.execute(
            "SELECT role, text, ts FROM messages WHERE conversation_id=? ORDER BY ts DESC LIMIT ?",
            (conversation_id, limit),
        ).fetchall()
    return list(reversed(rows))


def last_customer_ts(conversation_id):
    with db() as con:
        r = con.execute(
            "SELECT MAX(ts) m FROM messages WHERE conversation_id=? AND role='user'", (conversation_id,)
        ).fetchone()
    return r["m"] or 0


def mark_answered(conversation_id):
    with db() as con:
        con.execute("UPDATE messages SET answered=1 WHERE conversation_id=? AND role='user'", (conversation_id,))


def has_unanswered(conversation_id):
    with db() as con:
        r = con.execute(
            "SELECT 1 FROM messages WHERE conversation_id=? AND role='user' AND answered=0 LIMIT 1",
            (conversation_id,),
        ).fetchone()
    return r is not None


# conversations
def get_conv(conversation_id, business_id=None, customer=None):
    with db() as con:
        con.execute(
            "INSERT OR IGNORE INTO conversations(conversation_id, business_id, customer) VALUES (?,?,?)",
            (conversation_id, business_id, customer),
        )
        r = con.execute("SELECT * FROM conversations WHERE conversation_id=?", (conversation_id,)).fetchone()
    d = dict(r)
    d["state"] = json.loads(d["state"] or "{}")
    return d


def save_state(conversation_id, state):
    with db() as con:
        con.execute(
            "UPDATE conversations SET state=? WHERE conversation_id=?",
            (json.dumps(state, ensure_ascii=False), conversation_id),
        )


def pause(conversation_id, hours):
    with db() as con:
        con.execute(
            "UPDATE conversations SET paused_until=? WHERE conversation_id=?",
            (time.time() + hours * 3600, conversation_id),
        )


# orders
def create_order(conversation_id, payload) -> int:
    with db() as con:
        cur = con.execute(
            "INSERT INTO orders(conversation_id, created_at, payload) VALUES (?,?,?)",
            (conversation_id, time.time(), json.dumps(payload, ensure_ascii=False)),
        )
        oid = cur.lastrowid
        con.execute("UPDATE conversations SET order_id=? WHERE conversation_id=?", (oid, conversation_id))
    return oid


def mark_pushed(order_id, ok, error=None):
    with db() as con:
        con.execute("UPDATE orders SET pushed=?, push_error=? WHERE id=?", (1 if ok else 0, error, order_id))


def list_orders(limit=500):
    with db() as con:
        return con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
