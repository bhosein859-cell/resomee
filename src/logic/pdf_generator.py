"""Offline Persian PDF: wrap logical lines FIRST, shape/reorder each line AFTER.

Canvas text (not markup) prevents user data being interpreted as ReportLab XML.
Pagination supports long paragraphs and unbroken tokens without clipping.
"""
from io import BytesIO
from pathlib import Path
import re
import threading
import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor, white
from config import ASSETS_DIR
from logic.resume_engine import templates, validate_resume

_FONT_LOCK = threading.Lock()
# Old python-bidi does not support Unicode bidi isolates; ignore presentation controls.
_BIDI_CONTROLS = dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"), None)


def register_fonts():
    with _FONT_LOCK:
        for name, file in (("Vazirmatn", "Vazirmatn-Regular.ttf"), ("Vazirmatn-Bold", "Vazirmatn-Bold.ttf")):
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(ASSETS_DIR / "fonts" / file)))


def visual(text):
    return get_display(arabic_reshaper.reshape(str(text).translate(_BIDI_CONTROLS)))


def wrap_lines(text, width, font="Vazirmatn", size=10.5):
    """Yield display-ready lines; measure exact shaped strings, not character counts."""
    def fits(s):
        return pdfmetrics.stringWidth(visual(s), font, size) <= width
    for paragraph in str(text).expandtabs(4).split("\n"):
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            if fits(candidate):
                current = candidate
                continue
            if current:
                yield visual(current)
                current = ""
            # Split very long URLs/words rather than spilling outside the page.
            for char in word:
                if current and not fits(current + char):
                    yield visual(current)
                    current = ""
                current += char
        yield visual(current)


def pdf_bytes(document):
    doc = validate_resume(document)
    register_fonts()
    theme = templates()[doc["template"]]
    accent = HexColor(theme["accent"])
    stream = BytesIO()
    c = canvas.Canvas(stream, pagesize=A4, pageCompression=1)
    c.setTitle(doc["title"])
    c.setAuthor(doc["personal"]["full_name"])
    width, height = A4
    margin = 43
    line_width = width - 2 * margin
    y = height - 42
    page_no = 1

    def footer():
        c.setFont("Vazirmatn", 8)
        c.setFillColor(HexColor("#64748B"))
        c.drawCentredString(width / 2, 24, str(page_no))

    def next_page():
        nonlocal y, page_no
        footer()
        c.showPage()
        page_no += 1
        c.setFillColor(accent)
        c.rect(0, height - 12, width, 12, fill=1, stroke=0)
        y = height - 43

    def ensure(space):
        if y - space < 45:
            next_page()

    def paragraph(text, size=10.5, bold=False, color="#172033", spacing=4):
        nonlocal y
        if not text:
            return
        font = "Vazirmatn-Bold" if bold else "Vazirmatn"
        leading = size * 1.8
        for line in wrap_lines(text, line_width, font, size):
            ensure(leading)
            c.setFillColor(HexColor(color))
            c.setFont(font, size)
            # Right align Persian, left align Latin-only lines (phone/email).
            if re.search(r"[\u0600-\u06ff\ufb50-\ufeff]", line):
                c.drawRightString(width - margin, y, line)
            else:
                c.drawString(margin, y, line)
            y -= leading
        y -= spacing

    def heading(text):
        nonlocal y
        ensure(78)  # Keep section title together with the first body lines.
        y -= 9
        paragraph(text, 12, True, theme["accent"], spacing=2)
        c.setStrokeColor(accent)
        c.setLineWidth(0.6)
        c.line(margin, y + 5, width - margin, y + 5)
        y -= 8

    # Size the blue name header to the wrapped name instead of clipping it.
    name_lines = list(wrap_lines(doc["personal"]["full_name"], line_width, "Vazirmatn-Bold", 23))
    header_height = 40 + len(name_lines) * 23 * 1.8
    c.setFillColor(accent)
    c.rect(0, height - header_height, width, header_height, fill=1, stroke=0)
    paragraph(doc["personal"]["full_name"], 23, True, "#FFFFFF")
    y = height - header_height - 24
    paragraph(doc["personal"]["headline"], 11)
    for key in ("email", "phone", "city"):
        paragraph(doc["personal"][key], 9, color="#475569", spacing=0)
    labels = {"summary": "دربارهٔ من", "education": "تحصیلات", "experience": "تجربه و پروژه‌ها", "skills": "مهارت‌ها"}
    for kind in theme["section_order"]:
        data = doc["personal"]["summary"] if kind == "summary" else doc[kind]
        if not data:
            continue
        heading(labels[kind])
        if kind == "summary":
            paragraph(data)
        elif kind == "skills":
            paragraph("  •  ".join(data))
        else:
            for item in data:
                ensure(64)
                title = item["degree"] if kind == "education" else item["role"]
                org = item["institution"] if kind == "education" else item["organization"]
                paragraph(title, 11, True)
                paragraph(" | ".join(filter(None, [org, item["period"]])), 9, color="#475569")
                paragraph(item["description"])
                y -= 4
    footer()
    c.save()
    return stream.getvalue()


def generate_pdf(document, output_path=None):
    """Desktop convenience API. Android UI uses FilePicker + bytes (SAF)."""
    path = Path(output_path) if output_path else Path.home() / "Downloads" / "ResumeForge-resume.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes(document))
    return path
