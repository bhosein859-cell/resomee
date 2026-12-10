import flet as ft
from logic.resume_engine import templates
from logic.ats import ats_report
from logic.sections import LABELS, effective_theme, section_label, visible_sections
from ui.theme import action, card, title, MUTED


def build_preview(app, doc):
    person = doc["personal"]
    theme = effective_theme(doc, templates()[doc["template"]])
    accent = theme.get("accent", "#3B82F6")
    header_children = []
    if doc.get("photo") and theme.get("show_photo", True):
        header_children.append(ft.Image(src=doc["photo"], width=88, height=88, fit=ft.BoxFit.COVER, border_radius=44))
    header_children.append(ft.Column([
        ft.Text(person["full_name"], size=26, font_family="VazirmatnBold", color="#FFFFFF"),
        ft.Text(person["headline"], color="#F8FAFC"),
        ft.Row([ft.Text(person[k], color="#E2E8F0", size=12, rtl=False if k != "city" else True)
                for k in ("email", "phone", "city") if person[k]], wrap=True),
    ], spacing=8, expand=True))
    body = [ft.Container(bgcolor=theme.get("header", accent), border_radius=14, padding=22,
                         content=ft.Row(header_children, spacing=18, vertical_alignment=ft.CrossAxisAlignment.CENTER))]

    record_renderers = {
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

    def record_card(title_text, sub_text, desc_text, extra=None):
        children = [ft.Text(title_text, size=16, font_family="VazirmatnBold")]
        if sub_text:
            children.append(ft.Text(sub_text, color=MUTED, size=12))
        if desc_text:
            children.append(ft.Text(desc_text, size=14))
        if extra:
            children.append(ft.Text(extra, size=11, color="#60A5FA", rtl=False))
        return ft.Container(bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH, border_radius=12, padding=14,
                            content=ft.Column(children, spacing=4))

    for kind in visible_sections(doc, theme):
        data = person["summary"] if kind == "summary" else doc[kind]
        if not data:
            continue
        body.append(ft.Text(section_label(doc, kind), size=19, font_family="VazirmatnBold", color=accent))
        if kind == "summary":
            body.append(ft.Text(data, size=14))
        elif kind in ("skills", "interests"):
            body.append(ft.Row([ft.Container(ft.Text(s, size=12), bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                             padding=10, border_radius=8) for s in data], wrap=True))
        elif kind == "languages":
            body.append(ft.Text("   |   ".join(f"{i['name']} — {i['level']}" if i["level"] else i["name"] for i in data), size=14))
        elif kind == "links":
            body.append(ft.Column([ft.Row([ft.Icon(ft.Icons.LINK, size=15, color="#60A5FA"),
                                           ft.Text((i["label"] + ": " if i["label"] else "") + i["url"], size=13,
                                                   color="#60A5FA", rtl=False, selectable=True)], spacing=6) for i in data], spacing=6))
        elif kind == "education":
            for item in data:
                title_text, sub_text, desc_text = record_renderers[kind](item)
                body.append(record_card(title_text, sub_text, desc_text))
                if item.get("show_courses") and item.get("gpa"):
                    body.append(ft.Text(f"معدل: {item['gpa']}", size=12, color=MUTED))
                if item.get("thesis"):
                    body.append(record_card("پایان‌نامه / پروژهٔ پایانی", "", item["thesis"]))
                if item.get("show_courses") and item.get("featured_courses"):
                    body.append(ft.Text("دروس شاخص", size=14, font_family="VazirmatnBold", color=accent))
                    for course in item["featured_courses"]:
                        course_title = course["name"] + (f" — نمره: {course['grade']}" if course["grade"] else "")
                        body.append(record_card(course_title, "", course["note"]))
        else:
            for item in data:
                title_text, sub_text, desc_text = record_renderers[kind](item)
                extra = item.get("link") if kind in ("projects", "publications") else None
                body.append(record_card(title_text, sub_text, desc_text, extra))

    async def pdf(e):
        await app.export("pdf", doc)
    async def html(e):
        await app.export("html", doc)
    async def json(e):
        await app.export("json", doc)
    async def docx(e):
        await app.export("docx", doc)

    def show_ats(e):
        report = ats_report(doc)
        rows = [ft.Row([
            ft.Icon(ft.Icons.CHECK_CIRCLE if c["ok"] else ft.Icons.CANCEL,
                    color="#22C55E" if c["ok"] else "#F97316", size=20),
            ft.Text(c["label"], size=13, expand=True),
        ], spacing=8) for c in report["checks"]]
        advice = report["advice"]
        advice_block = [ft.Text("چگونه کامل‌تر شود:", size=13, font_family="VazirmatnBold", color="#FBBF24"),
                        *[ft.Text(f"• {a['detail']}", size=12, color=MUTED) for a in advice]] if advice else [
                            ft.Text("رزومهٔ شما از نظر کامل‌بودن در وضعیت عالی است.", size=12, color="#22C55E")]
        app.page.show_dialog(ft.AlertDialog(
            title=title(f"بررسی ATS و کامل‌بودن — امتیاز {report['score']} از ۱۰۰ ({report['grade']})", 17),
            content=ft.Container(width=560, content=ft.Column([
                ft.ProgressBar(value=report["score"] / 100, color="#3B82F6", bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH),
                ft.Column(rows, spacing=6, tight=True),
                ft.Divider(),
                ft.Column(advice_block, spacing=4, tight=True),
            ], tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton("بستن", on_click=lambda e: app.page.pop_dialog())]))

    quick = ats_report(doc)
    return ft.ListView(expand=True, padding=ft.Padding(24, 12, 24, 30), spacing=20, controls=[
        ft.Row([title("پیش‌نمایش رزومه"), action("بازگشت به ویرایش", lambda e: app.return_to_editor(), ft.Icons.EDIT_OUTLINED)], wrap=True),
        ft.Text("این نمای محتوایی است؛ صفحه‌بندی نهایی PDF ممکن است متفاوت باشد. خروجی HTML فونت و عکس را درون خود دارد.", size=12, color=MUTED),
        ft.Row([action("دریافت PDF", pdf, ft.Icons.PICTURE_AS_PDF_OUTLINED, True),
                action("خروجی Word (DOCX)", docx, ft.Icons.DESCRIPTION_OUTLINED),
                action("HTML مستقل", html, ft.Icons.CODE),
                action("پشتیبان JSON", json, ft.Icons.DATA_OBJECT),
                action(f"امتیاز ATS: {quick['score']}", show_ats, ft.Icons.FACT_CHECK_OUTLINED)], wrap=True),
        card(ft.Column(body, spacing=16), padding=24),
    ])
