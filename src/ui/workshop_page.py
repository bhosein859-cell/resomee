"""Standalone offline workshop UI with bilingual lessons and locally saved progress."""
import flet as ft
from logic.workshop_content import CHECKLIST_ITEMS, LESSON_IDS, WORKSHOP
from ui.theme import action, card, title, MUTED


def build_workshop(app, focus_lesson=None):
    language = getattr(app, "workshop_language", "fa")
    content = WORKSHOP[language]
    is_fa = language == "fa"
    app.workshop_progress = app.db.get_workshop_progress()
    progress = app.workshop_progress
    completed = set(progress["completed_lessons"])
    checked = set(progress["checked_items"])
    lesson_count = ft.Text(size=12, color=MUTED)
    bar = ft.ProgressBar(value=0, color="#3B82F6")
    lesson_checks = {}
    checklist_checks = {}

    def persist():
        progress["completed_lessons"] = sorted(completed)
        progress["checked_items"] = sorted(checked)
        app.db.save_workshop_progress(progress)
        lesson_count.value = (f"{len(completed)} از ۵ درس تکمیل شد" if is_fa else f"{len(completed)} of 5 lessons complete")
        bar.value = len(completed) / len(LESSON_IDS)
        app.page.update()

    def make_lesson_callback(lesson_id):
        def changed(e):
            if e.control.value:
                completed.add(lesson_id)
            else:
                completed.discard(lesson_id)
            persist()
        return changed

    def checklist_callback(item_id):
        def changed(e):
            if e.control.value:
                checked.add(item_id)
            else:
                checked.discard(item_id)
            persist()
        return changed

    def apply_example(example):
        app.apply_workshop_example(example)

    lesson_views = []
    for lesson in content["lessons"]:
        lesson_id = lesson["id"]
        controls = [
            card(ft.Column([title(lesson["title"], 20),
                            *[ft.Text("• " + bullet, size=14, selectable=True) for bullet in lesson["bullets"]]], spacing=10), padding=20),
            ft.Checkbox(label=("این درس را خواندم" if is_fa else "Mark this lesson as read"),
                        value=lesson_id in completed, on_change=make_lesson_callback(lesson_id)),
        ]
        if lesson_id == "formula":
            controls.append(title("نمونه‌های قبل و بعد — جای کروشه‌ها را با واقعیت خودتان عوض کنید" if is_fa else
                                  "Before and after — replace bracketed parts with your real evidence", 18))
            for example in content["examples"]:
                controls.append(card(ft.Column([
                    ft.Text(example["title"], size=16, font_family="VazirmatnBold"),
                    ft.Text(("قبل: " if is_fa else "Before: ") + example["before"], color="#F97316", selectable=True),
                    ft.Text(("بعد: " if is_fa else "After: ") + example["after"], color="#22C55E", selectable=True),
                    action(("اعمال در رزومه" if is_fa else "Apply to resume"),
                           lambda e, item=example: apply_example(item), ft.Icons.ADD_CIRCLE_OUTLINE),
                ], spacing=8), padding=16))
        lesson_views.append(ft.ListView(controls=controls, spacing=14, padding=ft.Padding(16, 16, 16, 32), expand=True))

    checklist_controls = [
        card(ft.Column([
            title("چک‌لیست نهایی پیش از ارسال" if is_fa else "Final pre-send checklist", 20),
            ft.Text("موارد تکمیل‌شده روی همین دستگاه ذخیره می‌شوند." if is_fa else
                    "Checked items are saved locally on this device.", color=MUTED),
        ], spacing=8), padding=18),
    ]
    for index, text in enumerate(content["checklist"]):
        item_id = CHECKLIST_ITEMS[index]
        checkbox = ft.Checkbox(label=text, value=item_id in checked, on_change=checklist_callback(item_id))
        checklist_checks[item_id] = checkbox
        checklist_controls.append(checkbox)
    checklist_controls.append(action("بازگشت به رزومه" if is_fa else "Return to resume",
                                     lambda e: app.return_from_workshop(), ft.Icons.ARROW_BACK))
    lesson_tabs = [ft.Tab(label=lesson["title"]) for lesson in content["lessons"]]
    checklist_tab = ft.Tab(label=("چک‌لیست نهایی" if is_fa else "Final checklist"))
    tab_bar = ft.TabBar(tabs=lesson_tabs + [checklist_tab], scrollable=True)
    def tab_changed(e):
        index = e.control.selected_index
        app.workshop_selected_index = index
        app.workshop_focus = LESSON_IDS[index] if 0 <= index < len(LESSON_IDS) else None

    initial_index = LESSON_IDS.index(focus_lesson) if focus_lesson in LESSON_IDS else getattr(app, "workshop_selected_index", 0)
    tabs = ft.Tabs(length=6, selected_index=initial_index, on_change=tab_changed, expand=True,
                   content=ft.Column([tab_bar, ft.TabBarView(controls=lesson_views + [
                       ft.ListView(controls=checklist_controls, spacing=10, padding=ft.Padding(16, 16, 16, 32), expand=True)], expand=True)], expand=True))
    app.workshop_tabs = tabs

    def select_language(e):
        app.workshop_language = e.control.value or "fa"
        app.content.content = build_workshop(app, getattr(app, "workshop_focus", None))
        app.page.update()

    language_picker = ft.Dropdown(label=("زبان کارگاه" if is_fa else "Workshop language"), value=language,
                                  options=[ft.DropdownOption(key="fa", text="فارسی"),
                                           ft.DropdownOption(key="en", text="English")],
                                  on_select=select_language, width=180)
    intro = ("پنج درس کوتاه، مثال‌های قابل اجرا و یک چک‌لیست؛ همهٔ محتوا داخل برنامه است و آفلاین کار می‌کند."
             if is_fa else "Five short lessons, practical examples, and a checklist. All content is bundled and works offline.")
    back_label = "بازگشت" if is_fa else "Back"
    page_title = "کارگاه رزومه‌نویسی" if is_fa else "Resume Writing Workshop"
    done_label = f"{len(completed)} از ۵ درس تکمیل شد" if is_fa else f"{len(completed)} of 5 lessons complete"
    lesson_count.value = done_label
    bar.value = len(completed) / len(LESSON_IDS)
    top = ft.Row([title(page_title, 23), language_picker,
                  action(back_label, lambda e: app.return_from_workshop(), ft.Icons.ARROW_BACK)],
                 alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True)
    root = ft.Container(rtl=is_fa, expand=True, padding=ft.Padding(20, 10, 20, 12),
                        content=ft.Column([top, ft.Text(intro, color=MUTED), lesson_count, bar, tabs], expand=True, spacing=8))
    # A direct editor shortcut opens the associated lesson instead of the first tab.
    if focus_lesson in LESSON_IDS:
        try:
            tabs.selected_index = LESSON_IDS.index(focus_lesson)
        except (AttributeError, TypeError):
            pass
    return root
