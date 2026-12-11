from io import BytesIO
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from logic.resume_engine import sample_resume, templates
from logic.pdf_generator import pdf_bytes, register_fonts, wrap_lines, generate_pdf
from logic.html_generator import html_bytes
from logic.docx_generator import docx_bytes
from logic.ats import ats_report


def test_pdf_valid_and_fonts_embedded(tmp_path):
    data = pdf_bytes(sample_resume())
    assert data.startswith(b"%PDF")
    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) >= 1
    descriptors = []
    for font in reader.pages[0]["/Resources"]["/Font"].values():
        obj = font.get_object()
        if "/FontDescriptor" in obj:
            descriptors.append(obj["/FontDescriptor"])
    assert len([d for d in descriptors if "/FontFile2" in d]) == 2
    path = generate_pdf(sample_resume(), tmp_path / "out.pdf")
    assert path.exists()


def test_pdf_long_multilingual_pagination():
    doc = sample_resume()
    doc["personal"]["summary"] = ("مدیریت زنجیره تأمین، Excel و ERP. " * 180)
    doc["experience"][0]["description"] = "A" * 3000
    reader = PdfReader(BytesIO(pdf_bytes(doc)))
    assert 2 < len(reader.pages) < 20


def test_wrapping_never_overflows():
    register_fonts()
    for line in wrap_lines("انبارداری " * 100 + "A" * 1000, 180):
        assert pdfmetrics.stringWidth(line, "Vazirmatn", 10.5) <= 180.1


def test_markup_is_text_in_both_formats():
    doc = sample_resume()
    doc["personal"]["summary"] = '<script>alert("x")</script><img src="https://evil.invalid/pixel"> & گزارش'
    html = html_bytes(doc).decode()
    assert "<script>" not in html
    assert '&lt;script&gt;' in html
    assert 'src="https://' not in html
    assert pdf_bytes(doc).startswith(b"%PDF")


def test_html_self_contained():
    html = html_bytes(sample_resume()).decode()
    assert html.count("data:font/ttf;base64,") == 2
    assert '<html lang="fa" dir="rtl">' in html
    assert "<script" not in html and "javascript:" not in html.lower()
    assert "Content-Security-Policy" in html


def test_all_templates_export_pdf_html_docx():
    import io as _io
    import zipfile
    from xml.etree import ElementTree as ET
    for template in templates():
        doc = sample_resume()
        doc["template"] = template
        pdf = pdf_bytes(doc)
        html = html_bytes(doc)
        docx = docx_bytes(doc)
        assert pdf.startswith(b"%PDF")
        assert b"<html" in html
        assert docx[:2] == b"PK"
        with zipfile.ZipFile(_io.BytesIO(docx)) as archive:
            for name in archive.namelist():
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(archive.read(name))
            document_xml = archive.read("word/document.xml").decode()
        assert "سارا احمدی" in document_xml


def test_docx_with_photo_embeds_media():
    import base64, io as _io
    import zipfile
    from PIL import Image
    img = Image.new("RGB", (120, 160), (1, 2, 3))
    buf = _io.BytesIO(); img.save(buf, "JPEG")
    doc = sample_resume()
    doc["photo"] = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    with zipfile.ZipFile(_io.BytesIO(docx_bytes(doc))) as archive:
        assert any(name.startswith("word/media/") for name in archive.namelist())


def test_ats_report_rewards_complete_sample():
    report = ats_report(sample_resume())
    assert report["score"] >= 70
    assert report["grade"] in ("خوب", "عالی")
    blank = sample_resume()
    for key in ("experience", "projects", "education", "certifications", "languages", "links", "awards", "skills", "interests"):
        blank[key] = []
    blank["personal"] = {"full_name": "", "headline": "", "email": "", "phone": "", "city": "", "summary": ""}
    assert ats_report(blank)["score"] == 0


def test_html_embeds_photo_but_compact_template_omits_it():
    import base64, io
    from PIL import Image
    img = Image.new("RGB", (80, 100), (40, 90, 150))
    buf = io.BytesIO(); img.save(buf, "JPEG")
    photo = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    doc = sample_resume()
    doc["photo"] = photo
    doc["template"] = "classic"
    assert photo.encode() in html_bytes(doc)
    doc["template"] = "ats"
    assert photo.encode() not in html_bytes(doc)


def test_presentation_settings_apply_to_html_docx_and_pdf():
    import zipfile
    doc = sample_resume()
    order = list(reversed(templates()[doc["template"]]["section_order"]))
    doc["presentation"] = {
        "section_order": order,
        "hidden_sections": ["skills"],
        "section_titles": {"summary": "خلاصهٔ تخصصی"},
        "accent": "#2563EB",
    }
    html = html_bytes(doc).decode("utf-8")
    assert "#2563EB" in html
    assert "خلاصهٔ تخصصی" in html
    assert "<h2>مهارت‌ها</h2>" not in html
    assert html.index("فعالیت‌های داوطلبانه") < html.index("خلاصهٔ تخصصی")
    generated = pdf_bytes(doc)
    assert generated.startswith(b"%PDF")
    with zipfile.ZipFile(BytesIO(docx_bytes(doc))) as archive:
        xml = archive.read("word/document.xml").decode()
    assert "خلاصهٔ تخصصی" in xml
    assert "مهارت‌ها" not in xml
    assert "2563EB" in xml
