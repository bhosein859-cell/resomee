"""SQLite repository: short-lived connections, atomic saves, FK cascade.

Schema migrations v1 -> v3 preserve existing data, add profile photos, and store
per-resume layout settings.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from logic.resume_engine import LIST_FIELDS, RECORD_SECTIONS, validate_resume

ALL_KINDS = RECORD_SECTIONS + LIST_FIELDS


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version > 3:
                raise RuntimeError("نسخهٔ پایگاه داده جدیدتر از برنامه است؛ برنامه را ارتقا دهید.")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS resumes (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    personal TEXT NOT NULL, template TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    photo TEXT, presentation TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS sections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL,
                    position INTEGER NOT NULL, content TEXT NOT NULL,
                    UNIQUE(resume_id, kind, position)
                );
                CREATE INDEX IF NOT EXISTS idx_sections_resume ON sections(resume_id);
            """)
            if version < 2:
                self._migrate_v1_to_v2(conn)
            if version < 3:
                self._migrate_v2_to_v3(conn)
            conn.execute("PRAGMA user_version = 3")

    def _migrate_v1_to_v2(self, conn):
        columns = [row[1] for row in conn.execute("PRAGMA table_info(resumes)")]
        if "photo" not in columns:
            conn.execute("ALTER TABLE resumes ADD COLUMN photo TEXT")
        row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='sections'").fetchone()
        if row and row[0] and "CHECK" in row[0].upper():
            conn.executescript("""
                CREATE TABLE sections_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL,
                    position INTEGER NOT NULL, content TEXT NOT NULL,
                    UNIQUE(resume_id, kind, position)
                );
                INSERT OR IGNORE INTO sections_v2(resume_id, kind, position, content)
                    SELECT resume_id, kind, position, content FROM sections;
                DROP TABLE sections;
                ALTER TABLE sections_v2 RENAME TO sections;
                CREATE INDEX IF NOT EXISTS idx_sections_resume ON sections(resume_id);
            """)

    def _migrate_v2_to_v3(self, conn):
        columns = [row[1] for row in conn.execute("PRAGMA table_info(resumes)")]
        if "presentation" not in columns:
            conn.execute("ALTER TABLE resumes ADD COLUMN presentation TEXT NOT NULL DEFAULT '{}'" )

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
            conn.execute("""INSERT INTO resumes(id, title, personal, template, created_at, updated_at, photo, presentation)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET title=excluded.title,
                personal=excluded.personal, template=excluded.template,
                updated_at=excluded.updated_at, photo=excluded.photo, presentation=excluded.presentation
            """, (rid, doc["title"], json.dumps(doc["personal"], ensure_ascii=False),
                  doc["template"], created, now, doc["photo"], json.dumps(doc["presentation"], ensure_ascii=False)))
            conn.execute("DELETE FROM sections WHERE resume_id=?", (rid,))
            for kind in ALL_KINDS:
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
            doc["presentation"] = json.loads(doc.get("presentation") or "{}")
            for kind in ALL_KINDS:
                doc[kind] = [json.loads(r[0]) for r in conn.execute(
                    "SELECT content FROM sections WHERE resume_id=? AND kind=? ORDER BY position", (rid, kind))]
            return doc

    def list_resumes(self):
        with self.connection() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT id,title,personal,updated_at,template FROM resumes ORDER BY updated_at DESC")]

    def delete(self, rid):
        with self.connection() as conn:
            conn.execute("DELETE FROM resumes WHERE id=?", (rid,))

    def duplicate(self, rid, title_suffix=" (کپی)"):
        source = self.get(rid)
        doc = {key: source[key] for key in
               ("title", "template", "photo", "presentation", "personal", *ALL_KINDS)}
        doc["title"] = (source["title"] + title_suffix)[:150]
        doc["id"] = None
        return self.save(doc)
