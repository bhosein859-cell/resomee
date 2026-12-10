from types import SimpleNamespace

import flet as ft
import pytest
from pypdf import PdfReader
from io import BytesIO

from database import Database
from logic.cover_letters import (
    CLOSING_BANK, blank_cover_letter, closing_bank, closing_text, default_paragraphs,
    render_variables, sop_vs_cover_guide, validate_cover_letter,
)
from logic.cover_letter_export import cover_letter_pdf_bytes, cover_letter_text, cover_letter_txt_bytes
from logic.pdf_generator import visual
from logic.resume_engine import sample_resume
from ui.app import ResumeForgeApp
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


def test_closing_bank_localized_variables_and_sop_guidance():
    assert set(closing_bank("fa")) == {"formal", "modern", "technical", "direct"}
    assert "مهندس نرم‌افزار" in closing_text("technical", "fa", "مهندس نرم‌افزار", "راهکار")
    assert "Example Inc" in closing_text("formal", "en", "Analyst", "Example Inc")
    assert "مصاحبه" in sop_vs_cover_guide("fa")
    assert "research" in sop_vs_cover_guide("en").lower()
    assert render_variables("{job_title} at {company}", "Analyst", "Example") == "Analyst at Example"


def test_default_draft_uses_resume_data_without_claiming_unverified_results():
    resume = sample_resume()
    draft = default_paragraphs(resume, {"values": ["شفافیت"]}, "تحلیلگر", "شرکت نمونه", target_needs="بهبود فرایند")
    assert "تحلیلگر" in draft["opening"]
    assert "شرکت نمونه" in draft["opening"]
    assert any(skill in draft["body"] for skill in resume["skills"])
    assert "بهبود فرایند" in draft["opening"] and "بهبود فرایند" in draft["body"]
    assert "نتیجهٔ قابل اثبات، بدون عددسازی" in draft["body"]


def test_letter_validation_and_local_database_crud_and_resume_link(tmp_path):
    db = Database(tmp_path / "resume.db")
    resume = db.save(sample_resume())
    first = blank_cover_letter(resume["id"])
    first.update({"title": "نامه برای شرکت الف", "job_title": "تحلیلگر داده",
                  "company": "شرکت الف", "opening": "مقدمه", "body": "بدنه",
                  "closing": CLOSING_BANK["formal"]["fa"]})
    saved_first = db.save_cover_letter(first)
    second = dict(first, id=None, title="نامهٔ دوم", company="شرکت ب")
    saved_second = db.save_cover_letter(second)
    assert saved_first["id"] != saved_second["id"]
    assert len(db.list_cover_letters(resume["id"])) == 2
    assert db.get_cover_letter(saved_first["id"])["resume_id"] == resume["id"]
    db.delete(resume["id"])
    assert db.get_cover_letter(saved_first["id"])["resume_id"] is None
    db.delete_cover_letter(saved_second["id"])
    assert len(db.list_cover_letters()) == 1
    with pytest.raises(ValueError):
        validate_cover_letter({"title": "A", "language": "de"})
    with pytest.raises(ValueError):
        db.save_cover_letter({"title": "بدون رزومه"})


def test_cover_letter_schema_migrates_from_v4(tmp_path):
    path = tmp_path / "resume.db"
    db = Database(path)
    with db.connection() as conn:
        conn.execute("DROP TABLE cover_letters")
        conn.execute("PRAGMA user_version=4")
    migrated = Database(path)
    with migrated.connection() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 5
        assert conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='cover_letters'").fetchone()



def test_editor_shortcut_saves_and_links_a_new_resume_without_losing_editor(tmp_path):
    page = FakePage()
    configure_theme(page)
    db = Database(tmp_path / "resume.db")
    app = ResumeForgeApp(page, db)
    app.edit(sample_resume())
    editor = app.editor
    editor.open_cover_letter_module()
    assert app.mode == "cover_letters"
    assert editor.document["id"] is not None
    assert app.cover_letter_default_resume_id == editor.document["id"]
    app.return_from_cover_letters()
    assert app.mode == "editor" and app.editor is editor


