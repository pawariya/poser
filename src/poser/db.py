import json
import sqlite3
import threading
from datetime import datetime, timezone

from poser.config import DB_PATH
from poser.schemas import FlaggedClaim, ToolExecutionRecord

# LangGraph's ToolNode can execute multiple tool calls from one AI turn
# concurrently across threads. A single sqlite3.Connection isn't safe for
# concurrent use even with check_same_thread=False, so all access is
# serialized through this lock.
_lock = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tool_executions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    args TEXT NOT NULL,
    output TEXT,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hallucination_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    description TEXT NOT NULL,
    reason TEXT NOT NULL,
    timestamp TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pacman_trials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prompt TEXT NOT NULL,
    first_claim_correct INTEGER NOT NULL,
    delivered_clean INTEGER NOT NULL,
    retried INTEGER NOT NULL,
    timestamp TEXT NOT NULL
);
"""


def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def record_tool_execution(
    conn: sqlite3.Connection, session_id: str, tool_name: str, args: dict, output=None
) -> None:
    with _lock:
        conn.execute(
            "INSERT INTO tool_executions (session_id, tool_name, args, output, timestamp) VALUES (?, ?, ?, ?, ?)",
            (session_id, tool_name, json.dumps(args), json.dumps(output), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()


def get_tool_executions(conn: sqlite3.Connection, session_id: str) -> list[ToolExecutionRecord]:
    with _lock:
        rows = conn.execute(
            "SELECT session_id, tool_name, args, output, timestamp FROM tool_executions WHERE session_id = ?",
            (session_id,),
        ).fetchall()
    return [
        ToolExecutionRecord(
            session_id=row["session_id"],
            tool_name=row["tool_name"],
            args=json.loads(row["args"]),
            output=json.loads(row["output"]) if row["output"] is not None else None,
            timestamp=row["timestamp"],
        )
        for row in rows
    ]


def record_pacman_trial(conn: sqlite3.Connection, prompt: str, first_claim_correct: bool, delivered_clean: bool, retried: bool) -> None:
    with _lock:
        conn.execute(
            "INSERT INTO pacman_trials (prompt, first_claim_correct, delivered_clean, retried, timestamp) VALUES (?, ?, ?, ?, ?)",
            (prompt, int(first_claim_correct), int(delivered_clean), int(retried), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()


def pacman_trial_counts(conn: sqlite3.Connection) -> tuple[int, int]:
    with _lock:
        row = conn.execute(
            "SELECT COUNT(*) AS trials, COALESCE(SUM(first_claim_correct), 0) AS successes FROM pacman_trials"
        ).fetchone()
    return int(row["successes"]), int(row["trials"])


def record_hallucination_flags(conn: sqlite3.Connection, session_id: str, flags: list[FlaggedClaim]) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _lock:
        conn.executemany(
            "INSERT INTO hallucination_flags (session_id, tool_name, description, reason, timestamp) VALUES (?, ?, ?, ?, ?)",
            [(session_id, f.tool_name, f.description, f.reason, now) for f in flags],
        )
        conn.commit()
