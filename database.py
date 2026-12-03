"""SQLite storage layer: leads, chat logs and automation logs."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from src.config import DATA_DIR, DB_PATH

LEAD_STATUSES = ["New", "Contacted", "Qualified", "Converted", "Closed"]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def get_conn(db_path=None):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path or DB_PATH), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path=None) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT,
                interest TEXT,
                message TEXT,
                source TEXT DEFAULT 'form',
                score INTEGER DEFAULT 0,
                category TEXT DEFAULT 'Cold',
                status TEXT DEFAULT 'New',
                auto_reply TEXT
            );
            CREATE TABLE IF NOT EXISTS chat_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                session_id TEXT,
                user_message TEXT,
                bot_response TEXT,
                provider TEXT,
                lead_intent INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS automation_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                lead_id INTEGER,
                step TEXT,
                status TEXT,
                detail TEXT
            );
            """
        )


# ----------------------------- leads -----------------------------
def add_lead(lead: Dict[str, Any], db_path=None) -> int:
    with get_conn(db_path) as conn:
        cur = conn.execute(
            """INSERT INTO leads (created_at, name, email, phone, interest, message, source, score, category, status, auto_reply)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                _now(),
                lead.get("name", ""),
                lead.get("email", ""),
                lead.get("phone", ""),
                lead.get("interest", ""),
                lead.get("message", ""),
                lead.get("source", "form"),
                int(lead.get("score", 0)),
                lead.get("category", "Cold"),
                "New",
                lead.get("auto_reply", ""),
            ),
        )
        return int(cur.lastrowid)


def update_lead_fields(lead_id: int, db_path=None, **fields) -> None:
    allowed = {"score", "category", "status", "auto_reply"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return
    sets = ", ".join(f"{k}=?" for k in fields)
    with get_conn(db_path) as conn:
        conn.execute(f"UPDATE leads SET {sets} WHERE id=?", (*fields.values(), int(lead_id)))


def get_leads(db_path=None) -> pd.DataFrame:
    with get_conn(db_path) as conn:
        return pd.read_sql_query("SELECT * FROM leads ORDER BY id DESC", conn)


def email_exists(email: str, db_path=None) -> bool:
    with get_conn(db_path) as conn:
        row = conn.execute("SELECT 1 FROM leads WHERE lower(email)=lower(?) LIMIT 1", (email,)).fetchone()
        return row is not None


# ----------------------------- chat logs -----------------------------
def add_chat_log(session_id: str, user_message: str, bot_response: str, provider: str, lead_intent: bool, db_path=None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_logs (created_at, session_id, user_message, bot_response, provider, lead_intent) VALUES (?,?,?,?,?,?)",
            (_now(), session_id, user_message, bot_response, provider, 1 if lead_intent else 0),
        )


def get_chat_logs(db_path=None) -> pd.DataFrame:
    with get_conn(db_path) as conn:
        return pd.read_sql_query("SELECT * FROM chat_logs ORDER BY id DESC", conn)


# ----------------------------- automation logs -----------------------------
def add_automation_log(lead_id: Optional[int], step: str, status: str, detail: str = "", db_path=None) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            "INSERT INTO automation_logs (created_at, lead_id, step, status, detail) VALUES (?,?,?,?,?)",
            (_now(), lead_id, step, status, detail),
        )


def get_automation_logs(db_path=None) -> pd.DataFrame:
    with get_conn(db_path) as conn:
        return pd.read_sql_query("SELECT * FROM automation_logs ORDER BY id DESC", conn)


# ----------------------------- stats -----------------------------
def get_stats(db_path=None) -> Dict[str, int]:
    with get_conn(db_path) as conn:
        q = lambda sql: int(conn.execute(sql).fetchone()[0])
        return {
            "total_leads": q("SELECT COUNT(*) FROM leads"),
            "hot_leads": q("SELECT COUNT(*) FROM leads WHERE category='Hot'"),
            "chat_messages": q("SELECT COUNT(*) FROM chat_logs"),
            "chat_lead_intents": q("SELECT COUNT(*) FROM chat_logs WHERE lead_intent=1"),
            "automation_runs": q("SELECT COUNT(*) FROM automation_logs"),
        }
