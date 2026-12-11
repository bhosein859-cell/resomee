import json
import flet as ft
from ui.theme import action, card, title, MUTED


def filter_resume_rows(rows, query):
    """Case-insensitive local search over resume title, name, and job headline."""
    query = (query or "").strip().casefold()
    if not query:
        return list(rows)
    matched = []
    for row in rows:
        try:
            person = json.loads(row.get("personal") or "{}") if isinstance(row.get("personal"), str) else row.get("personal", {})
        except (TypeError, ValueError):
            person = {}
        haystack = " ".join((row.get("title", ""), person.get("full_name", ""),
                             person.get("headline", ""))).casefold()
        if query in haystack:
            matched.append(row)
    return matched


def build_home(app):
    all_rows = app.db.list_resumes()
    rows = filter_resume_rows(all_rows, getattr(app, "home_query", ""))
    cards = []
    for row in rows:
        rid = row["id"]
        cards.append(card(ft.Column([
            ft.Row([ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, color="#3B82F6"),
                    ft.Text(row["title"], size=18, font_family="VazirmatnBold", expand=True)]),
            ft.Text("آخرین ذخیره (UTC): " + row["updated_at"][:16].replace("T", " "), size=11, color=MUTED),
            ft.Row([
                action("ویرایش", lambda e, r=rid: app.open_resume(r), ft.Icons.EDIT_OUTLINED),
                action("تکثیر", lambda e, r=rid: app.duplicate_resume(r), ft.Icons.CONTENT_COPY_OUTLINED),
                action("حذف", lambda e, r=rid: app.confirm_delete(r), ft.Icons.DELETE_OUTLINE),
            ], wrap=True),
        ], spacing=16), col={"xs": 12, "md": 6, "lg": 4}))

    def search_changed(e):
        app.home_query = e.control.value or ""
        app.content.content = build_home(app)
        app.page.update()

    search = ft.TextField(label="جست‌وجو بر اساس عنوان، نام یا هدف شغلی", value=getattr(app, "home_query", ""),
                          prefix_icon=ft.Icons.SEARCH, on_change=search_changed)
    empty = ("رزومه‌ای با این عبارت پیدا نشد؛ نام، عنوان رزومه یا هدف شغلی را امتحان کنید."
             if all_rows else "هنوز رزومه‌ای ندارید.")
    return ft.ListView(expand=True, padding=ft.Padding(24, 12, 24, 32), spacing=22, controls=[
        card(ft.Column([
            ft.Text("آیندهٔ شغلی‌ات را بساز", color="#60A5FA", size=13),
            title("تجربه‌های تو، روایت حرفه‌ای تو.", 29),
            ft.Text("رزومهٔ فارسی برای دانشجوها و متخصصان حوزه‌های گوناگون؛ بدون حساب کاربری یا سرویس ابری و با ذخیره‌سازی محلی.", color=MUTED),
            ft.Row([
                action("رزومهٔ جدید", lambda e: app.new_resume(), ft.Icons.ADD, True),
                action("بازیابی JSON", app.import_backup, ft.Icons.FILE_OPEN_OUTLINED),
                action("نمونه‌های حوزه‌های مختلف", lambda e: app.show_sample_picker(), ft.Icons.AUTO_AWESOME_OUTLINED),
                action("کارگاه رزومه‌نویسی", lambda e: app.show_workshop(), ft.Icons.SCHOOL_OUTLINED),
                action("قطب‌نمای مهارت‌ها و علایق", lambda e: app.show_skills_compass(), ft.Icons.EXPLORE_OUTLINED),
                action("نامه‌های پوششی", lambda e: app.show_cover_letters(), ft.Icons.MAIL_OUTLINE),
                action("۱۲ راهنمای آمادهٔ رزومه", lambda e: app.show_guides(), ft.Icons.TIPS_AND_UPDATES_OUTLINED),
            ], wrap=True, spacing=12),
        ], spacing=18), padding=28),
        search,
        ft.Row([title("رزومه‌های من"), ft.Text(f"{len(rows)} از {len(all_rows)} رزومه", color=MUTED)], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.ResponsiveRow(cards, spacing=18, run_spacing=18) if cards else card(ft.Column([
            ft.Icon(ft.Icons.SEARCH_OFF if all_rows else ft.Icons.NOTE_ADD_OUTLINED, size=42, color="#60A5FA"),
            title("نتیجه‌ای پیدا نشد" if all_rows else "اولین رزومه‌ات را شروع کن", 19),
            ft.Text(empty if all_rows else "اطلاعاتت فقط در پایگاه دادهٔ محلی همین دستگاه ذخیره می‌شود.", color=MUTED),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=14), padding=36),
        ft.Text("حریم خصوصی: پایگاه داده رمزگذاری نشده است. برای اطلاعات حساس از قفل و رمزگذاری دستگاه استفاده کنید.", size=11, color=MUTED),
    ])
