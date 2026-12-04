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
