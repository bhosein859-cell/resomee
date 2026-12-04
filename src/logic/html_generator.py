"""One portable HTML file: embedded fonts, no JS, no remote resources."""
import base64
from html import escape
from config import ASSETS_DIR
from logic.resume_engine import templates, validate_resume


def html_bytes(document):
    doc = validate_resume(document)
    theme = templates()[doc["template"]]
    def esc(value):
        return escape(str(value), quote=True)
    def para(value, cls=""):
        return f'<p class="{cls}" dir="auto">{esc(value)}</p>' if value else ""
    fonts = []
    for weight, name in ((400, "Regular"), (700, "Bold")):
        data = base64.b64encode((ASSETS_DIR / "fonts" / f"Vazirmatn-{name}.ttf").read_bytes()).decode("ascii")
        fonts.append(f"@font-face{{font-family:Vazirmatn;src:url(data:font/ttf;base64,{data}) format('truetype');font-weight:{weight};font-display:swap}}")
    person = doc["personal"]
    labels = {"summary": "دربارهٔ من", "education": "تحصیلات", "experience": "تجربه و پروژه‌ها", "skills": "مهارت‌ها"}
    sections = []
    for kind in theme["section_order"]:
        data = person["summary"] if kind == "summary" else doc[kind]
        if not data:
            continue
        body = ""
        if kind == "summary":
            body = para(data)
        elif kind == "skills":
            body = '<ul class="skills">' + "".join(f'<li dir="auto">{esc(s)}</li>' for s in data) + "</ul>"
        else:
            for item in data:
                title = item["degree"] if kind == "education" else item["role"]
                org = item["institution"] if kind == "education" else item["organization"]
                body += (f'<article><h3 dir="auto">{esc(title)}</h3>' + para(" • ".join(filter(None, [org, item["period"]])), "muted") + para(item["description"]) + "</article>")
        sections.append(f'<section><h2>{labels[kind]}</h2>{body}</section>')
    css = """
*{box-sizing:border-box}body{margin:0;background:#edf2f7;color:#172033;font:15px/1.95 Vazirmatn,sans-serif}
main{max-width:900px;margin:44px auto;background:white;border-radius:20px;overflow:hidden;box-shadow:0 12px 60px #10254412}
header{padding:38px 44px;background:var(--accent);color:#fff}h1{margin:0;font-size:34px;line-height:1.6}header p{margin:8px 0}
.contact{display:flex;flex-wrap:wrap;gap:10px 24px;font-size:13px}.contact span{unicode-bidi:plaintext}
.content{padding:18px 44px 40px}h2{font-size:19px;color:var(--accent);border-bottom:1px solid #dbe4ed;padding-bottom:8px;margin:26px 0 14px}
h3{font-size:16px;margin:16px 0 2px}p{white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0}.muted{color:#64748b;font-size:13px}
article{break-inside:avoid}.skills{display:flex;flex-wrap:wrap;gap:8px;list-style:none;padding:0}.skills li{background:#f1f5f9;border:1px solid #e2e8f0;border-radius:8px;padding:5px 12px}
@media(max-width:600px){main{margin:0;border-radius:0}header,.content{padding:24px}h1{font-size:28px}}
@media print{@page{size:A4;margin:14mm}body{background:#fff;font-size:11pt}main{margin:0;box-shadow:none;max-width:none}header{print-color-adjust:exact;-webkit-print-color-adjust:exact}h2{break-after:avoid}}
"""
    contact = "".join(f'<span dir="auto">{esc(person[k])}</span>' for k in ("email", "phone", "city") if person[k])
    output = (f'<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
              f'<meta name="viewport" content="width=device-width,initial-scale=1">'
              f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; font-src data:; img-src data:; base-uri \'none\'; form-action \'none\'">'
              f'<title>{esc(doc["title"])}</title><style>:root{{--accent:{theme["accent"]}}}'
              + "".join(fonts) + css + '</style></head><body><main><header>'
              + f'<h1 dir="auto">{esc(person["full_name"])}</h1>' + para(person["headline"])
              + f'<div class="contact">{contact}</div></header><div class="content">'
              + "".join(sections) + '</div></main></body></html>')
    return output.encode("utf-8")
