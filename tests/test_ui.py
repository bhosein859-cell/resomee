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
