"""Offline Persian PDF with multiple layouts: banner, executive, minimal, compact (ATS), sidebar.

Canvas text (not markup) prevents user data being interpreted as ReportLab XML.
Photos are normalised to circular JPEGs (already JPEG-normalised by the editor).
Pagination supports long paragraphs and unbroken tokens without clipping.
"""
from io import BytesIO
from pathlib import Path
import base64
import re
import threading
import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageOps
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor, white
from reportlab.lib.utils import ImageReader
from config import ASSETS_DIR
from logic.resume_engine import PHOTO_PREFIX, templates, validate_resume
from logic.sections import LABELS, effective_theme, section_label, visible_sections

_FONT_LOCK = threading.Lock()
# Old python-bidi does not support Unicode bidi isolates; ignore presentation controls.
_BIDI_CONTROLS = dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"), None)
_PERSIAN_RE = re.compile(r"[\u0600-\u06ff\ufb50-\ufeff]")

TITLE_FIELD = {"education": "degree", "experience": "role", "projects": "name", "certifications": "title", "awards": "title",
               "volunteering": "role", "publications": "title", "references": "name"}
SUB_FIELDS = {"education": ("institution", "field_of_study", "period"), "experience": ("organization", "period"),
              "certifications": ("issuer", "period"), "awards": ("period",),
              "volunteering": ("organization", "period"), "publications": ("publication", "period"),
              "references": ("role", "organization", "email", "phone")}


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


