"""Construct Flet 1.1 controls without a Flutter runtime; exercise controller state."""
from types import SimpleNamespace
from database import Database
from logic.resume_engine import sample_resume
from ui.theme import configure_theme
from ui.app import ResumeForgeApp


class FakePage:
    def __init__(self):
        self.controls = []
        self.dialogs = []
        self.web = False
        self.platform = None
    def add(self, c):
        self.controls.append(c)
    def update(self):
        pass
    def show_dialog(self, d):
        self.dialogs.append(d)
    def pop_dialog(self):
        self.dialogs.pop()


def test_ui_construct_edit_save_preview(tmp_path):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.show_home()
    app.new_sample()
    assert app.dirty
    assert page.floating_action_button.mini is True
    assert page.floating_action_button.tooltip == "ذخیرهٔ رزومه"
    app.editor.add_record("education", {"degree": "دورهٔ کوتاه"})
    app.save()
    assert not app.dirty
    assert len(app.db.list_resumes()) == 1
    app.show_preview()
    assert app.mode == "preview"
    app.return_to_editor()
    assert len(app.editor.collect()["education"]) == 2
    app.toggle_theme(None)
    app.go_home()
    assert app.mode == "home"


def test_sample_picker_opens_a_field_specific_editable_example(tmp_path):
    import flet as ft
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.show_sample_picker()
    dialog = page.dialogs[-1]
    buttons = [control for control in dialog.content.content.controls if isinstance(control, ft.Button)]
    assert len(buttons) >= 6
    tech = next(button for button in buttons if button.content == "فناوری و نرم‌افزار")
    tech.on_click(None)
    assert app.mode == "editor"
    assert app.editor.document["title"] == "نمونهٔ آموزشی — فناوری و نرم‌افزار"
    assert app.editor.personal["headline"].value.startswith("دانشجوی مهندسی کامپیوتر")
    assert app.dirty


def test_invalid_form_is_not_saved(tmp_path):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.new_resume()
    app.save()
    assert app.db.list_resumes() == []
    assert app.editor.personal["full_name"].error


def test_welcome_page_shows_creator_and_enters_home(tmp_path, monkeypatch):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.show_welcome()
    assert app.mode == "welcome"

    def collect_texts(ctrl):
        found = []
        if hasattr(ctrl, "value") and isinstance(ctrl.value, str):
            found.append(ctrl.value)
        if hasattr(ctrl, "text") and isinstance(ctrl.text, str):
            found.append(ctrl.text)
        if hasattr(ctrl, "content") and ctrl.content is not None:
            if isinstance(ctrl.content, str):
                found.append(ctrl.content)
            else:
                found.extend(collect_texts(ctrl.content))
        if hasattr(ctrl, "controls") and ctrl.controls:
            for child in ctrl.controls:
                found.extend(collect_texts(child))
        return found

    texts = "\n".join(collect_texts(app.content.content))
    assert "خوش آمدید" in texts
    assert "حسین بختیاری" in texts
    assert "رمزگذاری نشده است" in texts
    assert "قفل دستگاه" in texts
    app.show_home()
    assert app.mode == "home"

    from main import main as entry_main
    monkeypatch.setenv("RESUMEFORGE_DATA_DIR", str(tmp_path / "entry_data"))
    entry_page = FakePage()
    coro = entry_main(entry_page)
    try:
        coro.send(None)
    except StopIteration:
        pass
    finally:
        coro.close()
    entry_texts = "\n".join(collect_texts(entry_page.controls[0]))
    assert "حسین بختیاری" in entry_texts
    assert "خوش آمدید" in entry_texts


def test_editor_photo_roundtrip_through_collect_and_db(tmp_path):
    import base64
    from io import BytesIO
    from PIL import Image
    img = Image.new("RGB", (256, 256), (30, 90, 160))
    buf = BytesIO(); img.save(buf, "JPEG")
    photo_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.new_resume()
    app.editor.personal["full_name"].value = "حسین بختیاری"
    app.editor.photo_data = photo_url
    doc = app.editor.collect()
    assert doc["photo"] == photo_url
    saved = app.db.save(doc)
    assert app.db.get(saved["id"])["photo"] == photo_url


def test_debounced_autosave_persists_without_manual_save(tmp_path, monkeypatch):
    import asyncio
    async def immediate_sleep(_delay):
        return None
    monkeypatch.setattr(asyncio, "sleep", immediate_sleep)
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.edit(sample_resume())
    app.editor.title_field.value = "ذخیرهٔ خودکار"
    app.dirty = True
    task = app._autosave_after_delay()
    try:
        task.send(None)
    except StopIteration:
        pass
    else:
        task.close()
        raise AssertionError("autosave coroutine unexpectedly yielded")
    saved = app.db.list_resumes()
    assert len(saved) == 1
    assert app.db.get(saved[0]["id"])["title"] == "ذخیرهٔ خودکار"
    assert app.dirty is False


def test_record_up_arrow_reorders_items(tmp_path):
    import flet as ft
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.new_resume()
    app.editor.add_record("experience", {"role": "اول"})
    app.editor.add_record("experience", {"role": "دوم"}, dirty=False)
    second_card = app.editor.hosts["experience"].controls[1]
    controls = second_card.content.controls[1].controls
    up = next(control for control in controls if isinstance(control, ft.IconButton)
              and control.icon == ft.Icons.ARROW_UPWARD)
    up.on_click(None)
    roles = [item["role"].value for item in app.editor.records["experience"]]
    assert roles == ["دوم", "اول"]


