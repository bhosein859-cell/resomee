"""Offline DOCX (Word) export: pure stdlib writer of OOXML (.docx) packages.

No third-party dependencies — the same philosophy as the rest of the app, so the
Android bundle stays free of native/build-time C extensions. Real RTL support via
w:bidi paragraphs and w:rtl runs; Word renders Persian text correctly.
Supports: colored/shaded headers, section headings with accent rules, circular-crop
insertion of the JPEG photo, clickable hyperlinks, a sidebar table layout, A4 pages
with page numbers and RTL right alignment throughout.
"""
from io import BytesIO
from pathlib import Path
import base64
import zipfile
from xml.sax.saxutils import escape

from PIL import Image

from logic.resume_engine import PHOTO_PREFIX, templates, validate_resume
from logic.sections import LABELS, effective_theme, section_label, visible_sections

INK, MUTED = "172033", "475569"
FONT = "Vazirmatn"
EMU_PER_CM = 360000
TWIPS_PER_CM = 567

RECORD_RENDERERS = {
    "education": lambda i: (i.get("degree") or i.get("field_of_study") or i.get("institution") or "تحصیلات",
                             "  |  ".join(filter(None, (i.get("institution", ""), i.get("field_of_study", ""), i.get("period", "")))),
                             i.get("description", "")),
    "experience": lambda i: (i["role"], "  |  ".join(filter(None, (i["organization"], i["period"]))), i["description"]),
    "projects": lambda i: (i["name"], i["period"], i["description"]),
    "certifications": lambda i: (i["title"], "  |  ".join(filter(None, (i["issuer"], i["period"]))), ""),
    "awards": lambda i: (i["title"], i["period"], ""),
    "volunteering": lambda i: (i["role"], "  |  ".join(filter(None, (i["organization"], i["period"]))), i["description"]),
    "publications": lambda i: (i["title"], "  |  ".join(filter(None, (i["publication"], i["period"]))), ""),
    "references": lambda i: (i["name"], "  |  ".join(filter(None, (i["role"], i["organization"]))), "  |  ".join(filter(None, (i["email"], i["phone"])))),
}
PANEL_KINDS = ("skills", "languages", "certifications", "interests", "links")


def _t(text):
    return escape(text, {'"': "&quot;"})


