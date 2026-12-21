"""Student progress in a local SQLite file (one row per student, one row per answer)."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (name TEXT PRIMARY KEY, state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, student TEXT NOT NULL, ts REAL NOT NULL, item_id TEXT NOT NULL,
    skill TEXT NOT NULL, difficulty INTEGER NOT NULL, label TEXT NOT NULL, correct INTEGER NOT NULL,
    misconception TEXT, hints INTEGER NOT NULL DEFAULT 0, origin TEXT NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path = "tutor.sqlite3"):
        self.path = str(path)
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def load(self, student: str) -> dict | None:
        row = self.db.execute("SELECT state FROM students WHERE name = ?", (student,)).fetchone()
        return json.loads(row[0]) if row else None

    def save(self, student: str, state: dict) -> None:
        self.db.execute(
            "INSERT INTO students (name, state) VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET state = excluded.state",
            (student, json.dumps(state, ensure_ascii=False)),
        )
        self.db.commit()

    def log(
        self,
        student: str,
        item: dict,
        label: str,
        correct: bool,
        misconception: str | None,
        hints: int,
        ts: float | None = None,
    ) -> None:
        self.db.execute(
            "INSERT INTO attempts (student, ts, item_id, skill, difficulty, label, correct, misconception, hints,"
            " origin) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                student,
                ts or time.time(),
                item["id"],
                item["skill"],
                item["difficulty"],
                label,
                int(correct),
                misconception,
                hints,
                item["origin"],
            ),
        )
        self.db.commit()

    def attempts(self, student: str) -> list[dict]:
        cur = self.db.execute("SELECT * FROM attempts WHERE student = ? ORDER BY id", (student,))
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]