def test_export_filename_is_readable_and_portable(tmp_path):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    doc = sample_resume()
    doc["personal"]["full_name"] = "سارا/احمدی"
    doc["personal"]["headline"] = "تحلیلگر: داده"
    filename = app.export_filename(doc, "pdf")
    assert filename.endswith("-Resume.pdf")
    assert "/" not in filename and ":" not in filename


def test_home_search_matches_name_title_and_headline():
    from ui.home_page import filter_resume_rows
    rows = [
        {"id": "1", "title": "رزومهٔ اصلی", "personal": '{"full_name":"سارا احمدی","headline":"تحلیلگر داده"}'},
        {"id": "2", "title": "مدیریت پروژه", "personal": '{"full_name":"علی رضایی","headline":"مدیر عملیات"}'},
    ]
    assert [r["id"] for r in filter_resume_rows(rows, "سارا")] == ["1"]
    assert [r["id"] for r in filter_resume_rows(rows, "عملیات")] == ["2"]
    assert len(filter_resume_rows(rows, "")) == 2


def test_editor_layout_preferences_collect_and_persist(tmp_path):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.edit(sample_resume())
    editor = app.editor
    editor.section_order.reverse()
    editor.hidden_sections.add("skills")
    editor.section_title_fields["summary"].value = "پروفایل"
    editor.accent_field.value = "#0F766E"
    result = editor.collect()
    assert result["presentation"]["hidden_sections"] == ["skills"]
    assert result["presentation"]["section_titles"]["summary"] == "پروفایل"
    saved = app.db.save(result)
    assert app.db.get(saved["id"])["presentation"] == result["presentation"]


def test_layout_up_arrow_changes_saved_output_order(tmp_path):
    import flet as ft
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.edit(sample_resume())
    editor = app.editor
    second = editor.section_order[1]
    row = editor.layout_host.controls[1].content
    arrow_column = row.controls[2]
    up = next(control for control in arrow_column.controls
              if isinstance(control, ft.IconButton) and control.icon == ft.Icons.ARROW_UPWARD)
    up.on_click(None)
    assert editor.section_order[:2] == [second, "summary"]
    assert editor.collect()["presentation"]["section_order"][:2] == [second, "summary"]


def test_workshop_bilingual_offline_progress_and_back_navigation(tmp_path):
    from types import SimpleNamespace
    import flet as ft
    from logic.workshop_content import LESSON_IDS, WORKSHOP
    page = FakePage()
    configure_theme(page)
    db = Database(tmp_path / "resume.db")
    app = ResumeForgeApp(page, db)
    app.show_home()
    app.show_workshop("formula")
    assert app.mode == "workshop"
    assert app.workshop_tabs.selected_index == LESSON_IDS.index("formula")
    tab_view = app.workshop_tabs.content.controls[1]
    lesson_checkbox = tab_view.controls[LESSON_IDS.index("formula")].controls[1]
    lesson_checkbox.value = True
    lesson_checkbox.on_change(SimpleNamespace(control=lesson_checkbox))
    checklist = tab_view.controls[5].controls[1]
    checklist.value = True
    checklist.on_change(SimpleNamespace(control=checklist))
    saved = db.get_workshop_progress()
    assert "formula" in saved["completed_lessons"]
    assert saved["checked_items"]
    top_row = app.content.content.content.controls[0]
    language_picker = top_row.controls[1]
    language_picker.value = "en"
    language_picker.on_select(SimpleNamespace(control=language_picker))
    assert app.workshop_language == "en"
    assert app.content.content.rtl is False
    assert len(WORKSHOP["en"]["lessons"]) == 5
    app.return_from_workshop()
    assert app.mode == "home"


def test_workshop_example_applies_to_editor_and_returns_to_editing(tmp_path):
    from logic.workshop_content import WORKSHOP
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.show_workshop("formula")
    app.apply_workshop_example(WORKSHOP["fa"]["examples"][0])
    assert app.mode == "editor"
    assert app.editor.tabs.selected_index == 2
    assert app.editor.records["experience"][-1]["role"].value.startswith("پروژهٔ دانشگاهی")
    assert "[نتیجهٔ قابل اثبات]" in app.editor.records["experience"][-1]["description"].value


def test_workshop_content_is_bundled_five_short_lessons_in_two_languages():
    from logic.workshop_content import LESSON_IDS, WORKSHOP
    assert len(LESSON_IDS) == 5
    for language in ("fa", "en"):
        content = WORKSHOP[language]
        assert [lesson["id"] for lesson in content["lessons"]] == list(LESSON_IDS)
        assert all(3 <= len(lesson["bullets"]) <= 6 for lesson in content["lessons"])
        assert len(content["examples"]) == 4
        assert len(content["checklist"]) == 8


def test_editor_guide_returns_to_same_editor(tmp_path):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.edit(sample_resume())
    original = app.editor
    app.show_workshop("ats")
    assert app.workshop_return_mode == "editor"
    app.return_from_workshop()
    assert app.mode == "editor" and app.editor is original


def test_workshop_skills_example_applies_as_editable_lines(tmp_path):
    from logic.workshop_content import WORKSHOP
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    app.show_workshop()
    app.apply_workshop_example(WORKSHOP["en"]["examples"][3])
    lines = app.editor.skills_field.value.splitlines()
    assert lines == ["[Specific tool]", "[Domain method]", "[Reporting]"]
    assert app.editor.tabs.selected_index == 3
