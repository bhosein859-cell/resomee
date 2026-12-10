"""Editor with tabs for every resume section, normalized photo picker, offline suggestions."""
from copy import deepcopy
import base64
import re
from io import BytesIO

import flet as ft
from PIL import Image, ImageOps

from logic.resume_engine import EMAIL, templates, validate_resume
from logic.offline_ai import OfflineAssistant
from ui.theme import action, card, title, MUTED

RECORD_SCHEMAS = {
    "education": [("degree", "مقطع و رشتهٔ تحصیلی *"), ("institution", "دانشگاه / مؤسسه"),
                  ("period", "بازهٔ زمانی (مثلاً ۱۴۰۲ — اکنون)"),
                  ("description", "شرح دروس تخصصی و فعالیت‌های مرتبط", True)],
    "experience": [("role", "سمت / عنوان *"), ("organization", "سازمان / محل"),
                   ("period", "بازهٔ زمانی"),
                   ("description", "شرح وظایف و دستاوردهای واقعی", True)],
    "projects": [("name", "نام پروژه *"), ("period", "سال / بازهٔ زمانی"),
                 ("link", "لینک پروژه (اختیاری)"),
                 ("description", "شرح پروژه، ابزارها و نتیجهٔ قابل سنجش", True)],
    "certifications": [("title", "نام گواهی / دوره *"), ("issuer", "برگزارکننده / صادرکننده"), ("period", "سال / تاریخ")],
    "languages": [("name", "زبان *"), ("level", "سطح تسلط (مادری / A1–C2 / پیشرفته)")],
    "links": [("label", "عنوان (مثلاً لینکدین)"), ("url", "نشانی کامل (https://...)")],
    "awards": [("title", "عنوان جایزه / افتخار *"), ("period", "سال / تاریخ")],
}
RECORD_NEW_BUTTON = {
    "education": "افزودن تحصیلات", "experience": "افزودن تجربه یا پروژهٔ شغلی", "projects": "افزودن پروژه",
    "certifications": "افزودن گواهی / دوره", "languages": "افزودن زبان", "links": "افزودن لینک", "awards": "افزودن جایزه",
}


