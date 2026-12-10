"""Local PDF and plain-text exporters for cover letters."""
from io import BytesIO
import re

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics

from logic.cover_letters import render_variables, validate_cover_letter
from logic.pdf_generator import register_fonts, visual
from logic.resume_engine import blank_resume, templates
from logic.sections import effective_theme


def _wrap(text, width, font, size, rtl):
    """Wrap by rendered width; support long unbroken e-mail/address tokens."""
    for paragraph in str(text or "").splitlines() or [""]:
        current = ""
        for word in paragraph.split():
            candidate = f"{current} {word}".strip()
            rendered = visual(candidate) if rtl else candidate
            if pdfmetrics.stringWidth(rendered, font, size) <= width:
                current = candidate
                continue
            if current:
                yield current
                current = ""
            for char in word:
                rendered = visual(current + char) if rtl else current + char
                if current and pdfmetrics.stringWidth(rendered, font, size) > width:
                    yield current
                    current = ""
                current += char
        yield current


def cover_letter_text(letter, resume=None):
    doc = validate_cover_letter(letter)
    resume = resume or blank_resume()
    person = resume.get("personal", {})
    is_fa = doc["language"] == "fa"
    lines = [person.get("full_name", ""), person.get("headline", ""),
             " · ".join(value for value in (person.get("email", ""), person.get("phone", ""), person.get("city", "")) if value)]
    lines = [value for value in lines if value]
    label = "موضوع" if is_fa else "Subject"
    target = doc["job_title"] or ("[عنوان شغلی]" if is_fa else "[Job title]")
    company = doc["company"] or ("[شرکت/سازمان]" if is_fa else "[Company/organization]")
    lines.extend([f"{label}: {target} — {company}", "", render_variables(doc["opening"], target, company),
                  "", render_variables(doc["body"], target, company)])
    if doc["closing_enabled"] and doc["closing"].strip():
        lines.extend(["", render_variables(doc["closing"], target, company)])
    lines.extend(["", "با احترام،" if is_fa else "Sincerely,", person.get("full_name", "") or ("[نام شما]" if is_fa else "[Your name]")])
    return "\n".join(lines).strip() + "\n"


def cover_letter_txt_bytes(letter, resume=None):
    return cover_letter_text(letter, resume).encode("utf-8")


def cover_letter_pdf_bytes(letter, resume=None):
    doc = validate_cover_letter(letter)
    resume = resume or blank_resume()
    template = templates().get(resume.get("template", "classic"), templates()["classic"])
    theme = effective_theme(resume, template)
    accent = theme.get("accent", "#3B82F6")
    is_fa = doc["language"] == "fa"
    person = resume.get("personal", {})
    name = person.get("full_name", "") or ("[نام شما]" if is_fa else "[Your name]")
    job = doc["job_title"] or ("[عنوان شغلی]" if is_fa else "[Job title]")
    company = doc["company"] or ("[شرکت/سازمان]" if is_fa else "[Company/organization]")
    register_fonts()
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
    page_w, page_h = A4
    layout = theme.get("layout", "banner")
    margin = 52
    left = margin + (14 if layout == "sidebar" else 0)
    right = page_w - margin
    width = right - left
    rtl = is_fa

    def draw(value, y, font="Vazirmatn", size=10.5, color="#172033", align_rtl=rtl):
        text = str(value or "")
        pdf.setFont(font, size)
        pdf.setFillColor(HexColor(color))
        rendered = visual(text) if align_rtl else text
        if align_rtl:
            pdf.drawRightString(right, y, rendered)
        else:
            pdf.drawString(left, y, rendered)

    def paragraph(value, y, size=10.5, color="#172033", gap=5):
        value = render_variables(value, job, company)
        lines = list(_wrap(value, width, "Vazirmatn", size, rtl))
        line_height = size * 1.85
        if y - line_height * len(lines) < 48:
            pdf.showPage()
            y = page_h - 56
        for line in lines:
            draw(line, y, size=size, color=color)
            y -= line_height
        return y - gap

    # Reuse the selected résumé's visual language: sidebar rail, executive banner,
    # restrained ATS/minimal rule, or the standard colored banner.
    if layout == "sidebar":
        pdf.setFillColor(HexColor(theme.get("sidebar", accent)))
        pdf.rect(0, 0, 12, page_h, fill=1, stroke=0)
        pdf.setStrokeColor(HexColor(accent))
        pdf.setLineWidth(1.6)
        pdf.line(left, page_h - 48, right, page_h - 48)
        y = page_h - 76
        draw(name, y, "Vazirmatn-Bold", 19, accent)
        y -= 24
    elif layout in ("minimal", "compact"):
        pdf.setStrokeColor(HexColor(accent))
        pdf.setLineWidth(2.5)
        pdf.line(left, page_h - 44, right, page_h - 44)
        y = page_h - 72
        draw(name, y, "Vazirmatn-Bold", 19, accent)
        y -= 25
    elif layout == "executive":
        pdf.setFillColor(HexColor(theme.get("header", accent)))
        pdf.rect(left - 10, page_h - 118, width + 20, 82, fill=1, stroke=0)
        pdf.setFillColor(white)
        pdf.setFont("Vazirmatn-Bold", 19)
        rendered = visual(name) if rtl else name
        pdf.drawCentredString(page_w / 2, page_h - 66, rendered)
        y = page_h - 91
    else:
        pdf.setFillColor(HexColor(theme.get("header", accent)))
        pdf.roundRect(left - 10, page_h - 112, width + 20, 75, 10, fill=1, stroke=0)
        pdf.setFillColor(white)
        pdf.setFont("Vazirmatn-Bold", 18)
        rendered = visual(name) if rtl else name
        if rtl:
            pdf.drawRightString(right, page_h - 63, rendered)
        else:
            pdf.drawString(left, page_h - 63, rendered)
        y = page_h - 82
    contact = "  ·  ".join(value for value in
                            (person.get("headline", ""), person.get("email", ""), person.get("phone", ""), person.get("city", "")) if value)
    if contact:
        contact_color = "#FFFFFF" if layout in ("executive", "banner") else "#475569"
        y = paragraph(contact, y, size=8.5, color=contact_color, gap=12)
    subject = (f"موضوع: {job} — {company}" if is_fa else f"Re: {job} — {company}")
    y = paragraph(subject, y, size=13, color=accent, gap=13)
    y = paragraph(doc["opening"], y, gap=12)
    y = paragraph(doc["body"], y, gap=12)
    if doc["closing_enabled"] and doc["closing"].strip():
        y = paragraph(doc["closing"], y, gap=12)
    signoff = "با احترام،" if is_fa else "Sincerely,"
    y = paragraph(signoff, y, gap=2)
    paragraph(name, y, size=11, color=accent)
    pdf.save()
    return buffer.getvalue()


def cover_letter_filename(letter, resume=None, extension="pdf"):
    doc = validate_cover_letter(letter)
    person = (resume or {}).get("personal", {})
    raw = "-".join(value for value in (person.get("full_name", ""), doc["job_title"], "Cover-Letter") if value)
    raw = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", " ", raw)
    raw = re.sub(r"\s+", "-", raw.strip())[:120].strip("-._") or "Cover-Letter"
    return f"{raw}.{extension}"
