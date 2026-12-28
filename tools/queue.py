"""Approval queue (SQLite). Everything the agent produces waits here as 'pending' until a person decides.

Statuses: pending -> approved | rejected | changes_requested;  changes_requested -> pending (after a fix).
`approve` is meant to be run by a person: .claude/settings.json denies it to the agent.
"""
import json
import sqlite3
from datetime import datetime, timezone

TRANSITIONS = {"pending": {"approved", "rejected", "changes_requested"}, "changes_requested": {"pending", "rejected"},
               "approved": set(), "rejected": set()}
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, kind TEXT, title TEXT, ref TEXT, payload TEXT, status TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY, item_id INTEGER, at TEXT, from_status TEXT, to_status TEXT, by TEXT, note TEXT);
"""


class TransitionError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Queue:
    def __init__(self, path):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add(self, kind, title, ref, payload=None, by="agent"):
        cur = self.db.execute("INSERT INTO items (kind, title, ref, payload, status, created) VALUES (?,?,?,?,?,?)",
                              (kind, title, ref, json.dumps(payload or {}), "pending", _now()))
        self.db.execute("INSERT INTO history (item_id, at, from_status, to_status, by, note) VALUES (?,?,?,?,?,?)",
                        (cur.lastrowid, _now(), None, "pending", by, "submitted for approval"))
        self.db.commit()
        return cur.lastrowid

    def get(self, item_id):
        r = self.db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if not r:
            raise KeyError(item_id)
        d = dict(r)
        d["payload"] = json.loads(d["payload"])
        d["history"] = [dict(h) for h in self.db.execute("SELECT at, from_status, to_status, by, note FROM history WHERE item_id=? ORDER BY id", (item_id,))]
        return d

    def set_status(self, item_id, status, by, note=""):
        cur = self.get(item_id)["status"]
        if status not in TRANSITIONS[cur]:
            raise TransitionError(f"item {item_id} is {cur}; cannot move to {status}")
        if status in ("approved", "rejected") and by == "agent":
            raise TransitionError("the agent cannot approve or reject its own work")
        self.db.execute("UPDATE items SET status=? WHERE id=?", (status, item_id))
        self.db.execute("INSERT INTO history (item_id, at, from_status, to_status, by, note) VALUES (?,?,?,?,?,?)", (item_id, _now(), cur, status, by, note))
        self.db.commit()

    def all(self):
        return [self.get(r["id"]) for r in self.db.execute("SELECT id FROM items ORDER BY id")]
