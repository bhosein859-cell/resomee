from io import BytesIO
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from logic.resume_engine import sample_resume
from logic.pdf_generator import pdf_bytes, register_fonts, wrap_lines, generate_pdf
from logic.html_generator import html_bytes


def test_pdf_valid_and_fonts_embedded(tmp_path):
    data = pdf_bytes(sample_resume())
    assert data.startswith(b"%PDF")
    reader = PdfReader(BytesIO(data))
    assert len(reader.pages) == 1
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
    assert "<script" not in html and 'href="http' not in html
    assert "Content-Security-Policy" in html


def test_all_templates_export():
    for template in ("classic", "operations"):
        doc = sample_resume()
        doc["template"] = template
        assert pdf_bytes(doc)
        assert html_bytes(doc)