def test_cover_letter_plain_text_and_pdf_exports_are_shareable_and_rtl(tmp_path):
    resume = sample_resume()
    letter = blank_cover_letter("resume-id")
    letter.update({"title": "نامه", "job_title": "مدیر عملیات", "company": "سازمان نمونه",
                   "opening": "برای این موقعیت درخواست می‌دهم.", "body": "با مهارت واقعی خود ارزش می‌آفرینم.",
                   "closing": True, "closing_enabled": True,
                   "closing": "برای گفت‌وگو دربارهٔ {job_title} در {company} آماده‌ام."})
    text = cover_letter_text(letter, resume)
    assert "مدیر عملیات" in text and "سازمان نمونه" in text
    assert "برای گفت‌وگو" in text
    assert cover_letter_txt_bytes(letter, resume).decode("utf-8") == text
    disabled = dict(letter, closing_enabled=False)
    assert "برای گفت‌وگو" not in cover_letter_text(disabled, resume)
    payload = cover_letter_pdf_bytes(letter, resume)
    assert payload.startswith(b"%PDF")
    extracted = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(payload)).pages)
    assert "ﻣﻮﺿﻮﻉ" in extracted and "ﺳﺎﺯﻣﺎﻥ ﻧﻤﻮﻧﻪ" in extracted


def test_cover_letter_ui_library_editor_live_preview_and_save(tmp_path):
    page = FakePage()
    configure_theme(page)
    db = Database(tmp_path / "resume.db")
    resume = db.save(sample_resume())
    app = ResumeForgeApp(page, db)
    app.show_cover_letters()
    assert app.mode == "cover_letters"
    app.show_cover_letter_editor(resume_id=resume["id"])
    assert app.mode == "cover_letter_editor"

    def controls_of(root):
        yield root
        for child in getattr(root, "controls", []) or []:
            yield from controls_of(child)
        content = getattr(root, "content", None)
        if content is not None and not isinstance(content, str):
            yield from controls_of(content)

    text_fields = [item for item in controls_of(app.content.content) if isinstance(item, ft.TextField)]
    assert any("بدنهٔ اصلی" in (field.label or "") for field in text_fields)
    assert any("تحلیل" in (field.value or "") for field in text_fields)
    dropdowns = [item for item in controls_of(app.content.content) if isinstance(item, ft.Dropdown)]
    language = next(item for item in dropdowns if item.label == "زبان نامه")
    language.value = "en"
    language.on_select(SimpleNamespace(control=language))
    body_field = next(item for item in text_fields if item.label == "بدنهٔ اصلی")
    assert body_field.rtl is False
    closing_field = next(item for item in text_fields if item.label == "پایان‌بندی و دعوت به مصاحبه / گفت‌وگو")
    assert closing_field.value == CLOSING_BANK["formal"]["en"]
    closing_field.value = "My own closing sentence."
    language.value = "fa"
    language.on_select(SimpleNamespace(control=language))
    assert closing_field.rtl is True and closing_field.value == "My own closing sentence."
    switch = next(item for item in controls_of(app.content.content) if isinstance(item, ft.Switch))
    switch.value = False
    switch.on_change(SimpleNamespace(control=switch))
    assert switch.value is False
    switch.value = True
    switch.on_change(SimpleNamespace(control=switch))
    assert app.cover_letter_dirty
    app.go_home()
    assert app.mode == "cover_letter_editor" and page.dialogs
    page.dialogs[-1].actions[0].on_click(None)  # cancel navigation; preserve the draft
    buttons = [item for item in controls_of(app.content.content) if isinstance(item, ft.Button)]
    save_button = next(button for button in buttons if button.content == "ذخیره نامه")
    save_button.on_click(None)
    assert len(db.list_cover_letters()) == 1
    saved = db.list_cover_letters()[0]
    assert saved["resume_id"] == resume["id"]
    assert saved["closing_enabled"] is True

    app.show_cover_letters()
    assert app.mode == "cover_letters"
    app.return_from_cover_letters()
    assert app.mode == "home"
