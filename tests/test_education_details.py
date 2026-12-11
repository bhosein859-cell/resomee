from io import BytesIO
from types import SimpleNamespace
import zipfile

import flet as ft
import pytest
from pypdf import PdfReader

from database import Database
from logic.html_generator import html_bytes
from logic.docx_generator import docx_bytes
from logic.pdf_generator import pdf_bytes
from logic.resume_engine import blank_resume, validate_resume
from ui.app import ResumeForgeApp
from ui.preview_page import build_preview
from ui.theme import configure_theme


class FakePage:
    def __init__(self):
        self.controls = []
        self.dialogs = []
        self.web = False
        self.platform = None
        self.floating_action_button = None

    def add(self, control):
        self.controls.append(control)

    def update(self):
        pass

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        self.dialogs.pop()


def education_resume():
    doc = blank_resume()
    doc["personal"]["full_name"] = "نام آزمایشی"
    doc["education"] = [{
        "degree": "کارشناسی", "institution": "دانشگاه نمونه", "field_of_study": "مدیریت صنعتی",
        "period": "۱۴۰۰ تا ۱۴۰۴", "gpa": "17.5 از 20", "thesis": "بررسی بهبود فرایند تولید",
        "description": "تمرکز بر برنامه‌ریزی و تحلیل عملیات.", "show_courses": True,
        "featured_courses": [
            {"name": "Operations Research", "grade": "A-", "note": "پروژهٔ مدل‌سازی تخصیص منابع."},
            {"name": "Quality Management", "grade": "بدون نمره", "note": "مطالعهٔ موردی کنترل کیفیت."},
        ],
    }]
    return validate_resume(doc)


def test_legacy_education_is_upgraded_with_optional_defaults():
    doc = blank_resume()
    doc["personal"]["full_name"] = "کاربر"
    doc["education"] = [{"degree": "کارشناسی", "institution": "دانشگاه", "period": "۱۴۰۰-۱۴۰۴", "description": ""}]
    normalized = validate_resume(doc)["education"][0]
    assert normalized["field_of_study"] == ""
    assert normalized["gpa"] == ""
    assert normalized["thesis"] == ""
    assert normalized["show_courses"] is False
    assert normalized["featured_courses"] == []


def test_education_accepts_free_text_and_validates_optional_courses():
    resume = education_resume()
    education = resume["education"][0]
    assert education["gpa"] == "17.5 از 20"
    assert education["featured_courses"][0]["grade"] == "A-"
    assert education["featured_courses"][1]["grade"] == "بدون نمره"
    broken = blank_resume()
    broken["personal"]["full_name"] = "کاربر"
    broken["education"] = [{"institution": "دانشگاه", "featured_courses": [{"grade": "A"}]}]
    with pytest.raises(ValueError, match="نام درس"):
        validate_resume(broken)
    broken["education"][0]["featured_courses"] = []
    broken["education"][0]["show_courses"] = "false"
    with pytest.raises(ValueError, match="وضعیت نمایش"):
        validate_resume(broken)


def test_education_metadata_and_hidden_courses_survive_local_sqlite_roundtrip(tmp_path):
    db = Database(tmp_path / "resume.db")
    resume = db.save(education_resume())
    loaded = db.get(resume["id"])
    assert loaded["education"][0]["featured_courses"] == resume["education"][0]["featured_courses"]
    loaded["education"][0]["show_courses"] = False
    saved = db.save(loaded)
    assert saved["education"][0]["featured_courses"] == resume["education"][0]["featured_courses"]
    assert saved["education"][0]["show_courses"] is False


def test_editor_adds_edits_reorders_and_hides_courses_without_erasing_them(tmp_path):
    page = FakePage()
    configure_theme(page)
    db = Database(tmp_path / "resume.db")
    app = ResumeForgeApp(page, db)
    app.new_resume()
    app.editor.personal["full_name"].value = "دانشجو"
    app.editor.add_record("education", {"institution": "دانشگاه آزاد", "degree": "کارشناسی",
                                        "field_of_study": "مدیریت صنعتی"}, dirty=False)
    record = app.editor.records["education"][0]
    record["_add_course"]({"name": "درس اول", "grade": "A", "note": "پروژهٔ واقعی"})
    record["_add_course"]({"name": "درس دوم", "grade": "", "note": ""})
    second_controls = record["_course_host"].controls[1].content.controls[1].controls
    up = next(control for control in second_controls if isinstance(control, ft.IconButton)
              and control.tooltip == "درس بالاتر")
    up.on_click(None)
    record["_add_course"]({"name": "درس قابل حذف", "grade": "B", "note": ""})
    record["_course_items"][0]["grade"].value = "A+"
    third_controls = record["_course_host"].controls[2].content.controls[1].controls
    delete = next(control for control in third_controls if isinstance(control, ft.Button)
                  and control.content == "حذف درس")
    delete.on_click(None)
    record["_show_courses"].value = False
    captured = app.editor.collect()["education"][0]
    assert [item["name"] for item in captured["featured_courses"]] == ["درس دوم", "درس اول"]
    assert captured["featured_courses"][0]["grade"] == "A+"
    assert captured["show_courses"] is False
    assert app.save()
    stored = db.get(app.editor.document["id"])["education"][0]
    assert stored["featured_courses"] == captured["featured_courses"]


def test_live_resume_preview_respects_course_visibility_switch():
    resume = education_resume()
    preview_app = SimpleNamespace(page=FakePage(), export=lambda *args, **kwargs: None,
                                 return_to_editor=lambda: None)

    def collect_text(root):
        found = []
        value = getattr(root, "value", None)
        if isinstance(value, str):
            found.append(value)
        for child in getattr(root, "controls", []) or []:
            found.extend(collect_text(child))
        content = getattr(root, "content", None)
        if content is not None and not isinstance(content, str):
            found.extend(collect_text(content))
        return found

    shown = " ".join(collect_text(build_preview(preview_app, resume)))
    assert "Operations Research" in shown and "A-" in shown and "17.5 از 20" in shown
    resume["education"][0]["show_courses"] = False
    hidden = " ".join(collect_text(build_preview(preview_app, resume)))
    assert "Operations Research" not in hidden and "17.5 از 20" not in hidden


def test_resume_exports_show_courses_only_when_toggle_is_enabled():
    resume = education_resume()
    rendered = {
        "html": html_bytes(resume).decode("utf-8"),
        "docx": zipfile.ZipFile(BytesIO(docx_bytes(resume))).read("word/document.xml").decode("utf-8"),
        "pdf": "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf_bytes(resume))).pages),
    }
    assert "Operations Research" in rendered["html"] and "A-" in rendered["html"]
    assert "Operations Research" in rendered["docx"] and "A-" in rendered["docx"]
    assert "Operations Research" in rendered["pdf"] and "A-" in rendered["pdf"]

    resume["education"][0]["show_courses"] = False
    hidden = html_bytes(resume).decode("utf-8")
    hidden_docx = zipfile.ZipFile(BytesIO(docx_bytes(resume))).read("word/document.xml").decode("utf-8")
    hidden_pdf = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf_bytes(resume))).pages)
    assert "Operations Research" not in hidden and "17.5 از 20" not in hidden
    assert "Operations Research" not in hidden_docx and "Operations Research" not in hidden_pdf
    assert resume["education"][0]["gpa"] == "17.5 از 20"
    assert resume["education"][0]["featured_courses"]  # display switch never deletes stored data
