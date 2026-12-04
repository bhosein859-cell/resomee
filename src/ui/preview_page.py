import flet as ft
from logic.resume_engine import templates
from ui.theme import action, card, title, MUTED


def build_preview(app, doc):
    person = doc["personal"]
    theme = templates()[doc["template"]]
    body = [ft.Container(bgcolor=theme["accent"], border_radius=14, padding=26,
                         content=ft.Column([
                             ft.Text(person["full_name"], size=28, font_family="VazirmatnBold", color="#FFFFFF"),
                             ft.Text(person["headline"], color="#FFFFFF"),
                             ft.Row([ft.Text(person[k], color="#FFFFFF", size=12, rtl=False if k != "city" else True)
                                     for k in ("email", "phone", "city") if person[k]], wrap=True),
                         ], spacing=10))]
    names = {"summary": "دربارهٔ من", "education": "تحصیلات", "experience": "تجربه و پروژه‌ها", "skills": "مهارت‌ها"}
    for kind in theme["section_order"]:
        data = person["summary"] if kind == "summary" else doc[kind]
        if not data:
            continue
        body.append(ft.Text(names[kind], size=19, font_family="VazirmatnBold", color=theme["accent"]))
        if kind == "summary":
            body.append(ft.Text(data, size=14))
        elif kind == "skills":
            body.append(ft.Row([ft.Container(ft.Text(s, size=12), bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                             padding=10, border_radius=8) for s in data], wrap=True))
        else:
            for item in data:
                body.extend([ft.Text(item["degree"] if kind == "education" else item["role"], size=16, font_family="VazirmatnBold"),
                             ft.Text(" | ".join(filter(None, [item["institution"] if kind == "education" else item["organization"], item["period"]])), color=MUTED, size=12),
                             ft.Text(item["description"], size=14)])
    async def pdf(e):
        await app.export("pdf", doc)
    async def html(e):
        await app.export("html", doc)
    async def json(e):
        await app.export("json", doc)
    return ft.ListView(expand=True, padding=ft.Padding(24, 12, 24, 30), spacing=20, controls=[
        ft.Row([title("پیش‌نمایش رزومه"), action("بازگشت به ویرایش", lambda e: app.return_to_editor(), ft.Icons.EDIT_OUTLINED)], wrap=True),
        ft.Text("این نمای محتوایی است؛ صفحه‌بندی نهایی PDF ممکن است متفاوت باشد. خروجی HTML فونت را درون خود دارد.", size=12, color=MUTED),
        ft.Row([action("دریافت PDF", pdf, ft.Icons.PICTURE_AS_PDF_OUTLINED, True),
                action("HTML مستقل", html, ft.Icons.CODE), action("پشتیبان JSON", json, ft.Icons.DATA_OBJECT)], wrap=True),
        card(ft.Column(body, spacing=18), padding=24),
    ])