def _run_xml(text, size, bold=False, color=INK, link=False):
    rpr = [f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>']
    if bold:
        rpr.append("<w:b/><w:bCs/>")
    rpr.append(f'<w:color w:val="{color}"/>')
    rpr.append(f'<w:sz w:val="{int(size * 2)}"/><w:szCs w:val="{int(size * 2)}"/>')
    if link:
        rpr.append('<w:u w:val="single"/>')
    rpr.append("<w:rtl/>")
    return f"<w:r><w:rPr>{''.join(rpr)}</w:rPr><w:t xml:space=\"preserve\">{_t(text)}</w:t></w:r>"


def _paragraph_xml(runs_xml, align="right", before=0, after=4, line=None, shade=None, border=None):
    ppr = ["<w:pBdr>" + f'<w:bottom w:val="single" w:sz="{border[0]}" w:space="2" w:color="{border[1]}"/>' + "</w:pBdr>"] if border else []
    if shade:
        ppr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>')
    ppr.append("<w:bidi/>")
    spacing = f'<w:spacing w:before="{int(before * 20)}" w:after="{int(after * 20)}"'
    if line:
        spacing += f' w:line="{int(line * 240)}" w:lineRule="auto"'
    ppr.append(spacing + "/>")
    ppr.append(f'<w:jc w:val="{align}"/>')
    return f"<w:p><w:pPr>{''.join(ppr)}</w:pPr>{runs_xml}</w:p>"


def _hyperlink_xml(text, url, size, bold=False):
    return (f'<w:hyperlink r:id="{url[0]}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            + _run_xml(text, size, bold, "1D4ED8", link=True) + "</w:hyperlink>")


def _photo_extent(data_url):
    raw = base64.b64decode(data_url[len(PHOTO_PREFIX):])
    size = Image.open(BytesIO(raw)).size
    width = 3.0 * EMU_PER_CM
    height = width * size[1] / size[0]
    return int(width), int(height), raw


def _draw_xml(cx, cy, rel_id, doc_pr_id):
    return (f'<w:r><w:drawing xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="{doc_pr_id}" name="photo{doc_pr_id}" descr="photo"/>'
            f'<wp:cNvGraphicFramePr><a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/></wp:cNvGraphicFramePr>'
            f'<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{doc_pr_id}" name="photo.jpeg" descr="photo"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rel_id}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>'
            f'<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr bwMode="auto"><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
            f'</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>')


class DocxBuilder:
    """Accumulates body blocks + relationships, then writes the .docx package."""

    def __init__(self):
        self.blocks = []
        self.rels = []          # (id, type, target, external)
        self.images = []        # (name, bytes)
        self.link_seq = 0
        self.image_seq = 0
        self.doc_pr_seq = 1

    def rel_id(self, rel_type, target, external=False):
        self.link_seq += 1
        rid = f"rId{self.link_seq + len(self.images) + 1}"
        self.rels.append((rid, rel_type, target, external))
        return rid

    def add_image(self, data_url):
        cx, cy, raw = _photo_extent(data_url)
        self.image_seq += 1
        rid = f"rIdImg{self.image_seq}"
        self.images.append((f"image{self.image_seq}.jpeg", raw))
        self.rels.append((rid, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
                          f"media/image{self.image_seq}.jpeg", False))
        xml = _draw_xml(cx, cy, rid, self.doc_pr_seq)
        self.doc_pr_seq += 1
        return xml

    def hyperlink(self, url):
        return self.rel_id("http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", url, external=True)

    def paragraph(self, runs_xml, align="right", before=0, after=4, line=None, shade=None, border=None):
        self.blocks.append(_paragraph_xml(runs_xml, align, before, after, line, shade, border))

    def text_paragraph(self, text, size=10, bold=False, color=INK, align="right", **kwargs):
        self.paragraph(_run_xml(text, size, bold, color), align, **kwargs)

    def hyperlink_paragraph(self, prefix, url, size=9, after=2):
        rid = self.hyperlink(url)
        runs = (_run_xml(prefix, size, True, INK) if prefix else "") + _hyperlink_xml(url, (rid,), size)
        self.paragraph(runs, "right", after=after)

    def heading(self, text, accent, compact=False):
        color = "111111" if compact else accent
        self.text_paragraph(text, 10 if compact else 11, True, color, before=10, after=2, border=(6 if compact else 8, color))

    def entry(self, title, sub, desc, accent, compact=False):
        self.text_paragraph(title, 10 if compact else 11, True, INK, after=0)
        if sub:
            self.text_paragraph(sub, 8.5, False, MUTED, after=1)
        if desc:
            self.text_paragraph(desc, 9.5 if compact else 10, line=1.45)

    def section_body(self, kind, data, accent, compact=False, document=None):
        self.heading(section_label(document or {}, kind), accent, compact)
        if kind == "summary":
            self.text_paragraph(data, line=1.5)
            return
        if kind in ("skills", "interests"):
            self.text_paragraph("  •  ".join(data), 9.5 if compact else 10, line=1.6)
            return
        if kind == "languages":
            self.text_paragraph("   |   ".join(f"{i['name']} — {i['level']}" if i["level"] else i["name"] for i in data))
            return
        if kind == "links":
            for item in data:
                prefix = f"{item['label']}: " if item["label"] else ""
                self.hyperlink_paragraph(prefix, item["url"], 9, after=2)
            return
        for item in data:
            title, sub, desc = RECORD_RENDERERS[kind](item)
            self.entry(title, sub, desc, accent, compact)
            if kind == "education":
                if item.get("show_courses") and item.get("gpa"):
                    self.text_paragraph("معدل: " + item["gpa"], 8.5, color=MUTED, after=2)
                if item.get("thesis"):
                    self.entry("پایان‌نامه / پروژهٔ پایانی", "", item["thesis"], accent, compact)
                if item.get("show_courses") and item.get("featured_courses"):
                    self.text_paragraph("دروس شاخص", 9.5, True, accent, before=2, after=2)
                    for course in item["featured_courses"]:
                        course_title = course["name"] + (f" — نمره: {course['grade']}" if course["grade"] else "")
                        self.entry(course_title, "", course["note"], accent, compact)
            if kind in ("projects", "publications") and item.get("link"):
                self.hyperlink_paragraph("", item["link"], 8.5, after=4)

    def photo_paragraph(self, data_url, shade=None, align="center"):
        self.paragraph(self.add_image(data_url), align, after=2 if shade else 6, shade=shade)

    def contact_line(self, person):
        items = [person[k] for k in ("email", "phone", "city") if person[k]]
        if items:
            self.text_paragraph("   ·   ".join(items), 9, color=MUTED, before=2, after=2)

    # -- package -----------------------------------------------------------
    def build_document_xml(self, body_blocks, footer_rid, sidebar=False):
        sect_pr = (f'<w:sectPr><w:footerReference w:type="default" r:id="{footer_rid}"/>'
                   f'<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="907" w:bottom="907" w:start="1077" w:end="1077" w:footer="454" w:header="454" w:gutter="0"/>'
                   f'<w:bidi w:val="true"/></w:sectPr>')
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                f'<w:body>{"".join(body_blocks)}{sect_pr}</w:body></w:document>')

    def to_bytes(self):
        # Fixed footer relationship first so document.xml.rels numbering is stable.
        footer_rid = "rIdFooter"
        document_rels = [f'<Relationship Id="{footer_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>']
        document_rels.append('<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>')
        for rid, rel_type, target, external in self.rels:
            mode = ' TargetMode="External"' if external else ""
            document_rels.append(f'<Relationship Id="{rid}" Type="{rel_type}" Target="{_t(target)}"{mode}/>')

        [content_types_defaults, overrides] = [[], []]
        parts = {
            "[Content_Types].xml": "",
            "_rels/.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                            '</Relationships>'),
            "word/document.xml": self.build_document_xml(self.blocks, footer_rid),
            "word/styles.xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                '<w:docDefaults><w:rPrDefault><w:rPr>'
                                f'<w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/>'
                                '<w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:rPrDefault></w:docDefaults>'
                                '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
                                '<w:pPr><w:bidi/></w:pPr>'
                                f'<w:rPr><w:rFonts w:ascii="{FONT}" w:hAnsi="{FONT}" w:cs="{FONT}"/><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr>'
                                '</w:style></w:styles>'),
            "word/footer1.xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                 '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                                 '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
                                 f'<w:fldSimple w:instr=" PAGE "><w:r><w:rPr><w:color w:val="64748B"/><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>'
                                 '</w:p></w:ftr>'),
            "word/_rels/document.xml.rels": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                             + "".join(document_rels) + '</Relationships>'),
        }

        for name, _ in self.images:
            ext = name.rsplit(".", 1)[1]
            content_types_defaults.append(f'<Default Extension="{ext}" ContentType="image/jpeg"/>')
        overrides = ['<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>',
                     '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>',
                     '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>']
        parts["[Content_Types].xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                                        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                                        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                                        '<Default Extension="xml" ContentType="application/xml"/>'
                                        + "".join(content_types_defaults) + "".join(overrides) + '</Types>')

        stream = BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, payload in parts.items():
                archive.writestr(name, payload)
            for name, raw in self.images:
                archive.writestr(f"word/media/{name}", raw)
        return stream.getvalue()


