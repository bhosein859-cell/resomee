"""SQLite repository: short-lived connections, atomic saves, FK cascade."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from logic.resume_engine import validate_resume


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise RuntimeError("نسخهٔ پایگاه داده جدیدتر از برنامه است؛ برنامه را ارتقا دهید.")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS resumes (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    personal TEXT NOT NULL, template TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL CHECK(kind IN ('education','experience','skills')),
                    position INTEGER NOT NULL, content TEXT NOT NULL,
                    UNIQUE(resume_id, kind, position)
                );
                CREATE INDEX IF NOT EXISTS idx_sections_resume ON sections(resume_id);
                PRAGMA user_version = 1;
            """)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def save(self, document):
        doc = validate_resume(document)
        rid = doc.get("id") or str(uuid4())
        now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        with self.connection() as conn:
            existing = conn.execute("SELECT created_at FROM resumes WHERE id=?", (rid,)).fetchone()
            created = existing[0] if existing else now
            conn.execute("""INSERT INTO resumes VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title,
                personal=excluded.personal, template=excluded.template, updated_at=excluded.updated_at
            """, (rid, doc["title"], json.dumps(doc["personal"], ensure_ascii=False),
                  doc["template"], created, now))
            conn.execute("DELETE FROM sections WHERE resume_id=?", (rid,))
            for kind in ("education", "experience", "skills"):
                for pos, item in enumerate(doc[kind]):
                    conn.execute("INSERT INTO sections(resume_id,kind,position,content) VALUES(?,?,?,?)",
                                 (rid, kind, pos, json.dumps(item, ensure_ascii=False)))
        return self.get(rid)

    def get(self, rid):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM resumes WHERE id=?", (rid,)).fetchone()
            if row is None:
                raise KeyError("رزومه پیدا نشد.")
            doc = dict(row)
            doc["personal"] = json.loads(doc["personal"])
            for kind in ("education", "experience", "skills"):
                doc[kind] = [json.loads(r[0]) for r in conn.execute(
                    "SELECT content FROM sections WHERE resume_id=? AND kind=? ORDER BY position", (rid, kind))]
            return doc

    def list_resumes(self):
        with self.connection() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT id,title,updated_at,template FROM resumes ORDER BY updated_at DESC")]

    def delete(self, rid):
        with self.connection() as conn:
            conn.execute("DELETE FROM resumes WHERE id=?", (rid,))
