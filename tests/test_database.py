import sqlite3
import pytest
from database import Database
from logic.resume_engine import sample_resume


def test_crud_and_cascade(tmp_path):
    db = Database(tmp_path / "nested/resume.db")
    saved = db.save(sample_resume())
    assert saved["id"]
    assert len(db.list_resumes()) == 1
    saved["title"] = "جدید"
    saved["skills"] = ["Lean"]
    updated = db.save(saved)
    assert updated["created_at"] == saved["created_at"]
    assert db.get(saved["id"])["skills"] == ["Lean"]
    assert len(db.list_resumes()) == 1
    db.delete(saved["id"])
    assert db.list_resumes() == []
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) FROM sections").fetchone()[0] == 0
    with pytest.raises(KeyError):
        db.get(saved["id"])


def test_atomic_save_rolls_back_on_sql_failure(tmp_path):
    db = Database(tmp_path / "resume.db")
    saved = db.save(sample_resume())
    with db.connection() as conn:
        conn.executescript("""CREATE TRIGGER fail_insert BEFORE INSERT ON sections
        BEGIN SELECT RAISE(ABORT, 'forced failure'); END;""")
    saved["title"] = "should not persist"
    with pytest.raises(sqlite3.IntegrityError):
        db.save(saved)
    assert db.get(saved["id"])["title"] == "نمونهٔ مدیریت صنعتی"
    assert db.get(saved["id"])["skills"] == sample_resume()["skills"]


def test_sql_parameterization(tmp_path):
    db = Database(tmp_path / "resume.db")
    doc = sample_resume()
    doc["title"] = "'); DROP TABLE resumes;--"
    saved = db.save(doc)
    assert db.get(saved["id"])["title"] == doc["title"]
    assert len(db.list_resumes()) == 1


def test_future_db_rejected(tmp_path):
    path = tmp_path / "future.db"
    with sqlite3.connect(path) as c:
        c.execute("PRAGMA user_version=99")
    with pytest.raises(RuntimeError):
        Database(path)


def test_v1_database_migrates_preserving_data(tmp_path):
    import json as _json
    path = tmp_path / "legacy.db"
    with sqlite3.connect(path) as c:
        c.executescript("""
            CREATE TABLE resumes (id TEXT PRIMARY KEY, title TEXT NOT NULL,
                personal TEXT NOT NULL, template TEXT NOT NULL,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE sections (id INTEGER PRIMARY KEY AUTOINCREMENT,
                resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
                kind TEXT NOT NULL CHECK(kind IN ('education','experience','skills')),
                position INTEGER NOT NULL, content TEXT NOT NULL,
                UNIQUE(resume_id, kind, position));
            PRAGMA user_version = 1;
        """)
        doc = sample_resume()
        c.execute("INSERT INTO resumes VALUES ('legacy1',?,?,?,'2024-01-01T00:00:00','2024-01-01T00:00:00')",
                  (doc["title"], _json.dumps(doc["personal"], ensure_ascii=False), doc["template"]))
        for pos, skill in enumerate(doc["skills"]):
            c.execute("INSERT INTO sections(resume_id,kind,position,content) VALUES('legacy1','skills',?,?)",
                      (pos, _json.dumps(skill, ensure_ascii=False)))
    db = Database(path)
    migrated = db.get("legacy1")
    assert migrated["title"] == doc["title"]
    assert migrated["skills"] == doc["skills"]
    assert migrated["photo"] is None and migrated["projects"] == []
    # New sections persist after migration
    migrated["projects"] = [{"name": "پروژهٔ جدید", "period": "۱۴۰۴", "link": "", "description": "شرح"}]
    db.save(migrated)
    assert db.get("legacy1")["projects"][0]["name"] == "پروژهٔ جدید"


def test_duplicate_creates_independent_copy(tmp_path):
    db = Database(tmp_path / "resume.db")
    saved = db.save(sample_resume())
    copy_doc = db.duplicate(saved["id"])
    assert copy_doc["id"] != saved["id"]
    assert copy_doc["title"].endswith("(کپی)")
    assert copy_doc["skills"] == saved["skills"]
    copy_doc["title"] = "ویرایش‌شده"
    db.save(copy_doc)
    assert db.get(saved["id"])["title"] == saved["title"]


def test_presentation_settings_persist_across_restart(tmp_path):
    db = Database(tmp_path / "resume.db")
    doc = sample_resume()
    doc["presentation"] = {"section_order": ["summary", "skills"],
                           "hidden_sections": ["skills"],
                           "section_titles": {"summary": "پروفایل"}, "accent": "#0F766E"}
    saved = db.save(doc)
    reopened = Database(tmp_path / "resume.db")
    assert reopened.get(saved["id"])["presentation"] == doc["presentation"]


def test_database_migrates_v2_layout_settings_column(tmp_path):
    import json
    path = tmp_path / "v2.db"
    with sqlite3.connect(path) as c:
        c.executescript("""
            CREATE TABLE resumes (id TEXT PRIMARY KEY, title TEXT NOT NULL, personal TEXT NOT NULL,
                template TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, photo TEXT);
            CREATE TABLE sections (id INTEGER PRIMARY KEY AUTOINCREMENT,
                resume_id TEXT NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
                kind TEXT NOT NULL, position INTEGER NOT NULL, content TEXT NOT NULL,
                UNIQUE(resume_id, kind, position));
            PRAGMA user_version = 2;
        """)
        doc = sample_resume()
        c.execute("INSERT INTO resumes VALUES ('v2',?,?,?,?,?,NULL)",
                  (doc["title"], json.dumps(doc["personal"], ensure_ascii=False), doc["template"],
                   "2025-01-01T00:00:00", "2025-01-01T00:00:00"))
    db = Database(path)
    assert db.get("v2")["presentation"] == {}


def test_workshop_progress_persists_locally_and_migrates(tmp_path):
    path = tmp_path / "resume.db"
    db = Database(path)
    db.save_workshop_progress({"completed_lessons": ["purpose", "ats"], "checked_items": ["contact"]})
    reopened = Database(path)
    assert reopened.get_workshop_progress() == {"completed_lessons": ["purpose", "ats"], "checked_items": ["contact"]}
    with reopened.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 4
        assert conn.execute("SELECT count(*) FROM app_state").fetchone()[0] == 1


def test_workshop_progress_rejects_bad_values(tmp_path):
    db = Database(tmp_path / "resume.db")
    with pytest.raises(ValueError):
        db.save_workshop_progress({"completed_lessons": "all", "checked_items": []})


def test_v3_to_v4_migration_adds_progress_store_without_losing_resumes(tmp_path):
    path = tmp_path / "v3.db"
    db = Database(path)
    saved = db.save(sample_resume())
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TABLE app_state")
        conn.execute("PRAGMA user_version=3")
    migrated = Database(path)
    assert migrated.get(saved["id"])["title"] == sample_resume()["title"]
    assert migrated.get_workshop_progress() == {"completed_lessons": [], "checked_items": []}
