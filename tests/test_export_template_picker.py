import zipfile
from io import BytesIO
from types import SimpleNamespace

import flet as ft
import pytest
from database import Database
from logic.docx_generator import docx_bytes
from logic.html_generator import html_bytes
from logic.resume_engine import sample_resume, templates
from ui.app import ResumeForgeApp
from ui.preview_page import _open_export_template_picker
from ui.theme import configure_theme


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


@pytest.mark.parametrize("kind,format_name", [("pdf", "PDF"), ("html", "HTML"), ("docx", "Word (DOCX)")])
def test_export_style_dialog_offers_all_designs_and_does_not_change_resume(tmp_path, kind, format_name):
    page = FakePage()
    configure_theme(page)
    app = ResumeForgeApp(page, Database(tmp_path / "resume.db"))
    document = sample_resume()
    original_template = document["template"]
    exported = []

    async def capture_export(kind, output_doc):
        exported.append((kind, output_doc))

    app.export = capture_export
    _open_export_template_picker(app, kind, document)

    dialog = page.dialogs[-1]
    dropdown = dialog.content.content.controls[1]
    assert dropdown.value == original_template
    assert {option.key for option in dropdown.options} == set(templates())
    assert dialog.title.value == f"انتخاب طرح برای خروجی {format_name}"

    dropdown.value = "creative"
    dropdown.on_select(SimpleNamespace(control=dropdown))
    export_button = next(button for button in dialog.actions if isinstance(button, ft.Button))
    callback = export_button.on_click(None)
    try:
        callback.send(None)
    except StopIteration:
        pass
    else:
        callback.close()
        raise AssertionError("export dialog callback unexpectedly yielded")

    assert page.dialogs == []
    assert document["template"] == original_template
    assert exported[0][0] == kind
    assert exported[0][1]["template"] == "creative"
    assert exported[0][1] is not document


def test_output_typography_is_slightly_compact_and_keeps_vazirmatn():
    document = sample_resume()
    html = html_bytes(document).decode("utf-8")
    assert "font:14px/1.85 Vazirmatn" in html
    assert "font-size:10pt" in html
    assert "@font-face{font-family:Vazirmatn" in html

    with zipfile.ZipFile(BytesIO(docx_bytes(document))) as archive:
        styles = archive.read("word/styles.xml").decode("utf-8")
        body = archive.read("word/document.xml").decode("utf-8")
    assert '<w:sz w:val="19"/>' in styles
    assert "Vazirmatn" in body
