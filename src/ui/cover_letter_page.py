"""Offline cover-letter library and live, resume-matched editor."""
import json

import flet as ft
from logic.cover_letters import (
    CLOSING_BANK, CLOSING_STYLE_LABELS, blank_cover_letter, default_paragraphs,
    render_variables, sop_vs_cover_guide, validate_cover_letter,
)
from logic.resume_engine import templates
from logic.sections import effective_theme
from ui.theme import action, card, title, MUTED


def _resume_options(db):
    rows = db.list_resumes()
    options, labels = [], {}
    for row in rows:
        try:
            personal = json.loads(row.get("personal") or "{}")
        except (TypeError, ValueError):
            personal = {}
        name = personal.get("full_name") or "بدون نام"
        label = f"{row['title']} — {name}"
        options.append(ft.DropdownOption(key=row["id"], text=label))
        labels[row["id"]] = label
    return rows, options, labels


def build_cover_letter_library(app):
    letters = app.db.list_cover_letters()
    resumes, _, resume_labels = _resume_options(app.db)
    cards = []
    for letter in letters:
        rid = letter.get("resume_id")
        resume_label = resume_labels.get(rid, "رزومهٔ پیوندشده حذف شده است")
        role = letter.get("job_title") or "بدون عنوان موقعیت"
        company = letter.get("company") or "بدون نام سازمان"
        cards.append(card(ft.Column([
            ft.Row([ft.Icon(ft.Icons.MAIL_OUTLINE, color="#60A5FA"),
                    ft.Text(letter["title"], size=18, font_family="VazirmatnBold", expand=True)]),
            ft.Text(f"{role} · {company}", color=MUTED),
            ft.Text(f"متصل به: {resume_label}", size=12, color=MUTED),
            ft.Row([
                action("ویرایش", lambda e, lid=letter["id"]: app.show_cover_letter_editor(letter_id=lid), ft.Icons.EDIT_OUTLINED),
                action("حذف", lambda e, lid=letter["id"]: _confirm_delete(app, lid), ft.Icons.DELETE_OUTLINE),
            ], wrap=True),
        ], spacing=10), padding=18))
    controls = [
        ft.Row([title("نامه‌های پوششی من", 24),
                action("بازگشت", lambda e: app.return_from_cover_letters(), ft.Icons.ARROW_BACK)],
               wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Text("نامه‌ها به‌صورت محلی ذخیره می‌شوند و هر کدام به یک رزومه متصل‌اند. ساخت نامه نیازمند دست‌کم یک رزومهٔ ذخیره‌شده است.", color=MUTED),
        action("ساخت نامهٔ پوششی جدید", lambda e: app.show_cover_letter_editor(resume_id=getattr(app, "cover_letter_default_resume_id", None)), ft.Icons.ADD, True),
    ]
    if not resumes:
        controls.append(card(ft.Column([
            title("ابتدا یک رزومه ذخیره کنید", 18),
            ft.Text("برای درج نام و اطلاعات تماس در نامه، یک رزومهٔ محلی بسازید یا ذخیره کنید.", color=MUTED),
            action("رفتن به ویرایشگر رزومه", lambda e: app.new_resume(), ft.Icons.DESCRIPTION_OUTLINED),
        ], spacing=10), padding=22))
    elif cards:
        controls.extend(cards)
    else:
        controls.append(card(ft.Column([
            title("هنوز نامه‌ای ندارید", 18),
            ft.Text("برای هر موقعیت شغلی می‌توانید نامه‌ای جدا بسازید و آن را به رزومهٔ مناسب پیوند دهید.", color=MUTED),
        ], spacing=8), padding=22))
    return ft.ListView(controls=controls, expand=True, spacing=16, padding=ft.Padding(24, 16, 24, 32))


def _confirm_delete(app, letter_id):
    app.confirm("حذف نامهٔ پوششی؟", "این نامه برای همیشه از پایگاه دادهٔ محلی حذف می‌شود.",
                lambda: (app.db.delete_cover_letter(letter_id), app.show_cover_letters()))


def build_cover_letter_editor(app, letter=None, default_resume_id=None):
    rows, options, _ = _resume_options(app.db)
    if letter:
        state = validate_cover_letter(letter)
    else:
        selected_id = default_resume_id if any(row["id"] == default_resume_id for row in rows) else (rows[0]["id"] if rows else None)
        state = blank_cover_letter(selected_id)
        if selected_id:
            resume = app.db.get(selected_id)
            compass = app.db.get_skills_compass_profile()
            generated = default_paragraphs(resume, compass, language=state["language"])
            state.update(generated)
            state["resume_id"] = selected_id
            state["closing"] = CLOSING_BANK["formal"]["fa"]

    dirty = {"value": False}
    languages = [("fa", "فارسی"), ("en", "English")]
    selected_id = state.get("resume_id")
    is_fa = state["language"] == "fa"
    previous_language = {"value": state["language"]}

    def mark_dirty():
        dirty["value"] = True
        app.cover_letter_dirty = True
        status.value = "تغییرات ذخیره‌نشده‌اند."
        status.color = "#FBBF24"

    def changed(e=None):
        mark_dirty()
        refresh_preview()

    def text_field(label, value="", multiline=False, max_length=5000, rtl=is_fa, min_lines=2):
        field = ft.TextField(label=label, value=value, multiline=multiline,
                             min_lines=min_lines if multiline else 1,
                             max_lines=8 if multiline else 1, max_length=max_length,
                             rtl=rtl, border_radius=12, border_color="#64748B",
                             focused_border_color="#3B82F6", on_change=changed)
        return field

    title_field = text_field("عنوان داخلی نامه", state["title"], max_length=150, rtl=True)
    resume_dropdown = ft.Dropdown(label="رزومهٔ پیوندشده", value=selected_id, options=options,
                                  on_select=lambda e: refresh_preview(mark=True), expand=True)
    language_dropdown = ft.Dropdown(label="زبان نامه", value=state["language"],
                                    options=[ft.DropdownOption(key=key, text=label) for key, label in languages],
                                    on_select=lambda e: change_language(e))
    job_field = text_field("عنوان موقعیت شغلی", state["job_title"], max_length=180, rtl=is_fa)
    company_field = text_field("نام شرکت / سازمان", state["company"], max_length=180, rtl=is_fa)
    needs_field = text_field("نیازهای کلیدی آگهی (اختیاری)", state["target_needs"], multiline=True, max_length=1500, rtl=is_fa)
    opening_field = text_field("مقدمه", state["opening"], multiline=True, max_length=5000, rtl=is_fa, min_lines=3)
    body_field = text_field("بدنهٔ اصلی", state["body"], multiline=True, max_length=10000, rtl=is_fa, min_lines=6)
    closing_enabled = ft.Switch(label="نمایش جمع‌بندی و دعوت به اقدام", value=state["closing_enabled"],
                                on_change=lambda e: toggle_closing(e))
    closing_style = ft.Dropdown(label="سبک پایان‌بندی", value=state["closing_style"],
                                options=[ft.DropdownOption(key=k, text=v) for k, v in CLOSING_STYLE_LABELS.items()],
                                on_select=lambda e: select_closing_style(e), expand=True)
    closing_field = text_field("پایان‌بندی و دعوت به مصاحبه / گفت‌وگو", state["closing"],
                               multiline=True, max_length=4000, rtl=is_fa, min_lines=3)
    closing_panel = ft.Column([ft.Row([closing_style], wrap=True), closing_field], spacing=10,
                              visible=state["closing_enabled"])
    guide = ft.Text(sop_vs_cover_guide(state["language"]), size=12, color=MUTED)
    status = ft.Text("تغییرات ذخیره‌نشده‌اند.", size=11, color="#FBBF24")
    preview = ft.Column(spacing=12)
    preview_host = ft.Container(content=preview, padding=16, bgcolor="#FFFFFF", border_radius=14)

    def current_resume():
        rid = resume_dropdown.value
        if not rid:
            return None
        try:
            return app.db.get(rid)
        except KeyError:
            return None

    def current_doc():
        return validate_cover_letter({
            "id": state.get("id"), "resume_id": resume_dropdown.value,
            "title": title_field.value or "", "language": language_dropdown.value or "fa",
            "job_title": job_field.value or "", "company": company_field.value or "",
            "target_needs": needs_field.value or "", "opening": opening_field.value or "",
            "body": body_field.value or "", "closing_enabled": closing_enabled.value,
            "closing_style": closing_style.value or "formal", "closing": closing_field.value or "",
        })

    def refresh_preview(mark=False):
        if mark:
            mark_dirty()
        resume = current_resume()
        if not resume:
            person, accent = {}, "#3B82F6"
        else:
            person = resume["personal"]
            theme = effective_theme(resume, templates()[resume["template"]])
            accent = theme.get("accent", "#3B82F6")
        if resume:
            layout = theme.get("layout", "banner")
            header_bg = theme.get("header", accent) if layout in ("banner", "executive") else "#F1F5F9"
            header_fg = "#FFFFFF" if layout in ("banner", "executive") else "#172033"
            detail_fg = "#E2E8F0" if layout in ("banner", "executive") else "#475569"
        else:
            header_bg, header_fg, detail_fg = accent, "#FFFFFF", "#E2E8F0"
        language = language_dropdown.value or "fa"
        rtl = language == "fa"
        job = job_field.value or ("[عنوان شغلی]" if rtl else "[Job title]")
        company = company_field.value or ("[شرکت/سازمان]" if rtl else "[Company/organization]")
        display = [
            ft.Container(bgcolor=header_bg, padding=16, border_radius=10, content=ft.Column([
                ft.Text(person.get("full_name") or ("[نام شما]" if rtl else "[Your name]"),
                        color=header_fg, size=21, font_family="VazirmatnBold", rtl=rtl),
                ft.Text(person.get("headline", ""), color=detail_fg, rtl=rtl),
                ft.Text(" · ".join(value for value in (person.get("email", ""), person.get("phone", ""), person.get("city", "")) if value),
                        color=detail_fg, size=11, rtl=rtl),
            ], spacing=4)),
            ft.Text(("موضوع: " if rtl else "Re: ") + f"{job} — {company}", color=accent, size=15, font_family="VazirmatnBold", rtl=rtl),
            ft.Text(render_variables(opening_field.value or "", job, company), color="#172033", size=13, selectable=True, rtl=rtl),
            ft.Text(render_variables(body_field.value or "", job, company), color="#172033", size=13, selectable=True, rtl=rtl),
        ]
        if closing_enabled.value:
            display.append(ft.Container(height=1, bgcolor="#CBD5E1"))
            display.append(ft.Text(render_variables(closing_field.value or "", job, company), color="#172033", size=13, selectable=True, rtl=rtl))
        display.extend([
            ft.Text("با احترام،" if rtl else "Sincerely,", color="#172033", size=13, rtl=rtl),
            ft.Text(person.get("full_name") or ("[نام شما]" if rtl else "[Your name]"), color=accent,
                    size=13, font_family="VazirmatnBold", rtl=rtl),
        ])
        preview.controls = display
        guide.value = sop_vs_cover_guide(language)
        closing_panel.visible = closing_enabled.value
        app.page.update()

    def change_language(e):
        language = e.control.value or "fa"
        old_language = previous_language["value"]
        style = closing_style.value or "formal"
        if closing_field.value == CLOSING_BANK[style][old_language]:
            closing_field.value = CLOSING_BANK[style][language]
        previous_language["value"] = language
        rtl = language == "fa"
        for field in (job_field, company_field, needs_field, opening_field, body_field, closing_field):
            field.rtl = rtl
        mark_dirty()
        refresh_preview()

    def toggle_closing(e):
        mark_dirty()
        refresh_preview()

    def select_closing_style(e):
        style = e.control.value or "formal"
        language = language_dropdown.value or "fa"
        closing_field.value = CLOSING_BANK[style][language]
        mark_dirty()
        refresh_preview()

    def regenerate(e):
        resume = current_resume()
        if not resume:
            app.notify("ابتدا یک رزومهٔ موجود را پیوند دهید.", True)
            return
        language = language_dropdown.value or "fa"
        generated = default_paragraphs(resume, app.db.get_skills_compass_profile(),
                                       job_field.value or "", company_field.value or "", language,
                                       needs_field.value or "")
        title_field.value = generated["title"]
        opening_field.value = generated["opening"]
        body_field.value = generated["body"]
        closing_field.value = CLOSING_BANK[closing_style.value or "formal"][language]
        mark_dirty()
        refresh_preview()
        app.notify("پیش‌نویس تازه شد؛ متن را با تجربه‌ها و شواهد واقعی خود بازبینی کنید.")

    def collect():
        doc = current_doc()
        if not doc["resume_id"]:
            raise ValueError("برای ذخیره یا خروجی، یک رزومهٔ پیوندشده انتخاب کنید.")
        if not current_resume():
            raise ValueError("رزومهٔ پیوندشده در دسترس نیست؛ رزومهٔ دیگری انتخاب کنید.")
        return doc

    def save(e=None):
        try:
            saved = app.db.save_cover_letter(collect())
            state.update(saved)
            dirty["value"] = False
            app.cover_letter_dirty = False
            status.value = "نامه به‌صورت محلی ذخیره شد."
            status.color = "#22C55E"
            app.page.update()
            app.notify("نامهٔ پوششی ذخیره شد.")
        except (ValueError, KeyError) as exc:
            app.notify(str(exc), True)

    def back(e=None):
        if dirty["value"]:
            app.confirm("تغییرات ذخیره‌نشده", "بازگشت بدون ذخیره، ویرایش فعلی نامه را کنار می‌گذارد. ادامه می‌دهید؟",
                        app.show_cover_letters)
        else:
            app.show_cover_letters()

    async def export_pdf(e):
        try:
            await app.export_cover_letter("pdf", collect(), current_resume())
        except ValueError as exc:
            app.notify(str(exc), True)

    async def export_text(e):
        try:
            await app.export_cover_letter("txt", collect(), current_resume())
        except ValueError as exc:
            app.notify(str(exc), True)

    # All handlers exist before the first render call.
    root = ft.ListView(expand=True, spacing=14, padding=ft.Padding(20, 12, 20, 28), controls=[
        ft.Row([title("نامهٔ پوششی حرفه‌ای", 23), action("بازگشت", back, ft.Icons.ARROW_BACK)], wrap=True,
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Text("قالب و بانک‌های متن همراه برنامه‌اند و بدون شبکه کار می‌کنند. پاراگراف‌ها آزادانه قابل ویرایش‌اند.", color=MUTED, size=12),
        ft.ResponsiveRow([
            ft.Container(content=ft.Column([
                ft.ResponsiveRow([title_field, language_dropdown], run_spacing=10),
                resume_dropdown,
                ft.ResponsiveRow([job_field, company_field], run_spacing=10),
                needs_field,
                ft.Row([action("ساخت/بازسازی پیش‌نویس از رزومه", regenerate, ft.Icons.AUTO_AWESOME_OUTLINED),
                        action("ذخیره نامه", save, ft.Icons.SAVE_OUTLINED, True)], wrap=True),
                status,
                title("۱. مقدمه", 17), opening_field,
                title("۲. بدنهٔ اصلی", 17), body_field,
                title("۳. جمع‌بندی و دعوت به اقدام", 17), closing_enabled, closing_panel, guide,
                ft.Text("متغیرهای {job_title} و {company} در پیش‌نمایش با اطلاعات موقعیت جایگزین می‌شوند.", color=MUTED, size=11),
                ft.Row([action("دریافت PDF", export_pdf, ft.Icons.PICTURE_AS_PDF_OUTLINED),
                        action("فایل متنی قابل‌اشتراک", export_text, ft.Icons.TEXT_SNIPPET_OUTLINED)], wrap=True),
            ], spacing=10), col={"xs": 12, "lg": 7}),
            ft.Container(content=ft.Column([
                title("پیش‌نمایش زنده", 18), preview_host,
            ], spacing=10), col={"xs": 12, "lg": 5}),
        ], run_spacing=16),
    ])
    refresh_preview()
    return root
