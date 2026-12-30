"""Private simulator state shared by TOs; not an IN or an MCP endpoint."""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


class Rejected(ValueError):
    """The simulator rejected a request without changing state."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(path: str) -> sqlite3.Connection:
    # Opening existing state only: TOs cannot accidentally initialize new worlds.
    uri = Path(path).resolve().as_uri() + "?mode=rw"
    con = sqlite3.connect(uri, uri=True, timeout=3.0)
    con.row_factory = sqlite3.Row
    return con


def initialize(path: str, position: int = 0, obstacle: int = 5) -> None:
    if type(position) is not int or type(obstacle) is not int or not 0 <= position < obstacle:
        raise Rejected("Expected an integer position strictly before the obstacle")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    # This operation is operator-only and never called by IN or a TO.
    con = sqlite3.connect(p)
    try:
        with con:
            con.execute(
                """CREATE TABLE IF NOT EXISTS world (
                singleton INTEGER PRIMARY KEY CHECK (singleton=1),
                position INTEGER NOT NULL CHECK (position>=0),
                obstacle INTEGER NOT NULL CHECK (obstacle>position),
                revision INTEGER NOT NULL CHECK (revision>=0))"""
            )
            con.execute(
                "INSERT INTO world VALUES (1,?,?,0)", (position, obstacle)
            )
    finally:
        con.close()


def _read(con: sqlite3.Connection) -> sqlite3.Row:
    row = con.execute("SELECT position, obstacle, revision FROM world WHERE singleton=1").fetchone()
    if row is None:
        raise Rejected("Simulator not initialized")
    return row


def observe(path: str) -> dict:
    con = connect(path)
    try:
        row = _read(con)
        return {
            "position": row["position"],
            "obstacle_distance": row["obstacle"] - row["position"],
            "revision": row["revision"],
            "observed_at": now(),
            "unit": "cell",
        }
    finally:
        con.close()


def move(path: str, steps: int, observed_revision: int) -> dict:
    # Independent simulator constraints; not inferred by, or delegated to, IN.
    if type(steps) is not int or not 1 <= steps <= 2:
        raise Rejected("Movement must be 1 or 2 cells")
    if type(observed_revision) is not int or observed_revision < 0:
        raise Rejected("Invalid observation revision")
    con = connect(path)
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            row = _read(con)
            if row["revision"] != observed_revision:
                raise Rejected("Observation is stale; no movement occurred")
            target = row["position"] + steps
            if target >= row["obstacle"]:
                raise Rejected("Obstacle clearance would be violated; no movement occurred")
            revision = row["revision"] + 1
            con.execute("UPDATE world SET position=?, revision=? WHERE singleton=1", (target, revision))
            return {"position": target, "revision": revision, "steps": steps, "unit": "cell"}
    finally:
        con.close()


def inspect(path: str) -> dict:
    """Independent validation tooling can inspect ground truth."""
    con = connect(path)
    try:
        return dict(_read(con))
    finally:
        con.close()
