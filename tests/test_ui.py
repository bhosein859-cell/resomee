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