def normalize_photo_bytes(payload):
    """JPEG/PNG/WebP/… -> normalized circular-ready JPEG data URL (max 640px)."""
    image = Image.open(BytesIO(payload))
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((640, 640), Image.LANCZOS)
    out = BytesIO()
    image.save(out, "JPEG", quality=85, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")


class EditorPage:
    def __init__(self, app, document):
        self.app = app
        self.document = deepcopy(document)
        self.photo_data = document.get("photo")
        self.personal = {}
        self.records = {kind: [] for kind in RECORD_SCHEMAS}
        self.hosts = {kind: ft.Column(spacing=16) for kind in RECORD_SCHEMAS}
        self.assistant = OfflineAssistant()
        self.title_field = self.field("عنوان داخلی رزومه", document["title"], limit=150)
        self.template = ft.Dropdown(label="قالب خروجی", value=document["template"],
                                   options=[ft.DropdownOption(key=k, text=v["name"]) for k, v in templates().items()],
                                   on_select=app.mark_dirty, col={"xs": 12, "md": 6})
        labels = {"full_name": "نام و نام خانوادگی *", "headline": "عنوان حرفه‌ای / هدف شغلی",
                  "email": "ایمیل", "phone": "تلفن", "city": "شهر", "summary": "دربارهٔ من"}
        for key, label in labels.items():
            self.personal[key] = self.field(label, document["personal"][key], multi=key == "summary",
                                            limit=8000 if key == "summary" else 250)
            if key in ("email", "phone"):
                self.personal[key].rtl = False
        self.skills_field = self.field("مهارت‌ها؛ هر مهارت در یک خط یا جداشده با ویرگول",
                                       "\n".join(document["skills"]), multi=True, limit=10000)
        self.interests_field = self.field("علایق؛ هر علاقه در یک خط یا جداشده با ویرگول",
                                          "\n".join(document.get("interests", [])), multi=True, limit=2000)
        for kind in RECORD_SCHEMAS:
            for item in document.get(kind, []):
                self.add_record(kind, item, dirty=False)
        self.status = ft.Text("تغییرات با دکمهٔ ذخیره ثبت می‌شوند.", size=11, color=MUTED)
        self.control = self.build()

    def field(self, label, value="", multi=False, limit=250, col=None):
        return ft.TextField(label=label, value=value, multiline=multi,
                            min_lines=3 if multi else 1, max_lines=6 if multi else 1,
                            max_length=limit, border_radius=12, text_size=14,
                            border_color="#64748B", focused_border_color="#3B82F6",
                            on_change=self.app.mark_dirty,
                            col=col or {"xs": 12, "md": 12 if multi else 6})

    # -- photo -------------------------------------------------------------
    def _photo_visual(self):
        if self.photo_data:
            return ft.Image(src=self.photo_data, width=96, height=96, fit=ft.BoxFit.COVER, border_radius=48)
        return ft.Icon(ft.Icons.PERSON_ROUNDED, size=52, color="#94A3B8")

    def _photo_section(self):
        self.photo_preview = ft.Container(width=104, height=104, border_radius=52,
                                          bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                                          border=ft.Border.all(1.5, "#3B82F6"),
                                          alignment=ft.Alignment.CENTER,
                                          content=self._photo_visual())
        hint = ft.Text("عکس پروفایل (اختیاری اما توصیه‌شده)؛ جای مناسب عکس را می‌توانید در هر قالب ببینید. در قالب ATS عکس درج نمی‌شود.",
                       size=11, color=MUTED)
        return card(ft.Row([self.photo_preview,
                            ft.Column([hint,
                                       ft.Row([action("انتخاب عکس", self.pick_photo, ft.Icons.ADD_A_PHOTO_OUTLINED),
                                               action("حذف عکس", self.remove_photo, ft.Icons.DELETE_OUTLINE)], wrap=True)],
                                      spacing=10, expand=True)], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    padding=16)

    async def pick_photo(self, e):
        try:
            files = await ft.FilePicker().pick_files(allow_multiple=False, with_data=True,
                                                     file_type=ft.FilePickerFileType.IMAGE)
            if not files:
                return
            chosen = files[0]
            payload = chosen.bytes
            if payload is None and chosen.path and not self.app.page.web:
                with open(chosen.path, "rb") as f:
                    payload = f.read(12 * 1024 * 1024 + 1)
            if not payload or len(payload) > 12 * 1024 * 1024:
                raise ValueError("حجم عکس بیش از ۱۲ مگابایت است.")
            self.photo_data = normalize_photo_bytes(payload)
            self.photo_preview.content = self._photo_visual()
            self.app.mark_dirty()
            self.app.page.update()
            self.app.notify("عکس ثبت شد.")
        except Exception:
            self.app.notify("عکس خوانده نشد؛ یک تصویر JPEG یا PNG انتخاب کنید.", True)

    def remove_photo(self, e):
        self.photo_data = None
        self.photo_preview.content = self._photo_visual()
        self.app.mark_dirty()
        self.app.page.update()

    # -- records ------------------------------------------------------------
    def add_record(self, kind, item=None, dirty=True):
        item = item or {}
        record = {}
        for spec in RECORD_SCHEMAS[kind]:
            key, label = spec[0], spec[1]
            multi = len(spec) > 2 and spec[2]
            full = multi or key in ("url", "link")
            record[key] = self.field(label, item.get(key, ""), multi=multi,
                                     limit=8000 if multi else 250,
                                     col={"xs": 12, "md": 12} if full else {"xs": 12, "md": 6})
            if key in ("url", "link"):
                record[key].rtl = False

        def remove(e, record=record, kind=kind):
            self.records[kind].remove(record)
            self.hosts[kind].controls.remove(container)
            self.app.mark_dirty()
            self.app.page.update()

        buttons = [action("حذف این مورد", remove, ft.Icons.REMOVE_CIRCLE_OUTLINE)]
        if kind == "experience":
            buttons.insert(0, action("پیشنهاد آفلاین", lambda e: self.suggest_experience(record["description"]), ft.Icons.AUTO_FIX_HIGH))
        container = card(ft.Column([
            ft.ResponsiveRow(list(record.values()), run_spacing=14),
            ft.Row(buttons, wrap=True),
        ], spacing=12), padding=18)
        self.records[kind].append(record)
        self.hosts[kind].controls.append(container)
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

    def _record_pane(self, intro, kinds_with_buttons):
        body = [ft.Text(intro, color=MUTED)]
        for kind in kinds_with_buttons:
            body.extend([self.hosts[kind], action(RECORD_NEW_BUTTON[kind], lambda e, k=kind: self.add_record(k), ft.Icons.ADD)])
        return pane(body)

    def collect(self):
        email = (self.personal["email"].value or "").strip()
        self.personal["email"].error = "فرمت ایمیل معتبر نیست." if email and not EMAIL.fullmatch(email) else None
        self.personal["full_name"].error = None if (self.personal["full_name"].value or "").strip() else "نام الزامی است."
        doc = deepcopy(self.document)
        update = {"title": self.title_field.value or "", "template": self.template.value, "photo": self.photo_data,
                  "personal": {k: f.value or "" for k, f in self.personal.items()},
                  "skills": _split_list(self.skills_field.value), "interests": _split_list(self.interests_field.value)}
        for kind, records in self.records.items():
            update[kind] = [{k: f.value or "" for k, f in r.items()} for r in records]
        doc.update(update)
        return validate_resume(doc)

    def build(self):
        panes = [
            pane([ft.Text("اطلاعات اصلی رزومه؛ نام و عنوان داخلی الزامی‌اند.", color=MUTED),
                  ft.ResponsiveRow([self.title_field, self.template], run_spacing=14),
                  self._photo_section(),
                  ft.ResponsiveRow(list(self.personal.values()), run_spacing=14)]),
            self._record_pane("تحصیلات مرتبط، دروس تخصصی و پروژه‌های دانشگاهی را ثبت کنید.", ["education"]),
            self._record_pane("تجربهٔ کارآموزی، فعالیت انجمن و پروژهٔ درسی هم ارزشمند هستند؛ پروژه‌ها را جدا ثبت کنید.", ["experience", "projects"]),
            pane([self.skills_field,
                  action("پیشنهاد مهارت‌های مرتبط", self.suggest_skills, ft.Icons.AUTO_FIX_HIGH),
                  card(ft.Text("برای مدیریت صنعتی: تحلیل عملیات، برنامه‌ریزی تولید، کنترل کیفیت و زنجیرهٔ تأمین. مهارت‌ها را دقیق و صادقانه بنویسید.", color=MUTED)),
                  self.interests_field]),
            self._record_pane("گواهی‌ها، دوره‌ها و زبان‌ها را ثبت کنید.", ["certifications", "languages"]),
            self._record_pane("لینک پروفایل حرفه‌ای (لینکدین، گیت‌هاب) و جوایز و افتخارات خود را ثبت کنید.", ["links", "awards"]),
        ]
        tabs = ft.Tabs(length=6, expand=True, content=ft.Column([
            ft.TabBar(tabs=[ft.Tab(label=s) for s in ("شخصی", "تحصیلی", "شغلی و پروژه", "مهارت‌ها و علایق", "گواهی و زبان", "لینک‌ها و افتخارات")], scrollable=True),
            ft.TabBarView(controls=panes, expand=True),
        ], expand=True))
        return ft.Container(padding=ft.Padding(24, 8, 24, 8), expand=True, content=ft.Column([
            ft.Row([title("ویرایش رزومه"), action("پیش‌نمایش و خروجی", lambda e: self.app.show_preview(), ft.Icons.VISIBILITY_OUTLINED)], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.status, tabs,
        ], expand=True, spacing=12))


def _split_list(value):
    return list(dict.fromkeys(s.strip() for s in re.split(r"[,،;؛\n]+", value or "") if s.strip()))


def pane(controls):
    return ft.ListView(controls=controls, spacing=18, padding=ft.Padding(4, 20, 4, 90), expand=True)
