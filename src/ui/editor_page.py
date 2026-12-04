from copy import deepcopy
import re
import flet as ft
from logic.resume_engine import EMAIL, validate_resume, templates
from logic.offline_ai import OfflineAssistant
from ui.theme import action, card, title, MUTED


class EditorPage:
    def __init__(self, app, document):
        self.app = app
        self.document = deepcopy(document)
        self.personal = {}
        self.education = []
        self.experience = []
        self.assistant = OfflineAssistant()
        self.title_field = self.field("عنوان داخلی رزومه", document["title"], limit=150)
        self.template = ft.Dropdown(label="قالب خروجی", value=document["template"],
                                   options=[ft.DropdownOption(key=k, text=v["name"]) for k, v in templates().items()],
                                   on_select=app.mark_dirty, col={"xs": 12, "md": 6})
        labels = {"full_name": "نام و نام خانوادگی *", "headline": "عنوان حرفه‌ای / هدف شغلی",
                  "email": "ایمیل", "phone": "تلفن", "city": "شهر", "summary": "دربارهٔ من"}
        for key, label in labels.items():
            self.personal[key] = self.field(label, document["personal"][key], multi=key == "summary", limit=8000 if key == "summary" else 250)
            if key in ("email", "phone"):
                self.personal[key].rtl = False
        self.skills_field = self.field("مهارت‌ها؛ هر مهارت در یک خط یا جداشده با ویرگول", "\n".join(document["skills"]), multi=True, limit=10000)
        self.edu_list = ft.Column(spacing=16)
        self.exp_list = ft.Column(spacing=16)
        for item in document["education"]:
            self.add_record("education", item, dirty=False)
        for item in document["experience"]:
            self.add_record("experience", item, dirty=False)
        self.status = ft.Text("تغییرات با دکمهٔ ذخیره ثبت می‌شوند.", size=11, color=MUTED)
        self.control = self.build()

    def field(self, label, value="", multi=False, limit=250):
        return ft.TextField(label=label, value=value, multiline=multi,
                            min_lines=4 if multi else 1, max_lines=7 if multi else 1,
                            max_length=limit, border_radius=12, text_size=14,
                            border_color="#64748B", focused_border_color="#3B82F6",
                            on_change=self.app.mark_dirty, col={"xs": 12, "md": 12 if multi else 6})

    def add_record(self, kind, item=None, dirty=True):
        item = item or {}
        collection = self.education if kind == "education" else self.experience
        host = self.edu_list if kind == "education" else self.exp_list
        fields = (("degree", "مقطع و رشته *"), ("institution", "دانشگاه")) if kind == "education" else (("role", "سمت / عنوان پروژه *"), ("organization", "سازمان / محل پروژه"))
        record = {key: self.field(label, item.get(key, "")) for key, label in fields}
        record["period"] = self.field("بازهٔ زمانی (مثلاً ۱۴۰۲ — اکنون)", item.get("period", ""))
        record["description"] = self.field("شرح فعالیت‌ها و دستاوردهای واقعی", item.get("description", ""), multi=True, limit=8000)
        def remove(e):
            collection.remove(record)
            host.controls.remove(container)
            self.app.mark_dirty()
            self.app.page.update()
        buttons = [action("حذف این مورد", remove, ft.Icons.REMOVE_CIRCLE_OUTLINE)]
        if kind == "experience":
            buttons.insert(0, action("پیشنهاد آفلاین", lambda e: self.suggest_experience(record["description"]), ft.Icons.AUTO_FIX_HIGH))
        container = card(ft.Column([
            ft.ResponsiveRow(list(record.values()), run_spacing=14),
            ft.Row(buttons, wrap=True),
        ], spacing=12), padding=18)
        collection.append(record)
        host.controls.append(container)
        if dirty:
            self.app.mark_dirty()
            self.app.page.update()

    def suggest_experience(self, field):
        choices = self.assistant.suggest_improvement(field.value or "", "experience")
        if not choices:
            self.app.notify("ابتدا شرح فعالیت را بنویسید.")
            return
        def apply(text):
            field.value = text
            self.app.page.pop_dialog()
            self.app.mark_dirty()
            self.app.page.update()
        self.app.page.show_dialog(ft.AlertDialog(
            title=title("پیشنهادها، نه ادعای تأییدشده", 18),
            content=ft.Container(width=550, content=ft.Column([
                ft.Text("فقط اگر مطابق تجربهٔ واقعی شماست، جایگزین کنید. این ابزار مدل زبانی نیست.", size=12, color=MUTED),
                *[card(ft.Column([ft.Text(s), action("جایگزینی شرح با این متن", lambda e, text=s: apply(text))]), padding=12) for s in choices],
            ], tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton("بستن", on_click=lambda e: self.app.page.pop_dialog())]))

    def suggest_skills(self, e):
        choices = self.assistant.suggest_improvement(self.skills_field.value or "", "skills")
        def add(skill):
            current = self.skills_field.value.strip()
            self.skills_field.value = current + ("\n" if current else "") + skill
            self.app.page.pop_dialog()
            self.app.mark_dirty()
            self.app.page.update()
        self.app.page.show_dialog(ft.AlertDialog(
            title=title("فقط مهارتی را اضافه کنید که دارید", 17),
            content=ft.Container(width=480, content=ft.Column([
                ft.Text("افزودن کلیدواژه به معنی داشتن تخصص نیست. پیشنهادها از فهرست داخلی می‌آیند.", color=MUTED, size=12),
                ft.Row([action(s, lambda e, s=s: add(s)) for s in choices], wrap=True),
            ], tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton("بستن", on_click=lambda e: self.app.page.pop_dialog())]))

    def collect(self):
        email = (self.personal["email"].value or "").strip()
        self.personal["email"].error = "فرمت ایمیل معتبر نیست." if email and not EMAIL.fullmatch(email) else None
        self.personal["full_name"].error = None if (self.personal["full_name"].value or "").strip() else "نام الزامی است."
        doc = deepcopy(self.document)
        doc.update(title=self.title_field.value or "", template=self.template.value,
                   personal={k: f.value or "" for k, f in self.personal.items()},
                   education=[{k: f.value or "" for k, f in r.items()} for r in self.education],
                   experience=[{k: f.value or "" for k, f in r.items()} for r in self.experience],
                   skills=[s.strip() for s in re.split(r"[,،;؛\n]+", self.skills_field.value or "") if s.strip()])
        return validate_resume(doc)

    def build(self):
        def pane(controls):
            return ft.ListView(controls=controls, spacing=18, padding=ft.Padding(4, 20, 4, 90), expand=True)
        panes = [
            pane([ft.Text("اطلاعات اصلی رزومه؛ نام و عنوان داخلی الزامی‌اند.", color=MUTED),
                  ft.ResponsiveRow([self.title_field, self.template], run_spacing=14),
                  ft.ResponsiveRow(list(self.personal.values()), run_spacing=14)]),
            pane([ft.Text("تحصیلات مرتبط، دروس تخصصی و پروژه‌های دانشگاهی را ثبت کنید.", color=MUTED),
                  self.edu_list, action("افزودن تحصیلات", lambda e: self.add_record("education"), ft.Icons.ADD)]),
            pane([ft.Text("تجربهٔ کارآموزی، فعالیت انجمن و پروژهٔ درسی هم ارزشمند هستند.", color=MUTED),
                  self.exp_list, action("افزودن تجربه یا پروژه", lambda e: self.add_record("experience"), ft.Icons.ADD)]),
            pane([self.skills_field, action("پیشنهاد مهارت‌های مرتبط", self.suggest_skills, ft.Icons.AUTO_FIX_HIGH),
                  card(ft.Text("برای مدیریت صنعتی: تحلیل عملیات، برنامه‌ریزی تولید، کنترل کیفیت و زنجیرهٔ تأمین. مهارت‌ها را دقیق و صادقانه بنویسید.", color=MUTED))]),
        ]
        tabs = ft.Tabs(length=4, expand=True, content=ft.Column([
            ft.TabBar(tabs=[ft.Tab(label=s) for s in ("شخصی", "تحصیلی", "شغلی و پروژه", "مهارت‌ها")], scrollable=True),
            ft.TabBarView(controls=panes, expand=True),
        ], expand=True))
        return ft.Container(padding=ft.Padding(24, 8, 24, 8), expand=True, content=ft.Column([
            ft.Row([title("ویرایش رزومه"), action("پیش‌نمایش و خروجی", lambda e: self.app.show_preview(), ft.Icons.VISIBILITY_OUTLINED)], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.status, tabs,
        ], expand=True, spacing=12))
