"""One portable HTML file: embedded fonts/photo, no JS, no remote resources.

Layouts mirror the PDF: banner, executive, minimal, compact (ATS), sidebar.
"""
import base64
from html import escape
from config import ASSETS_DIR
from logic.resume_engine import templates, validate_resume
from logic.sections import LABELS, effective_theme, section_label, visible_sections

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


def html_bytes(document):
    doc = validate_resume(document)
    theme = effective_theme(doc, templates()[doc["template"]])
    layout = theme.get("layout", "banner")
    compact = layout == "compact"
    accent = "#111111" if compact else theme.get("accent", "#3B82F6")
    header_bg = "#FFFFFF" if compact else theme.get("header", accent)
    sidebar_bg = theme.get("sidebar", accent)
    show_photo = compact is False and bool(doc["photo"]) and theme.get("show_photo", True)

    def esc(value):
        return escape(str(value), quote=True)

    def para(value, cls=""):
        return f'<p class="{cls}" dir="auto">{esc(value)}</p>' if value else ""

    def photo_html(size):
        if not show_photo:
            return ""
        return f'<img class="photo" style="width:{size}px;height:{size}px" src="{esc(doc["photo"])}" alt="عکس پروفایل">'

    def section_html(kind):
        data = doc["personal"]["summary"] if kind == "summary" else doc[kind]
        if not data:
            return ""
        if kind == "summary":
            body = para(data)
        elif kind in ("skills", "interests"):
            body = '<ul class="skills">' + "".join(f'<li dir="auto">{esc(s)}</li>' for s in data) + "</ul>"
        elif kind == "languages":
            body = '<p dir="auto">' + esc("   |   ".join(f"{i['name']} — {i['level']}" if i["level"] else i["name"] for i in data)) + "</p>"
        elif kind == "links":
            body = '<ul class="links">' + "".join(
                f'<li><a dir="auto" rel="noopener noreferrer" href="{esc(i["url"])}">{esc(i["label"] or i["url"])}</a></li>' for i in data) + "</ul>"
        else:
            body = ""
            for item in data:
                title, sub, desc = RECORD_RENDERERS[kind](item)
                body += (f'<article><h3 dir="auto">{esc(title)}</h3>'
                         + para(sub, "muted")
                         + (f'<p class="link" dir="auto"><a rel="noopener noreferrer" href="{esc(item["link"])}">{esc(item["link"])}</a></p>' if kind in ("projects", "publications") and item.get("link") else "")
                         + para(desc))
                if kind == "education":
                    if item.get("show_courses") and item.get("gpa"):
                        body += para("معدل: " + item["gpa"], "muted")
                    if item.get("thesis"):
                        body += '<p class="muted">عنوان پایان‌نامه / پروژهٔ پایانی:</p>' + para(item["thesis"])
                    if item.get("show_courses") and item.get("featured_courses"):
                        body += '<h4>دروس شاخص</h4><ul class="course-list">'
                        for course in item["featured_courses"]:
                            grade = f" — نمره: {course['grade']}" if course["grade"] else ""
                            body += f'<li><strong dir="auto">{esc(course["name"] + grade)}</strong>{para(course["note"], "muted")}</li>'
                        body += "</ul>"
                body += "</article>"
        return f'<section><h2>{esc(section_label(doc, kind))}</h2>{body}</section>'

    contact_items = [doc["personal"][k] for k in ("email", "phone", "city") if doc["personal"][k]]
    contact = "".join(f'<span dir="auto">{esc(v)}</span>' for v in contact_items)
    panel_kinds = ("skills", "languages", "certifications", "interests", "links")

    def panel_section(kind):
        data = doc[kind]
        if not data:
            return ""
        if kind in ("skills", "interests"):
            body = "<p>" + esc("   •  ".join(data)) + "</p>"
        elif kind == "languages":
            body = "".join(f"<p dir='auto'>{esc(i['name'])}{(' — ' + esc(i['level'])) if i['level'] else ''}</p>" for i in data)
        elif kind == "certifications":
            body = "".join(f"<p><strong dir='auto'>{esc(i['title'])}</strong><br><span class='panel-muted' dir='auto'>{esc('  |  '.join(filter(None, (i['issuer'], i['period']))))}</span></p>" for i in data)
        else:  # links
            body = "".join(f"<p><a dir='auto' rel='noopener noreferrer' href='{esc(i['url'])}'>{esc(i['label'] or i['url'])}</a></p>" for i in data)
        return f'<div class="panel-block"><h3>{esc(section_label(doc, kind))}</h3>{body}</div>'

    fonts = []
    for weight, name in ((400, "Regular"), (700, "Bold")):
        data = base64.b64encode((ASSETS_DIR / "fonts" / f"Vazirmatn-{name}.ttf").read_bytes()).decode("ascii")
        fonts.append(f"@font-face{{font-family:Vazirmatn;src:url(data:font/ttf;base64,{data}) format('truetype');font-weight:{weight};font-display:swap}}")
    person = doc["personal"]
    ordered = visible_sections(doc, theme)
    sections = "".join(section_html(k) for k in ordered if layout != "sidebar" or k not in panel_kinds)

    common_css = """
*{box-sizing:border-box}body{margin:0;background:#edf2f7;color:#172033;font:15px/1.95 Vazirmatn,sans-serif}
main{max-width:920px;margin:44px auto;background:white;border-radius:20px;overflow:hidden;box-shadow:0 12px 60px #10254412}
h1{margin:0;font-size:32px;line-height:1.6}h2{font-size:19px;color:var(--accent);border-bottom:1px solid #dbe4ed;padding-bottom:8px;margin:24px 0 12px}
h3{font-size:16px;margin:14px 0 2px}p{white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0}.muted{color:#64748b;font-size:13px}
article{break-inside:avoid}.skills{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0;margin:0}.skills li{background:#f1f5f9;border:1px solid #e2e8f0;border-radius:8px;padding:5px 12px}
.links{list-style:none;padding:0}.links a,.link a{color:#1d4ed8;text-decoration:none}.link{font-size:13px}.photo{border-radius:50%;object-fit:cover;flex-shrink:0}
.course-list{margin:4px 0;padding-inline-start:22px}.course-list li{padding:3px 0}.course-list li p{margin:2px 0}
@media(max-width:640px){main{margin:0;border-radius:0}}
@media print{@page{size:A4;margin:12mm}body{background:#fff;font-size:10.5pt}main{margin:0;box-shadow:none;max-width:none;border-radius:0}h2{break-after:avoid}.skills li{border-color:#cbd5e1}}
"""

    if layout == "sidebar":
        panel = (f'<aside style="background:{esc(sidebar_bg)};color:#fff">'
                 + photo_html(120)
                 + ('<div class="panel-block"><h3>راه‌های ارتباطی</h3>'
                    + "".join(f"<p dir='auto'>{esc(v)}</p>" for v in contact_items) + "</div>" if contact_items else "")
                 + "".join(panel_section(k) for k in ordered if k in panel_kinds)
                 + '</aside>')
        header = f'<div class="intro"><h1 dir="auto">{esc(person["full_name"])}</h1>{para(person["headline"], "headline")}</div>'
        body_html = (f'<main class="sidebar-layout">{panel}<div class="content">{header}' + sections + '</div></main>')
        layout_css = f"""
.sidebar-layout{{display:flex;flex-direction:row}}.sidebar-layout aside{{flex:0 0 250px;padding:28px 20px;display:flex;flex-direction:column;gap:16px}}
.sidebar-layout .content{{flex:1;padding:30px 34px}}.sidebar-layout h2{{color:var(--accent)}}.headline{{font-size:16px;color:#334155;margin:4px 0 0}}
aside h3{{font-size:14px;color:#e0e7ff;border-bottom:1px solid #ffffff44;padding-bottom:6px;margin:0 0 8px}}aside p{{margin:6px 0;font-size:13px;overflow-wrap:anywhere}}
aside a{{color:#fff;text-decoration:none}}.panel-muted{{color:#c7d2fe;font-size:12px}}aside .photo{{align-self:center;border:3px solid #ffffff55}}
@media(max-width:640px){{.sidebar-layout{{flex-direction:column}}.sidebar-layout aside{{flex:none;width:100%}}}}
@media print{{.sidebar-layout{{display:flex}}.sidebar-layout aside{{print-color-adjust:exact;-webkit-print-color-adjust:exact}}}}
"""
    elif layout == "executive":
        body_html = (f'<main><header class="dark" style="background:{esc(header_bg)};border-bottom:5px solid {esc(accent)};text-align:center">'
                     + (photo_html(110) if show_photo else "")
                     + f'<h1 dir="auto">{esc(person["full_name"])}</h1>{para(person["headline"])}'
                     + f'<div class="contact center">{contact}</div></header><div class="content">'
                     + sections + '</div></main>')
        layout_css = "header.dark{color:#fff;padding:34px 44px}header.dark p{color:#f1f5f9}header.dark .contact{justify-content:center}.contact{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13px}.content{padding:8px 44px 36px}"
    elif layout == "minimal":
        body_html = (f'<main><header class="plain">' + photo_html(96)
                     + f'<div><h1 dir="auto">{esc(person["full_name"])}</h1>{para(person["headline"], "headline")}</div>'
                     + f'</header><div class="rule"></div><div class="contact">{contact}</div><div class="content">'
                     + sections + '</div></main>')
        layout_css = f"header.plain{{display:flex;align-items:center;gap:26px;padding:36px 44px 10px}}.headline{{color:#374151;font-size:16px}}.rule{{height:2.5px;background:{esc(accent)};margin:14px 44px 0}}.contact{{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13px;color:#475569;padding:10px 44px 0}}.content{{padding:6px 44px 36px}}"
    elif compact:
        body_html = (f'<main class="compact"><header><h1 dir="auto">{esc(person["full_name"])}</h1>{para(person["headline"], "headline")}'
                     + f'<div class="contact">{contact}</div></header><div class="content">' + sections + '</div></main>')
        layout_css = ".compact{max-width:830px}.compact h1{font-size:26px}.compact header{border-bottom:2.5px solid #111;padding:20px 34px 10px}.compact h2{color:#111;border-bottom:1.5px solid #111;font-size:15px;margin:16px 0 8px}.compact h3{font-size:13px}.compact .content{padding:6px 34px 26px}.compact .skills li{background:transparent;border:1px solid #111;border-radius:4px}.compact a{color:#111}"
    else:  # banner
        body_html = (f'<main><header style="background:{esc(header_bg)}">' + photo_html(104)
                     + f'<div><h1 dir="auto">{esc(person["full_name"])}</h1>{para(person["headline"])}'
                     + f'<div class="contact">{contact}</div></div></header><div class="content">'
                     + sections + '</div></main>')
        layout_css = f"""header{{background:var(--header);color:#fff;padding:34px 44px;display:flex;align-items:center;gap:28px}}header p{{color:#f8fafc;margin:6px 0}}.contact{{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13px;color:#f1f5f9}}.content{{padding:8px 44px 36px}}@media(max-width:640px){{header{{flex-direction:column;text-align:center}}.contact{{justify-content:center}}}}"""

    css = common_css + layout_css
    output = (f'<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
              f'<meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; font-src data:; img-src data:; base-uri \'none\'; form-action \'none\'">'
              f'<title>{esc(doc["title"])}</title><style>:root{{--accent:{esc(accent)};--header:{esc(header_bg)}}}'
              + "".join(fonts) + css + '</style></head><body>'
              + body_html + '</body></html>')
    return output.encode("utf-8")