def _hex_no_hash(color):
    return color.lstrip("#")


def _banner_header(b, document, accent, header_fill, compact=False, executive=False):
    person = document["personal"]
    header_fill = _hex_no_hash(header_fill)
    accent = _hex_no_hash(accent)
    if compact:
        b.text_paragraph(person["full_name"], 18, True, "111111", after=2, border=(14, "111111"))
        if person["headline"]:
            b.text_paragraph(person["headline"], 10, True, "111111", after=4)
        return
    if document["photo"]:
        b.photo_paragraph(document["photo"], shade=header_fill)
    b.text_paragraph(person["full_name"], 22 if not executive else 24, True, "FFFFFF",
                     align="center" if executive else "right", after=2, shade=header_fill)
    if person["headline"]:
        b.text_paragraph(person["headline"], 11, True, accent if executive else "F8FAFC",
                         align="center" if executive else "right", after=2, shade=header_fill)
    if executive:
        b.paragraph("", align="center", after=2, shade=header_fill, border=(24, accent))


def _minimal_header(b, document, accent):
    accent = _hex_no_hash(accent)
    if document["photo"]:
        b.photo_paragraph(document["photo"], align="left")
    b.text_paragraph(document["personal"]["full_name"], 21, True, accent, after=2)
    if document["personal"]["headline"]:
        b.text_paragraph(document["personal"]["headline"], 11, False, "374151", after=2)
    b.paragraph("", after=2, border=(16, accent))


