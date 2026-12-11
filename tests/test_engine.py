from copy import deepcopy
import base64
import json
import pytest
from config import MAX_BACKUP_BYTES
from logic.resume_engine import (blank_resume, sample_resume, sample_resume_variants, validate_resume, export_json, import_json, templates)
from logic.offline_ai import OfflineAssistant


def test_sample_and_templates():
    doc = validate_resume(sample_resume())
    assert doc["personal"]["full_name"]
    assert len(templates()) == 7


def test_samples_cover_multiple_fields_and_are_validated_examples():
    examples = sample_resume_variants()
    assert len(examples) >= 6
    assert {example["id"] for example in examples} >= {"industrial", "technology", "creative", "academic", "business", "health"}
    for example in examples:
        document = validate_resume(example["document"])
        assert document["personal"]["full_name"]
        if example["id"] != "industrial":
            assert "آموزشی" in example["description"]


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
        import_json(b"x" * (MAX_BACKUP_BYTES + 1))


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


def test_offline_assistant_suggests_skills_across_fields():
    assistant = OfflineAssistant()
    software = assistant.suggest_improvement("Python, Git", "skills")
    design = assistant.suggest_improvement("Figma, طراحی گرافیک", "skills")
    health = assistant.suggest_improvement("پرستاری", "skills")
    assert "آزمون نرم‌افزار" in software
    assert "طراحی تجربهٔ کاربر" in design
    assert "مراقبت سلامت" in health
    assert not any("درصد" in item or "٪" in item for item in software + design + health)


def test_empty_assistant():
    assert OfflineAssistant().suggest_improvement("", "experience") == []
    with pytest.raises(ValueError):
        OfflineAssistant().suggest_improvement("x", "anything")


def test_legacy_backup_without_new_sections_imports():
    legacy = {"title": "رزومهٔ قدیمی", "template": "classic",
              "personal": {"full_name": "علی رضایی", "headline": "", "email": "a@b.co", "phone": "", "city": "مشهد", "summary": ""},
              "education": [{"degree": "کارشناسی", "institution": "دانشگاه", "period": "۱۳۹۸", "description": ""}],
              "experience": [], "skills": ["Excel"]}
    payload = {"schema_version": 1, "resume": legacy}
    doc = import_json(json.dumps(payload).encode())
    assert doc["projects"] == [] and doc["languages"] == [] and doc["interests"] == [] and doc["photo"] is None
    assert doc["skills"] == ["Excel"]


def test_photo_roundtrip():
    import base64, io
    from PIL import Image
    img = Image.new("RGB", (300, 400), (10, 20, 30))
    buf = io.BytesIO(); img.save(buf, "JPEG")
    doc = sample_resume()
    doc["photo"] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    payload = export_json(doc)
    again = import_json(payload)
    assert again["photo"] == doc["photo"]


def test_photo_rejects_garbage_and_wrong_mime():
    doc = sample_resume()
    doc["photo"] = "data:image/png;base64,iVBORw0KGgo="
    with pytest.raises(ValueError):
        validate_resume(doc)
    doc["photo"] = "data:image/jpeg;base64," + base64.b64encode(b"not a real jpeg").decode()
    with pytest.raises(ValueError):
        validate_resume(doc)


def test_link_gets_https_scheme_and_rejects_garbage():
    doc = sample_resume()
    doc["links"] = [{"label": "لینکدین", "url": "linkedin.com/in/example"}]
    assert validate_resume(doc)["links"][0]["url"] == "https://linkedin.com/in/example"
    doc["links"] = [{"label": "بد", "url": "javascript:alert(1)"}]
    with pytest.raises(ValueError):
        validate_resume(doc)


def test_presentation_validation_and_legacy_defaults():
    doc = sample_resume()
    normalized = validate_resume(doc)
    assert normalized["presentation"] == {"section_order": [], "hidden_sections": [], "section_titles": {}, "accent": ""}
    doc["presentation"] = {"section_order": ["summary", "skills"],
                           "hidden_sections": ["skills"],
                           "section_titles": {"summary": "پروفایل من"}, "accent": "#0f766e"}
    result = validate_resume(doc)
    assert result["presentation"]["accent"] == "#0F766E"
    doc["presentation"]["accent"] = "red"
    with pytest.raises(ValueError):
        validate_resume(doc)
    doc["presentation"]["accent"] = "#0F766E"
    doc["presentation"]["section_order"] = ["skills", "skills"]
    with pytest.raises(ValueError):
        validate_resume(doc)
