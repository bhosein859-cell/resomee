from types import SimpleNamespace

import flet as ft
from database import Database
from logic.resume_guides import OUTPUT_FORMATS, compose_prompt, guides
from ui.app import ResumeForgeApp
from ui.theme import configure_theme


def test_twelve_ready_guides_are_safe_and_support_three_output_formats():
    all_guides = guides()
    assert len(all_guides) == 12
    assert len({guide["id"] for guide in all_guides}) == 12
    for guide in all_guides:
        assert guide["title"] and guide["description"] and guide["prompt"]
        prompt = compose_prompt(guide["id"])
        assert "Markdown" in prompt
        assert "JSON" in compose_prompt(guide["id"], "json")
        assert "HTML" in compose_prompt(guide["id"], "html")

    metrics = compose_prompt("metrics", "json")
    assert "جعل نکن" in metrics
    assert set(OUTPUT_FORMATS) == {"markdown", "json", "html"}


def _walk_controls(control):
    yield control
    for child in getattr(control, "controls", []) or []:
        yield from _walk_controls(child)
    content = getattr(control, "content", None)
    if content is not None and not isinstance(content, str):
        yield from _walk_controls(content)
    for child in getattr(control, "actions", []) or []:
        yield from _walk_controls(child)


class FakePage:
    def __init__(self):
        self.controls = []
        self.dialogs = []
        self.web = False
        self.platform = None

    def add(self, control):
        self.controls.append(control)

    def update(self):
        pass

    def show_dialog(self, dialog):
        self.dialogs.append(dialog)

    def pop_dialog(self):
        self.dialogs.pop()


def test_guides_page_lists_prompts_and_copies_selected_generic_prompt(tmp_path, monkeypatch):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    copied = []

    async def fake_clipboard_set(self, value):
        copied.append(value)

    monkeypatch.setattr(ft.Clipboard, "set", fake_clipboard_set)
    app.show_guides()
    assert app.mode == "guides"

    text = "\n".join(
        str(getattr(control, "value", ""))
        for control in _walk_controls(app.content.content)
        if isinstance(getattr(control, "value", None), str)
    )
    assert all(guide["title"] in text for guide in guides())
    format_dropdown = next(control for control in _walk_controls(app.content.content)
                           if isinstance(control, ft.Dropdown))
    assert len(format_dropdown.options) == 3
    format_dropdown.value = "json"
    format_dropdown.on_select(SimpleNamespace(control=format_dropdown))

    copy_button = next(control for control in _walk_controls(app.content.content)
                       if isinstance(control, ft.Button) and control.content == "کپی دستور")
    callback = copy_button.on_click(None)
    try:
        callback.send(None)
    except StopIteration:
        pass
    else:
        callback.close()
        raise AssertionError("copy callback unexpectedly yielded")

    assert copied and "قالب پاسخ: JSON" in copied[0]
    assert app.mode == "guides"
    app.return_from_guides()
    assert app.mode == "home"
