"""Editor with tabs for every resume section, normalized photo picker, offline suggestions."""
from copy import deepcopy
import base64
import re
from io import BytesIO

import flet as ft
from PIL import Image, ImageOps

from logic.resume_engine import EMAIL, templates, validate_resume
from logic.offline_ai import OfflineAssistant
from logic.sections import LABELS
from ui.theme import action, card, title, MUTED

RECORD_SCHEMAS = {
    "education": [("degree", "مقطع تحصیلی (متن آزاد)"), ("institution", "نام دانشگاه / مؤسسه"),
                  ("field_of_study", "رشته / گرایش"), ("period", "سال‌ها / بازهٔ تحصیل"),
                  ("gpa", "معدل (اختیاری؛ آزاد)"), ("thesis", "عنوان پایان‌نامه یا پروژهٔ پایانی (اختیاری)", True),
                  ("description", "توضیح کوتاه دربارهٔ دورهٔ دانشگاهی (اختیاری)", True)],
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
    "volunteering": [("role", "نقش داوطلبانه *"), ("organization", "سازمان / انجمن"), ("period", "بازهٔ زمانی"), ("description", "مسئولیت و اثر واقعی", True)],
    "publications": [("title", "عنوان مقاله / اثر *"), ("publication", "ژورنال / کنفرانس / ناشر"), ("period", "سال انتشار"), ("link", "لینک مقاله")],
    "references": [("name", "نام معرف *"), ("role", "سمت معرف"), ("organization", "سازمان"), ("email", "ایمیل معرف"), ("phone", "تلفن معرف")],
}
COLOR_PRESETS = {
    "آبی حرفه‌ای": "#2563EB", "سرمه‌ای": "#1E3A8A", "سبزآبی": "#0F766E", "سبز جنگلی": "#166534",
    "بنفش": "#7C3AED", "زرشکی": "#9F1239", "قرمز آجری": "#B91C1C", "نارنجی": "#C2410C",
    "کهربایی": "#B45309", "ذغالی": "#374151", "فیروزه‌ای": "#0E7490", "صورتی تیره": "#BE185D",
}
RECORD_NEW_BUTTON = {
    "education": "افزودن تحصیلات", "experience": "افزودن تجربه یا پروژهٔ شغلی", "projects": "افزودن پروژه",
    "certifications": "افزودن گواهی / دوره", "languages": "افزودن زبان", "links": "افزودن لینک", "awards": "افزودن جایزه",
    "volunteering": "افزودن فعالیت داوطلبانه", "publications": "افزودن مقاله / انتشار", "references": "افزودن معرف",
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
        self.presentation = deepcopy(document.get("presentation", {}))
        default_order = templates()[document["template"]]["section_order"]
        self.section_order = list(self.presentation.get("section_order") or default_order)
        self.hidden_sections = set(self.presentation.get("hidden_sections", []))
        self.section_title_fields = {}
        self.photo_data = document.get("photo")
        self.personal = {}
        self.records = {kind: [] for kind in RECORD_SCHEMAS}
        self.hosts = {kind: ft.Column(spacing=16) for kind in RECORD_SCHEMAS}
        self.assistant = OfflineAssistant()
        self.title_field = self.field("عنوان داخلی رزومه", document["title"], limit=150)
        self.template = ft.Dropdown(label="قالب خروجی", value=document["template"],
                                   options=[ft.DropdownOption(key=k, text=v["name"]) for k, v in templates().items()],
                                   on_select=app.mark_dirty, col={"xs": 12, "md": 6})
        current_accent = self.presentation.get("accent", "")
        self.accent_field = self.field("رنگ سفارشی HEX (نمونه: #2563EB؛ خالی = رنگ قالب)", current_accent, limit=7)
        self.palette = ft.Dropdown(label="۱۲ رنگ آماده", value=current_accent if current_accent in COLOR_PRESETS.values() else None,
                                   options=[ft.DropdownOption(key=color, text=f"{name}  {color}") for name, color in COLOR_PRESETS.items()],
                                   on_select=self.select_palette, col={"xs": 12, "md": 6})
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
        self.status = ft.Text("ویرایش‌ها پس از مکث کوتاه به‌طور خودکار در همین دستگاه ذخیره می‌شوند.", size=11, color=MUTED)
        self.control = self.build()

    def field(self, label, value="", multi=False, limit=250, col=None):
        return ft.TextField(label=label, value=value, multiline=multi,
                            min_lines=3 if multi else 1, max_lines=6 if multi else 1,
                            max_length=limit, border_radius=12, text_size=14,
                            border_color="#64748B", focused_border_color="#3B82F6",
                            on_change=self.app.mark_dirty,
                            col=col or {"xs": 12, "md": 12 if multi else 6})

    def open_cover_letter_module(self, e=None):
        is_new = not self.document.get("id")
        if (is_new or self.app.dirty) and not self.app.save(quiet=True):
            self.app.notify("برای پیوند نامه، ابتدا نام رزومه را وارد و تغییرات را ذخیره کنید.", True)
            return
        self.app.show_cover_letters(resume_id=self.document.get("id"))
        if is_new:
            self.app.notify("رزومه ذخیره شد و برای پیوند به نامه آماده است.")

    def select_palette(self, e):
        self.accent_field.value = e.control.value or ""
        self.app.mark_dirty()
        self.app.page.update()

    def _layout_controls(self):
        self.layout_host = ft.Column(spacing=8)
        self.section_title_fields = {}
        for kind in self.section_order:
            title_field = self.field(f"عنوان دلخواه برای {LABELS[kind]}",
                                     self.presentation.get("section_titles", {}).get(kind, ""), limit=80)
            self.section_title_fields[kind] = title_field

            def toggle(e, section=kind):
                if e.control.value:
                    self.hidden_sections.discard(section)
                else:
                    self.hidden_sections.add(section)
                self.app.mark_dirty()

            switch = ft.Switch(label="نمایش", value=kind not in self.hidden_sections, on_change=toggle)
            def move(delta, section=kind):
                old = self.section_order.index(section)
                new = max(0, min(len(self.section_order) - 1, old + delta))
                if new == old:
                    return
                self.section_order.insert(new, self.section_order.pop(old))
                self.layout_host.controls.insert(new, self.layout_host.controls.pop(old))
                self.app.mark_dirty()
                self.app.page.update()

            self.layout_host.controls.append(card(ft.Row([
                ft.Column([ft.Text(LABELS[kind], font_family="VazirmatnBold"), title_field], expand=True),
                switch,
                ft.Column([ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip="بخش بالاتر", on_click=lambda e, f=move: f(-1)),
                           ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip="بخش پایین‌تر", on_click=lambda e, f=move: f(1))], spacing=0),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER), padding=12))
        self.layout_host.controls = [self.layout_host.controls[self.section_order.index(k)] for k in self.section_order]
        return self.layout_host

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
            if multi:
                limit = 8000
            elif kind == "education" and key in ("degree", "institution", "field_of_study", "period"):
                limit = 500
            elif kind == "education" and key == "thesis":
                limit = 2000
            elif kind == "education" and key == "gpa":
                limit = 120
            else:
                limit = 250
            record[key] = self.field(label, item.get(key, ""), multi=multi, limit=limit,
                                     col={"xs": 12, "md": 12} if full else {"xs": 12, "md": 6})
            if key in ("url", "link", "email", "phone"):
                record[key].rtl = False

        if kind == "education":
            course_host = ft.Column(spacing=8)
            course_items = []
            course_controls = {}
            empty_hint = ft.Text("هنوز درسی اضافه نشده است؛ می‌توانید نمره را خالی بگذارید.", color=MUTED, size=12)
            show_courses = ft.Switch(label="نمایش دروس و نمرات در رزومهٔ نهایی",
                                     value=item.get("show_courses", False), on_change=self.app.mark_dirty)
            record["_course_items"] = course_items
            record["_course_host"] = course_host
            record["_show_courses"] = show_courses

            def add_course(course_data=None, dirty=True):
                course_data = course_data or {}
                if len(course_items) >= 50:
                    self.app.notify("برای هر دوره حداکثر ۵۰ درس شاخص مجاز است.", True)
                    return
                course = {
                    "name": self.field("نام درس", course_data.get("name", ""), limit=250),
                    "grade": self.field("نمره / سطح ارزیابی (اختیاری؛ متن آزاد)", course_data.get("grade", ""), limit=120),
                    "note": self.field("توضیح کوتاه / پروژهٔ مرتبط (اختیاری)", course_data.get("note", ""),
                                        multi=True, limit=2000, col={"xs": 12, "md": 12}),
                }

                def remove_course(e, course=course):
                    course_items.remove(course)
                    course_host.controls.remove(course_controls.pop(id(course)))
                    if not course_items:
                        course_host.controls.append(empty_hint)
                    self.app.mark_dirty()
                    self.app.page.update()

                def move_course(delta, course=course):
                    old = course_items.index(course)
                    new = max(0, min(len(course_items) - 1, old + delta))
                    if old == new:
                        return
                    course_items.insert(new, course_items.pop(old))
                    control = course_controls[id(course)]
                    course_host.controls.insert(new, course_host.controls.pop(course_host.controls.index(control)))
                    self.app.mark_dirty()
                    self.app.page.update()

                course_card = card(ft.Column([
                    ft.ResponsiveRow([course["name"], course["grade"], course["note"]], run_spacing=10),
                    ft.Row([
                        ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip="درس بالاتر", on_click=lambda e: move_course(-1)),
                        ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip="درس پایین‌تر", on_click=lambda e: move_course(1)),
                        action("حذف درس", remove_course, ft.Icons.DELETE_OUTLINE),
                    ], wrap=True),
                ], spacing=8), padding=12)
                course_items.append(course)
                if empty_hint in course_host.controls:
                    course_host.controls.remove(empty_hint)
                course_controls[id(course)] = course_card
                course_host.controls.append(course_card)
                if dirty:
                    self.app.mark_dirty()
                    self.app.page.update()

            for saved_course in item.get("featured_courses", []):
                add_course(saved_course, dirty=False)
            if not course_items:
                course_host.controls.append(empty_hint)
            record["_add_course"] = add_course

        def remove(e, record=record, kind=kind):
            self.records[kind].remove(record)
            self.hosts[kind].controls.remove(container)
            self.app.mark_dirty()
            self.app.page.update()

        def move(delta, record=record, kind=kind):
            items = self.records[kind]
            old_index = items.index(record)
            new_index = max(0, min(len(items) - 1, old_index + delta))
            if new_index == old_index:
                return
            items.insert(new_index, items.pop(old_index))
            widgets = self.hosts[kind].controls
            widgets.insert(new_index, widgets.pop(old_index))
            self.app.mark_dirty()
            self.app.page.update()

        buttons = [
            ft.IconButton(icon=ft.Icons.ARROW_UPWARD, tooltip="انتقال به مورد جدیدتر / بالاتر", on_click=lambda e: move(-1)),
            ft.IconButton(icon=ft.Icons.ARROW_DOWNWARD, tooltip="انتقال به مورد قدیمی‌تر / پایین‌تر", on_click=lambda e: move(1)),
            action("حذف این مورد", remove, ft.Icons.REMOVE_CIRCLE_OUTLINE),
        ]
        if kind == "experience":
            buttons.insert(0, action("افعال کنشی", lambda e: self.suggest_verbs(record["description"]), ft.Icons.BOLT_OUTLINED))
            buttons.insert(0, action("پیشنهاد آفلاین", lambda e: self.suggest_experience(record["description"]), ft.Icons.AUTO_FIX_HIGH))
        record_fields = [value for key, value in record.items() if not key.startswith("_")]
        body = [ft.ResponsiveRow(record_fields, run_spacing=14)]
        if kind == "education":
            body.extend([
                ft.Divider(),
                title("جزئیات دانشگاه و دروس شاخص (اختیاری)", 16),
                ft.Text("اطلاعات آزاد هستند. فهرست دروس را می‌توانید حتی وقتی از نمایش در رزومه خاموش است نگه دارید.",
                        color=MUTED, size=12),
                ft.Row([show_courses, action("افزودن درس شاخص", lambda e: record["_add_course"](), ft.Icons.ADD)], wrap=True),
                course_host,
            ])
        body.append(ft.Row(buttons, wrap=True))
        container = card(ft.Column(body, spacing=12), padding=18)
        self.records[kind].append(record)
        self.hosts[kind].controls.append(container)
        if dirty:
            self.app.mark_dirty()
            self.app.page.update()

    def show_snippets(self, field, choices, heading, append=False):
        def apply(text):
            current = (field.value or "").strip()
            field.value = (text + " " + current) if append and current else text
            self.app.page.pop_dialog()
            self.app.mark_dirty()
            self.app.page.update()
        self.app.page.show_dialog(ft.AlertDialog(
            title=title(heading, 17),
            content=ft.Container(width=560, content=ft.Column([
                ft.Text("نمونه‌ها آفلاین و عمومی‌اند؛ متن داخل [کروشه] را با واقعیت خودتان جایگزین کنید. هیچ ادعایی خودکار به رزومه افزوده نمی‌شود.", color=MUTED, size=12),
                *[card(ft.Column([ft.Text(choice), action("استفاده / افزودن", lambda e, text=choice: apply(text))]), padding=12) for choice in choices],
            ], tight=True, scroll=ft.ScrollMode.AUTO)),
            actions=[ft.TextButton("بستن", on_click=lambda e: self.app.page.pop_dialog())]))

    def suggest_summary(self, e):
        self.show_snippets(self.personal["summary"], self.assistant.SUMMARY_SAMPLES,
                           "نمونه‌جمله‌های خلاصهٔ حرفه‌ای")

    def suggest_verbs(self, field):
        self.show_snippets(field, self.assistant.POWER_VERBS, "افعال کنشی آفلاین", append=True)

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

    def _record_pane(self, intro, kinds_with_buttons, lesson_id=None):
        body = [ft.Text(intro, color=MUTED)]
        if lesson_id:
            body.append(action("راهنمای این بخش", lambda e, lesson=lesson_id: self.app.show_workshop(lesson), ft.Icons.SCHOOL_OUTLINED))
        for kind in kinds_with_buttons:
            body.extend([self.hosts[kind], action(RECORD_NEW_BUTTON[kind], lambda e, k=kind: self.add_record(k), ft.Icons.ADD)])
        return pane(body)

    def collect(self):
        email = (self.personal["email"].value or "").strip()
        self.personal["email"].error = "فرمت ایمیل معتبر نیست." if email and not EMAIL.fullmatch(email) else None
        self.personal["full_name"].error = None if (self.personal["full_name"].value or "").strip() else "نام الزامی است."
        doc = deepcopy(self.document)
        update = {"title": self.title_field.value or "", "template": self.template.value, "photo": self.photo_data,
                  "presentation": {"section_order": list(self.section_order),
                                   "hidden_sections": sorted(self.hidden_sections),
                                   "section_titles": {k: f.value.strip() for k, f in self.section_title_fields.items() if (f.value or "").strip()},
                                   "accent": self.accent_field.value or ""},
                  "personal": {k: f.value or "" for k, f in self.personal.items()},
                  "skills": _split_list(self.skills_field.value), "interests": _split_list(self.interests_field.value)}
        for kind, records in self.records.items():
            clean_records = []
            for record in records:
                saved = {key: field.value or "" for key, field in record.items() if not key.startswith("_")}
                if kind == "education":
                    saved["show_courses"] = bool(record["_show_courses"].value)
                    saved["featured_courses"] = [
                        {key: field.value or "" for key, field in course.items()}
                        for course in record["_course_items"]
                    ]
                clean_records.append(saved)
            update[kind] = clean_records
        doc.update(update)
        return validate_resume(doc)

    def build(self):
        panes = [
            pane([ft.Text("اطلاعات اصلی رزومه؛ نام و عنوان داخلی الزامی‌اند.", color=MUTED),
                  ft.ResponsiveRow([self.title_field, self.template], run_spacing=14),
                  ft.Row([action("راهنمای این بخش • انتخاب قالب", lambda e: self.app.show_workshop("formats"), ft.Icons.SCHOOL_OUTLINED),
                          action("راهنمای ATS", lambda e: self.app.show_workshop("ats"), ft.Icons.FACT_CHECK_OUTLINED)], wrap=True),
                  self._photo_section(),
                  ft.ResponsiveRow(list(self.personal.values()), run_spacing=14),
                  ft.Row([action("راهنمای این بخش • خلاصه", lambda e: self.app.show_workshop("formula"), ft.Icons.SCHOOL_OUTLINED),
                          action("نمونهٔ آفلاین برای خلاصهٔ حرفه‌ای", self.suggest_summary, ft.Icons.LIGHTBULB_OUTLINE)], wrap=True)]),
            self._record_pane("نام دانشگاه، مقطع، رشته و سال‌ها را آزاد وارد کنید؛ جزئیات دانشگاهی و دروس شاخص هم اختیاری‌اند.", ["education"]),
            self._record_pane("تجربهٔ کارآموزی، فعالیت انجمن و پروژهٔ درسی هم ارزشمند هستند؛ پروژه‌ها را جدا ثبت کنید.", ["experience", "projects"], "formula"),
            pane([action("راهنمای این بخش • مهارت‌ها", lambda e: self.app.show_workshop("formula"), ft.Icons.SCHOOL_OUTLINED),
                  self.skills_field,
                  action("پیشنهاد مهارت‌های مرتبط", self.suggest_skills, ft.Icons.AUTO_FIX_HIGH),
                  card(ft.Text("برای هر حوزه، مهارت را با ابزار، پروژه یا تجربهٔ واقعی پشتیبانی کنید. کلیدواژه‌های شغل هدف را فقط وقتی به کار ببرید که واقعاً با توانایی شما منطبق‌اند.", color=MUTED)),
                  self.interests_field]),
            self._record_pane("گواهی‌ها، دوره‌ها و زبان‌ها را ثبت کنید.", ["certifications", "languages"]),
            self._record_pane("لینک پروفایل حرفه‌ای (لینکدین، گیت‌هاب) و جوایز و افتخارات خود را ثبت کنید.", ["links", "awards"]),
            self._record_pane("فعالیت‌های اجتماعی و مقالات/انتشارات مرتبط را اضافه کنید.", ["volunteering", "publications"]),
            self._record_pane("اطلاعات معرف را فقط با رضایت ایشان وارد کنید؛ در صورت نیاز می‌توانید عبارت «در صورت درخواست ارائه می‌شود» را به‌عنوان یک معرف ثبت کنید.", ["references"]),
            pane([ft.Text("ترتیب، نمایش و عنوان بخش‌های خروجی PDF / HTML / Word را شخصی‌سازی کنید. اطلاعات پنهان‌شده در رزومه باقی می‌مانند.", color=MUTED),
                  ft.ResponsiveRow([self.palette, self.accent_field], run_spacing=12), self._layout_controls()]),
        ]
        self.tabs = ft.Tabs(length=9, expand=True, content=ft.Column([
            ft.TabBar(tabs=[ft.Tab(label=s) for s in ("شخصی", "تحصیلی", "شغلی و پروژه", "مهارت‌ها و علایق", "گواهی و زبان", "لینک‌ها و افتخارات", "داوطلبانه و مقالات", "معرف‌ها", "چیدمان و رنگ")], scrollable=True),
            ft.TabBarView(controls=panes, expand=True),
        ], expand=True))
        return ft.Container(padding=ft.Padding(24, 8, 24, 8), expand=True, content=ft.Column([
            ft.Row([title("ویرایش رزومه"), action("قطب‌نمای مهارت‌ها و علایق", lambda e: self.app.show_skills_compass(), ft.Icons.EXPLORE_OUTLINED), action("نامهٔ پوششی", self.open_cover_letter_module, ft.Icons.MAIL_OUTLINE), action("پیش‌نمایش و خروجی", lambda e: self.app.show_preview(), ft.Icons.VISIBILITY_OUTLINED)], wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            self.status, self.tabs,
        ], expand=True, spacing=12))


def _split_list(value):
    return list(dict.fromkeys(s.strip() for s in re.split(r"[,،;؛\n]+", value or "") if s.strip()))


def pane(controls):
    return ft.ListView(controls=controls, spacing=18, padding=ft.Padding(4, 20, 4, 90), expand=True)