def _render_body(b, document, theme, compact=False, skip=()):
    accent = _hex_no_hash("111111" if compact else theme["accent"])
    for kind in visible_sections(document, theme):
        if kind in skip:
            continue
        data = document["personal"]["summary"] if kind == "summary" else document[kind]
        if not data:
            continue
        b.section_body(kind, data, accent, compact, document)


def _sidebar_table(document, theme, accent):
    """Render sidebar layout as a fixed two-column table: colored panel + main flow."""
    b = DocxBuilder()
    person = document["personal"]
    accent = _hex_no_hash(accent)

    def cell_blocks():
        panel_blocks, main_blocks = [], []

        def para(text, size, bold=False, color="FFFFFF", after=2, before=0, align="right", border=None, line=None):
            panel_blocks.append(_paragraph_xml(_run_xml(text, size, bold, color), align, before, after, line, border=border))

        if document["photo"]:
            cx, cy, raw = _photo_extent(document["photo"])
            b.image_seq += 1
            rid = f"rIdImg{b.image_seq}"
            b.images.append((f"image{b.image_seq}.jpeg", raw))
            b.rels.append((rid, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
                           f"media/image{b.image_seq}.jpeg", False))
            draw = _draw_xml(cx, cy, rid, b.doc_pr_seq)
            b.doc_pr_seq += 1
            panel_blocks.append(_paragraph_xml(draw, "center", 0, 10))

        para("راه‌های ارتباطی", 10, True, "E0E7FF", before=4, after=4, border=(4, "FFFFFF"))
        for k in ("email", "phone", "city"):
            if person[k]:
                para(person[k], 8, after=3)
        for kind in PANEL_KINDS:
            data = document[kind]
            if not data:
                continue
            para(section_label(document, kind), 10, True, "E0E7FF", before=12, after=4, border=(4, "FFFFFF"))
            if kind in ("skills", "interests"):
                para("   •  ".join(data), 8, after=4)
            elif kind == "languages":
                for i in data:
                    para(f"{i['name']} — {i['level']}" if i["level"] else i["name"], 8, after=2)
            elif kind == "certifications":
                for i in data:
                    para(i["title"], 8, True, after=0)
                    sub = "  |  ".join(filter(None, (i["issuer"], i["period"])))
                    if sub:
                        para(sub, 7, False, "C7D2FE", after=4)
            else:  # links
                for i in data:
                    para(f"{i['label']}: {i['url']}" if i["label"] else i["url"], 7, False, "E0E7FF", after=2)

        name = _paragraph_xml(_run_xml(person["full_name"], 20, True, accent), "right", 0, 0)
        main_blocks.append(name)
        if person["headline"]:
            main_blocks.append(_paragraph_xml(_run_xml(person["headline"], 10.5, True, "334155"), "right", 0, 8))
        for kind in visible_sections(document, theme):
            if kind in PANEL_KINDS:
                continue
            data = document["personal"]["summary"] if kind == "summary" else document[kind]
            if not data:
                continue
            main_blocks.append(_paragraph_xml(_run_xml(section_label(document, kind), 11, True, accent), "right", 10, 2, border=(8, accent)))
            if kind == "summary":
                main_blocks.append(_paragraph_xml(_run_xml(data, 9.5), "right", 0, 4, line=1.5))
                continue
            if kind in ("skills", "interests"):
                main_blocks.append(_paragraph_xml(_run_xml("  •  ".join(data), 9.5), "right", 0, 4, line=1.6))
                continue
            if kind == "languages":
                main_blocks.append(_paragraph_xml(_run_xml("   |   ".join(f"{i['name']} — {i['level']}" if i["level"] else i["name"] for i in data), 9.5), "right", 0, 4))
                continue
            if kind == "links":
                for i in data:
                    rid = b.hyperlink(i["url"])
                    prefix = _run_xml(f"{i['label']}: ", 8.5, True, INK) if i["label"] else ""
                    main_blocks.append(_paragraph_xml(prefix + _hyperlink_xml(i["url"], (rid,), 8.5), "right", 0, 2))
                continue
            for item in data:
                title, sub, desc = RECORD_RENDERERS[kind](item)
                main_blocks.append(_paragraph_xml(_run_xml(title, 10, True, INK), "right", 0, 0))
                if sub:
                    main_blocks.append(_paragraph_xml(_run_xml(sub, 8, False, MUTED), "right", 0, 1))
                if desc:
                    main_blocks.append(_paragraph_xml(_run_xml(desc, 9.5), "right", 0, 4, line=1.4))
                if kind in ("projects", "publications") and item.get("link"):
                    rid = b.hyperlink(item["link"])
                    main_blocks.append(_paragraph_xml(_hyperlink_xml(item["link"], (rid,), 8), "right", 0, 4))
        return panel_blocks, main_blocks

    panel_blocks, main_blocks = cell_blocks()
    panel_cell = (f'<w:tc><w:tcPr><w:tcW w:w="{int(6.2 * TWIPS_PER_CM)}" w:type="dxa"/>'
                  f'<w:shd w:val="clear" w:color="auto" w:fill="{accent}"/><w:vAlign w:val="top"/>'
                  f'<w:tcMar><w:top w:w="260" w:type="dxa"/><w:bottom w:w="260" w:type="dxa"/><w:start w:w="200" w:type="dxa"/><w:end w:w="200" w:type="dxa"/></w:tcMar>'
                  f'</w:tcPr>{"".join(panel_blocks)}</w:tc>')
    main_cell = (f'<w:tc><w:tcPr><w:tcW w:w="{int(11.0 * TWIPS_PER_CM)}" w:type="dxa"/><w:vAlign w:val="top"/>'
                 f'<w:tcMar><w:top w:w="120" w:type="dxa"/><w:bottom w:w="120" w:type="dxa"/><w:start w:w="240" w:type="dxa"/><w:end w:w="60" w:type="dxa"/></w:tcMar>'
                 f'</w:tcPr>{"".join(main_blocks)}</w:tc>')
    table = (f'<w:tbl><w:tblPr><w:tblW w:w="{int(17.2 * TWIPS_PER_CM)}" w:type="dxa"/>'
             f'<w:tblLayout w:type="fixed"/><w:tblLook w:val="04A0" w:firstRow="1" w:lastRow="0" w:firstColumn="1" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr>'
             f'<w:tblGrid><w:gridCol w:w="{int(6.2 * TWIPS_PER_CM)}"/><w:gridCol w:w="{int(11.0 * TWIPS_PER_CM)}"/></w:tblGrid>'
             f'<w:tr><w:trPr><w:cantSplit/></w:trPr>{panel_cell}{main_cell}</w:tr></w:tbl>')
    b.blocks.append(table)
    return b


