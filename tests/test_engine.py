from copy import deepcopy
import json
import pytest
from logic.resume_engine import (blank_resume, sample_resume, validate_resume, export_json, import_json, templates)
from logic.offline_ai import OfflineAssistant


def test_sample_and_templates():
    doc = validate_resume(sample_resume())
    assert doc["personal"]["full_name"]
    assert len(templates()) == 2


def test_blank_needs_name():
    with pytest.raises(ValueError, match="نام"):
        validate_resume(blank_resume())


@pytest.mark.parametrize("email", ["a@", "x", "@a.org", "x y@example.com"])
def test_invalid_emails(email):
    doc = sample_resume()
    doc["personal"]["email"] = email
    with pytest.raises(ValueError, match="ایمیل"):
        validate_resume(doc)


def test_empty_email_allowed():
    doc = sample_resume()
    doc["personal"]["email"] = ""
    validate_resume(doc)


def test_roundtrip():
    doc = sample_resume()
    assert import_json(export_json(doc)) == validate_resume(doc)


@pytest.mark.parametrize("payload", [b"not json", b"[]", b'{"schema_version":2}', b'{"schema_version":true}', b'\xff'])
def test_bad_backups(payload):
    with pytest.raises(ValueError):
        import_json(payload)


def test_backup_size():
    with pytest.raises(ValueError):
        import_json(b"x" * (2 * 1024 * 1024 + 1))


def test_import_cannot_overwrite():
    doc = sample_resume()
    doc["id"] = "existing"
    payload = {"schema_version": 1, "resume": doc}
    assert import_json(json.dumps(payload).encode())["id"] is None


@pytest.mark.parametrize("changes", [{"template": "../../else"}, {"skills": [12]}, {"education": ["bad"]}, {"experience": [{}] * 51}, {"skills": ["x" * 101]}])
def test_invalid_schema(changes):
    doc = sample_resume()
    doc.update(changes)
    with pytest.raises(ValueError):
        validate_resume(doc)


def test_assistant_no_invented_metrics():
    suggestions = OfflineAssistant().suggest_improvement("مديريت انبار و اکسل", "experience")
    assert any("انبار" in s for s in suggestions)
    assert not any("%" in s or "٪" in s for s in suggestions)


def test_assistant_excludes_known_skills():
    skills = OfflineAssistant().suggest_improvement("excel، Lean\nERP", "skills")
    assert "Excel" not in skills and "Lean" not in skills and "ERP" not in skills
    assert "Six Sigma" in skills


def test_empty_assistant():
    assert OfflineAssistant().suggest_improvement("", "experience") == []
    with pytest.raises(ValueError):
        OfflineAssistant().suggest_improvement("x", "anything")