def photo_reader(data_url):
    """Decode a validated JPEG data URL into a circular RGBA image for embedding."""
    raw = base64.b64decode(data_url[len(PHOTO_PREFIX):])
    img = Image.open(BytesIO(raw))
    img = ImageOps.exif_transpose(img).convert("RGB")
    side = min(img.size)
    img = img.crop(((img.width - side) // 2, (img.height - side) // 2,
                    (img.width - side) // 2 + side, (img.height - side) // 2 + side))
    size = 420
    img = img.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    out = Image.new("RGBA", (size, size))
    out.paste(img, (0, 0), mask)
    buf = BytesIO()
    out.save(buf, "PNG")
    buf.seek(0)
    return buf


class Flow:
    """Paginated single/double-column text flow shared by all layouts."""

    def __init__(self, doc, theme, layout):
        self.doc, self.theme, self.layout = doc, theme, layout
        self.compact = layout == "compact"
        self.accent = "#111111" if self.compact else theme.get("accent", "#3B82F6")
        self.width, self.height = A4
        self.page_no = 1
        self.margin = 36 if self.compact else (44 if layout != "minimal" else 52)
        self.set_region(self.margin, self.width - self.margin)

    # -- geometry ---------------------------------------------------------
    def set_region(self, x, right):
        self.x = x
        self.right = right
        self.line_width = right - x
        self.y = self.height - (36 if self.compact else 42)

    def expand_region(self):
        self.set_region(self.margin, self.width - self.margin)

    def footer(self, c):
        c.setFont("Vazirmatn", 8)
        c.setFillColor(HexColor("#64748B"))
        c.drawCentredString(self.width / 2, 18 if self.compact else 24, str(self.page_no))

    def next_page(self, c):
        self.footer(c)
        c.showPage()
        self.page_no += 1
        self.expand_region()
        if self.compact:
            self.y = self.height - 34
        else:
            c.setFillColor(HexColor(self.accent))
            c.rect(0, self.height - 10, self.width, 10, fill=1, stroke=0)
            c.setFont("Vazirmatn-Bold", 8)
            c.setFillColor(HexColor("#64748B"))
            c.drawRightString(self.width - self.margin, self.height - 24,
                              visual(self.doc["personal"]["full_name"]))
            self.y = self.height - 44

    def ensure(self, c, space):
        if self.y - space < 40:
            self.next_page(c)

    # -- text primitives --------------------------------------------------
    def paragraph(self, c, text, size=10.5, bold=False, color="#172033", spacing=4):
        if not text:
            return
        font = "Vazirmatn-Bold" if bold else "Vazirmatn"
        size = size * (0.9 if self.compact else 1.0)
        leading = size * (1.5 if self.compact else 1.75)
        for line in wrap_lines(text, self.line_width, font, size):
            self.ensure(c, leading)
            c.setFillColor(HexColor(color))
            c.setFont(font, size)
            if _PERSIAN_RE.search(line):
                c.drawRightString(self.right, self.y, line)
            else:
                c.drawString(self.x, self.y, line)
            self.y -= leading
        self.y -= spacing

    def heading(self, c, text):
        self.ensure(c, 70)
        self.y -= 8 if not self.compact else 5
        size = 11 if not self.compact else 10
        self.paragraph(c, text, size, True, self.accent, spacing=1 if self.compact else 2)
        c.setStrokeColor(HexColor(self.accent))
        c.setLineWidth(0.5 if self.compact else 0.7)
        c.line(self.x, self.y + 4, self.right, self.y + 4)
        self.y -= 5 if self.compact else 7

    def entry(self, c, title_text, sub_text, body_text):
        self.ensure(c, 60)
        self.paragraph(c, title_text, 11 if not self.compact else 10, True)
        self.paragraph(c, sub_text, 8.5, color="#475569", spacing=2)
        self.paragraph(c, body_text)
        self.y -= 2 if self.compact else 4

    # -- sections ---------------------------------------------------------
    def render_section(self, c, kind):
        doc = self.doc
        data = doc["personal"]["summary"] if kind == "summary" else doc[kind]
        if not data:
            return
        self.heading(c, section_label(doc, kind))
        if kind == "summary":
            self.paragraph(c, data)
        elif kind in ("skills", "interests"):
            self.paragraph(c, "  •  ".join(data))
        elif kind == "languages":
            self.paragraph(c, "   |   ".join(f"{i['name']} — {i['level']}" if i["level"] else i["name"] for i in data))
        elif kind == "links":
            for item in data:
                self.paragraph(c, f"{item['label']}: {item['url']}" if item["label"] else item["url"], 9, color="#1D4ED8", spacing=1)
        else:
            for item in data:
                if kind in TITLE_FIELD:
                    title = item[TITLE_FIELD[kind]] or item.get("field_of_study", "") or item.get("institution", "")
                    sub = "  |  ".join(filter(None, (item.get(f, "") for f in SUB_FIELDS.get(kind, ()))))
                    self.entry(c, title, sub, item.get("description", ""))
                    if kind == "education":
                        if item.get("show_courses") and item.get("gpa"):
                            self.paragraph(c, f"معدل: {item['gpa']}", 9, color="#475569", spacing=2)
                        if item.get("thesis"):
                            self.entry(c, "پایان‌نامه / پروژهٔ پایانی", "", item["thesis"])
                        if item.get("show_courses") and item.get("featured_courses"):
                            self.paragraph(c, "دروس شاخص", 9.5, bold=True, color=self.accent, spacing=2)
                            for course in item["featured_courses"]:
                                course_title = course["name"] + (f" — نمره: {course['grade']}" if course["grade"] else "")
                                self.entry(c, course_title, "", course["note"])
                    if kind in ("projects", "publications") and item.get("link"):
                        self.paragraph(c, item["link"], 8.5, color="#1D4ED8", spacing=2)



def _header_banner(c, flow, doc):
    accent = flow.accent
    header_bg = "#111111" if flow.compact else flow.theme.get("header", accent)
    if flow.compact:
        header_bg = "#FFFFFF"
    name_lines = list(wrap_lines(doc["personal"]["full_name"], flow.line_width, "Vazirmatn-Bold", 22))
    has_photo = bool(doc["photo"]) and flow.theme.get("show_photo", True)
    banner_h = 34 + len(name_lines) * 22 * 1.75
    if has_photo:
        banner_h = max(banner_h, 30 + 96)
    photo_x = flow.x
    if flow.compact:
        flow.y = flow.height - 40
        flow.paragraph(c, doc["personal"]["full_name"], 19, True, "#111111", spacing=1)
        flow.paragraph(c, doc["personal"]["headline"], 10.5, bold=True, color="#111111", spacing=2)
        c.setStrokeColor(HexColor("#111111"))
        c.setLineWidth(1.2)
        c.line(flow.x, flow.y + 4, flow.right, flow.y + 4)
        flow.y -= 6
        return
    c.setFillColor(HexColor(header_bg))
    c.rect(0, flow.height - banner_h, flow.width, banner_h, fill=1, stroke=0)
    if flow.theme.get("layout") == "executive":
        c.setFillColor(HexColor(flow.theme.get("accent", "#B45309")))
        c.rect(0, flow.height - banner_h - 4, flow.width, 4, fill=1, stroke=0)
    text_right = flow.width - flow.margin
    if has_photo:
        photo = photo_reader(doc["photo"])
        c.drawImage(ImageReader(photo), photo_x, flow.height - banner_h / 2 - 48,
                    width=96, height=96, mask="auto")
        text_right = flow.width - flow.margin
    flow.y = flow.height - 26
    saved_x, saved_right = flow.x, flow.right
    flow.set_region(flow.margin + (110 if has_photo else 0), text_right)
    flow.paragraph(c, doc["personal"]["full_name"], 22, True, "#FFFFFF", spacing=2)
    flow.paragraph(c, doc["personal"]["headline"], 11, True, "#F8FAFC", spacing=0)
    flow.set_region(saved_x, saved_right)
    flow.y = flow.height - banner_h - 14


def _render_single_column(doc, theme, layout):
    stream = BytesIO()
    c = canvas.Canvas(stream, pagesize=A4, pageCompression=1)
    c.setTitle(doc["title"])
    c.setAuthor(doc["personal"]["full_name"])
    flow = Flow(doc, theme, layout)
    minimal = layout == "minimal"
    if minimal:
        name_color = theme["accent"]
        flow.y = flow.height - 34
        saved = (flow.x, flow.right)
        has_photo = bool(doc["photo"]) and theme.get("show_photo", True)
        if has_photo:
            photo = photo_reader(doc["photo"])
            c.drawImage(ImageReader(photo), flow.x, flow.height - 118,
                        width=84, height=84, mask="auto")
            flow.set_region(flow.x + 100, flow.right)
        flow.paragraph(c, doc["personal"]["full_name"], 21, True, name_color, spacing=2)
        flow.paragraph(c, doc["personal"]["headline"], 11, False, "#374151", spacing=0)
        flow.set_region(*saved)
        if has_photo:
            # Body text must start below the photo, not beside it.
            flow.y = min(flow.y, flow.height - 132)
        c.setStrokeColor(HexColor(theme["accent"]))
        c.setLineWidth(1.6)
        c.line(flow.x, flow.y, flow.right, flow.y)
        flow.y -= 12
    else:
        _header_banner(c, flow, doc)
    # Contact line
    contact_items = [doc["personal"][k] for k in ("email", "phone", "city") if doc["personal"][k]]
    if contact_items:
        flow.paragraph(c, "   ·   ".join(contact_items), 9, color="#111111" if flow.compact else "#475569", spacing=6)
    for kind in visible_sections(doc, theme):
        flow.render_section(c, kind)
    flow.footer(c)
    c.save()
    return stream.getvalue()


def _render_sidebar(doc, theme):
    stream = BytesIO()
    c = canvas.Canvas(stream, pagesize=A4, pageCompression=1)
    c.setTitle(doc["title"])
    c.setAuthor(doc["personal"]["full_name"])
    flow = Flow(doc, theme, "banner")
    flow.compact = False
    panel_w = 205
    accent = theme.get("sidebar", theme["accent"])
    has_photo = bool(doc["photo"]) and theme.get("show_photo", True)
    # Left panel (drawn first, full height on page 1)
    c.setFillColor(HexColor(accent))
    c.rect(0, 0, panel_w, flow.height, fill=1, stroke=0)
    pad = 16
    panel_x = pad
    panel_right = panel_w - pad
    y = flow.height - 34
    if has_photo:
        photo = photo_reader(doc["photo"])
        size = 104
        c.drawImage(ImageReader(photo), (panel_w - size) / 2, y - size,
                    width=size, height=size, mask="auto")
        y -= size + 16
    else:
        y -= 8

    def panel_text(text, size, bold=False, color="#FFFFFF", spacing=2):
        nonlocal y
        if y < 34:
            return  # Never draw panel content below the page edge.
        font = "Vazirmatn-Bold" if bold else "Vazirmatn"
        leading = size * 1.6
        for line in wrap_lines(text, panel_right - panel_x, font, size):
            if y < 34:
                return
            c.setFillColor(HexColor(color))
            c.setFont(font, size)
            # RTL panel: every line is flush to the inner (right) edge.
            c.drawRightString(panel_right, y, line)
            y -= leading
        y -= spacing

    def panel_heading(text):
        nonlocal y
        y -= 10
        panel_text(text, 10.5, True, "#E0E7FF", spacing=2)
        c.setStrokeColor(HexColor("#FFFFFF"))
        c.setLineWidth(0.5)
        c.line(panel_x, y + 2, panel_right, y + 2)
        y -= 4

    panel_heading("راه‌های ارتباطی")
    for k in ("email", "phone", "city"):
        if doc["personal"][k]:
            panel_text(doc["personal"][k], 8.5, color="#FFFFFF", spacing=1)
    panel_kinds = ("skills", "languages", "certifications", "interests", "links")
    for kind in visible_sections(doc, theme):
        if kind not in panel_kinds:
            continue
        data = doc[kind]
        if not data:
            continue
        panel_heading(section_label(doc, kind))
        if kind in ("skills", "interests"):
            panel_text("   •  ".join(data), 8.5, color="#FFFFFF", spacing=2)
        elif kind == "languages":
            for item in data:
                panel_text(f"{item['name']} — {item['level']}" if item["level"] else item["name"], 8.5, color="#FFFFFF", spacing=1)
        elif kind == "certifications":
            for item in data:
                panel_text(item["title"], 8.5, True, color="#FFFFFF", spacing=0)
                panel_text("  |  ".join(filter(None, (item["issuer"], item["period"]))), 7.5, color="#C7D2FE", spacing=2)
        elif kind == "links":
            for item in data:
                panel_text(f"{item['label']}: {item['url']}" if item["label"] else item["url"], 7.5, color="#E0E7FF", spacing=1)
    # Right column flow
    flow.x = panel_w + 20
    flow.right = flow.width - 40
    flow.line_width = flow.right - flow.x
    flow.y = flow.height - 46
    flow.paragraph(c, doc["personal"]["full_name"], 20, True, accent, spacing=2)
    flow.paragraph(c, doc["personal"]["headline"], 10.5, True, "#334155", spacing=8)
    for kind in visible_sections(doc, theme):
        if kind in panel_kinds:
            continue
        flow.render_section(c, kind)
    flow.footer(c)
    c.save()
    return stream.getvalue()


def pdf_bytes(document):
    doc = validate_resume(document)
    register_fonts()
    theme = effective_theme(doc, templates()[doc["template"]])
    layout = theme.get("layout", "banner")
    if layout == "sidebar":
        return _render_sidebar(doc, theme)
    return _render_single_column(doc, theme, layout)


def generate_pdf(document, output_path=None):
    """Desktop convenience API. Android UI uses FilePicker + bytes (SAF)."""
    path = Path(output_path) if output_path else Path.home() / "Downloads" / "ResumeForge-resume.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes(document))
    return path