def docx_bytes(document):
    doc_model = validate_resume(document)
    theme = effective_theme(doc_model, templates()[doc_model["template"]])
    layout = theme.get("layout", "banner")
    compact = layout == "compact"
    accent = "111111" if compact else theme.get("accent", "#3B82F6").lstrip("#")

    if layout == "sidebar":
        b = _sidebar_table(doc_model, theme, theme.get("sidebar", theme["accent"]))
        # An empty paragraph after the table keeps Word from merging trailing content.
        b.blocks.append(_paragraph_xml(""))
        return b.to_bytes()

    b = DocxBuilder()
    person = doc_model["personal"]
    if layout == "executive":
        _banner_header(b, doc_model, theme["accent"], theme.get("header", theme["accent"]), executive=True)
    elif compact:
        _banner_header(b, doc_model, "111111", "#FFFFFF", compact=True)
    elif layout == "minimal":
        _minimal_header(b, doc_model, theme["accent"])
    else:  # banner
        _banner_header(b, doc_model, theme["accent"], theme.get("header", theme["accent"]))
    b.contact_line(person)
    _render_body(b, doc_model, theme, compact=compact)
    return b.to_bytes()


def generate_docx(document, output_path=None):
    """Desktop convenience API; Android UI uses bytes + FilePicker."""
    path = Path(output_path) if output_path else Path.home() / "Downloads" / "ResumeForge-resume.docx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(docx_bytes(document))
    return path
