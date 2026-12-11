"""Offline skill/interest/value chooser and deterministic résumé guidance UI."""
import flet as ft
from logic.skills_compass import (
    SKILL_CATEGORIES, achievement_prompts, add_custom, bank_for,
    clean_profile, find_suggestions, move_priority, normalize, recommendations, related_skills, remove_custom,
    replace_custom, summary_drafts, toggle_choice,
)
from ui.theme import action, card, title, MUTED
from logic.resume_engine import templates


CATEGORY_TABS = (("skills", "مهارت‌ها"), ("interests", "علایق"), ("values", "ارزش‌ها"))


def build_skills_compass(app):
    profile = clean_profile(app.db.get_skills_compass_profile())
    app.compass_profile = profile
    catalog_hosts, selected_hosts, search_fields, custom_fields, related_hosts = {}, {}, {}, {}, {}
    skill_group = {"value": "all"}
    recommendation_text = ft.Text(size=13, color=MUTED)
    recommendation_title = ft.Text(size=17, font_family="VazirmatnBold")
    draft_host = ft.Column(spacing=10)
    phrase_host = ft.Column(spacing=10)

    def refresh_recommendation():
        rec = recommendations(profile)
        recommendation_title.value = f"قالب پیشنهادی: {templates()[rec['template']]['name']}"
        section_labels = {"summary": "خلاصه", "education": "تحصیلات", "publications": "انتشارات",
                          "experience": "تجربه", "projects": "پروژه‌ها", "skills": "مهارت‌ها",
                          "certifications": "گواهی‌ها", "languages": "زبان‌ها", "links": "پیوندها",
                          "awards": "افتخارات"}
        order = " ← ".join(section_labels.get(key, key) for key in rec["section_order"][:5])
        recommendation_text.value = rec["reason"] + " ترتیب پیشنهادی: " + order

    def persist():
        nonlocal profile
        profile = clean_profile(profile)
        app.compass_profile = profile
        app.db.save_skills_compass_profile(profile)
        for category in catalog_hosts:
            render_selected(category)
            render_catalog(category)
        if "skills" in related_hosts:
            render_related_skills()
        refresh_recommendation()
        render_drafts()
        render_phrases()
        app.page.update()

    def selected_key(category):
        return category

    def edit_custom_item(category, item):
        field = ft.TextField(label="ویرایش مورد دلخواه", value=item, max_length=120, autofocus=True)

        def save_edit(e):
            nonlocal profile
            value = " ".join((field.value or "").split())
            if normalize(value) == normalize(item):
                app.page.pop_dialog()
                return
            updated, changed = replace_custom(profile, category, item, value)
            if not changed:
                app.notify("مقدار جدید خالی، بیش از حد مجاز یا تکراری است.", True)
                return
            profile = updated
            app.page.pop_dialog()
            persist()

        app.page.show_dialog(ft.AlertDialog(modal=True, title=title("ویرایش مورد دلخواه", 18), content=field,
            actions=[ft.TextButton("لغو", on_click=lambda e: app.page.pop_dialog()),
                     ft.TextButton("ذخیره", on_click=save_edit)]))

    def delete_custom_item(category, item):
        nonlocal profile
        profile, removed = remove_custom(profile, category, item)
        if removed:
            persist()
        else:
            app.notify("این مورد در بانک سفارشی پیدا نشد.", True)

    def render_selected(category):
        host = selected_hosts[category]
        host.controls.clear()
        items = profile[selected_key(category)]
        if not items:
            host.controls.append(ft.Text("هنوز موردی انتخاب نشده است.", color=MUTED, size=12))
            return
        for rank, item in enumerate(items, 1):
            def move(delta, category=category, item=item):
                nonlocal profile
                profile = move_priority(profile, category, item, delta)
                persist()
            def remove(e, category=category, item=item):
                nonlocal profile
                profile = toggle_choice(profile, category, item)
                persist()
            controls = [
                ft.Text(f"{rank}.", color="#60A5FA", width=28),
                ft.Text(item, expand=True, selectable=True),
                ft.IconButton(ft.Icons.ARROW_UPWARD, tooltip="اولویت بالاتر", on_click=lambda e, f=move: f(-1)),
                ft.IconButton(ft.Icons.ARROW_DOWNWARD, tooltip="اولویت پایین‌تر", on_click=lambda e, f=move: f(1)),
                ft.IconButton(ft.Icons.CLOSE, tooltip="حذف از انتخاب‌ها", on_click=remove),
            ]
            custom_key = {"skills": "custom_skills", "interests": "custom_interests", "values": "custom_values"}[category]
            if normalize(item) in {normalize(value) for value in profile[custom_key]}:
                controls.extend([
                    ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="ویرایش مورد دلخواه",
                                  on_click=lambda e, c=category, value=item: edit_custom_item(c, value)),
                    ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="حذف مورد از بانک شخصی",
                                  on_click=lambda e, c=category, value=item: delete_custom_item(c, value)),
                ])
            host.controls.append(ft.Row(controls, spacing=4))

    def render_catalog(category, query=None):
        if query is None:
            query = (custom_fields.get(category).value if custom_fields.get(category) else "") or (search_fields[category].value or "")
        group = None if category != "skills" or skill_group["value"] == "all" else skill_group["value"]
        matches = find_suggestions(category, query, group, profile, limit=12)
        host = catalog_hosts[category]
        host.controls.clear()
        if not matches:
            host.controls.append(ft.Text("موردی پیدا نشد؛ می‌توانید عبارت دلخواه را اضافه کنید.", color=MUTED, size=12))
        else:
            custom_key = {"skills": "custom_skills", "interests": "custom_interests", "values": "custom_values"}[category]
            custom_items = {normalize(value) for value in profile[custom_key]}
            for item in matches:
                choice = action(item, lambda e, c=category, value=item: choose(c, value), ft.Icons.ADD)
                if normalize(item) in custom_items:
                    host.controls.append(ft.Row([
                        choice,
                        ft.IconButton(ft.Icons.EDIT_OUTLINED, tooltip="ویرایش مورد دلخواه",
                                      on_click=lambda e, c=category, value=item: edit_custom_item(c, value)),
                        ft.IconButton(ft.Icons.DELETE_OUTLINE, tooltip="حذف از بانک شخصی",
                                      on_click=lambda e, c=category, value=item: delete_custom_item(c, value)),
                    ], spacing=2, wrap=True))
                else:
                    host.controls.append(choice)

    def choose(category, item):
        nonlocal profile
        profile = toggle_choice(profile, category, item)
        persist()

    def render_related_skills():
        host = related_hosts["skills"]
        host.controls.clear()
        items = related_skills(profile)
        if not items:
            host.controls.append(ft.Text("برای دیدن پیشنهادهای مرتبط، یک علاقه انتخاب کنید.", color=MUTED, size=12))
            return
        host.controls.extend(action(item, lambda e, value=item: choose("skills", value), ft.Icons.ADD)
                             for item in items)

    def add_custom_item(category):
        nonlocal profile
        candidate = (custom_fields[category].value or "").strip()
        if not candidate:
            app.notify("ابتدا یک مورد بنویسید.", True)
            return
        profile, added = add_custom(profile, category, candidate)
        if not added:
            # If an existing bank item was typed, one tap selects it instead of making a duplicate.
            existing = next((x for x in bank_for(category, profile=profile)
                             if x.casefold() == candidate.casefold()), None)
            if existing and normalize(existing) not in {normalize(item) for item in profile[category]}:
                profile = toggle_choice(profile, category, existing)
            else:
                app.notify("این مورد از قبل در بانک یا انتخاب‌ها وجود دارد.")
                return
        custom_fields[category].value = ""
        persist()

    def render_drafts():
        draft_host.controls.clear()
        for index, text in enumerate(summary_drafts(profile), 1):
            field = ft.TextField(label=f"پیش‌نویس {index} — کاملاً قابل ویرایش", value=text,
                                 multiline=True, min_lines=2, max_lines=4, expand=True)
            draft_host.controls.append(card(ft.Column([
                field,
                action("اعمال در خلاصهٔ رزومه", lambda e, f=field: app.apply_compass_summary(f.value or ""), ft.Icons.NOTE_ADD_OUTLINED),
            ], spacing=8), padding=12))

    def render_phrases():
        phrase_host.controls.clear()
        for index, text in enumerate(achievement_prompts(profile), 1):
            field = ft.TextField(label=f"الگوی دستاورد {index} — جاهای [کروشه] را با واقعیت پر کنید",
                                 value=text, multiline=True, min_lines=2, max_lines=4, expand=True)
            phrase_host.controls.append(card(ft.Column([
                field,
                action("افزودن به پیش‌نویس تجربه", lambda e, f=field: app.apply_compass_phrase(f.value or ""), ft.Icons.ADD_CIRCLE_OUTLINE),
            ], spacing=8), padding=12))

    def panel(category, label):
        search = ft.TextField(label=f"جست‌وجو در {label}", prefix_icon=ft.Icons.SEARCH,
                              on_change=lambda e, c=category: render_catalog(c, e.control.value or ""))
        search_fields[category] = search
        selected = ft.Column(spacing=4)
        selected_hosts[category] = selected
        catalog = ft.Row(wrap=True, spacing=8, run_spacing=8)
        catalog_hosts[category] = catalog
        custom = ft.TextField(label=f"افزودن {label} دلخواه", hint_text="برای دیدن پیشنهادهای نزدیک تایپ کنید",
                              max_length=120, on_change=lambda e, c=category: render_catalog(c, e.control.value or ""))
        custom_fields[category] = custom
        controls = []
        if category == "skills":
            group_dropdown = ft.Dropdown(label="دستهٔ مهارت", value="all", width=240,
                options=[ft.DropdownOption(key="all", text="همهٔ دسته‌ها")]
                        + [ft.DropdownOption(key=k, text=v) for k, v in SKILL_CATEGORIES.items()],
                on_select=lambda e: (skill_group.update(value=e.control.value), render_catalog("skills"), app.page.update()))
            related = ft.Row(wrap=True, spacing=8, run_spacing=8)
            related_hosts["skills"] = related
            controls.extend([group_dropdown, title("پیشنهاد مهارت بر اساس علایق منتخب", 15), related])
        controls.extend([
            ft.Text("مهم‌ترین‌ها را اول انتخاب کنید؛ برای تنظیم اولویت از پیکان‌ها استفاده کنید.", color=MUTED, size=12),
            search, catalog,
            ft.Row([custom, action("افزودن دلخواه", lambda e, c=category: add_custom_item(c), ft.Icons.ADD)], wrap=True),
            title(f"اولویت‌های انتخاب‌شده — {label}", 16), selected,
        ])
        render_selected(category)
        render_catalog(category)
        if category == "skills":
            render_related_skills()
        return ft.ListView(controls=controls, spacing=12, padding=ft.Padding(14, 14, 14, 24), expand=True)

    panels = [panel(key, label) for key, label in CATEGORY_TABS]
    refresh_recommendation()
    render_drafts()
    render_phrases()

    def apply_recommendation(e):
        app.apply_compass_recommendation(recommendations(profile), profile)

    recommendation_card = card(ft.Column([
        recommendation_title, recommendation_text,
        ft.Text("پیشنهاد بر اساس انتخاب‌های همین دستگاه و قواعد ساده است؛ خودتان قالب و ترتیب را تأیید یا تغییر دهید.", color=MUTED, size=12),
        action("اعمال قالب، ترتیب و مهارت‌های منتخب در رزومه", apply_recommendation, ft.Icons.AUTO_FIX_HIGH),
    ], spacing=8), padding=16)
    drafts_panel = ft.ListView(controls=[
        title("خلاصه‌های حرفه‌ای پیشنهادی", 19),
        ft.Text("متن‌ها محلی و قالب‌محورند، نه متن‌ساز هوش مصنوعی؛ پیش از اعمال، ادعاها و کروشه‌ها را با اطلاعات واقعی ویرایش کنید.", color=MUTED, size=12),
        draft_host,
    ], spacing=10, padding=ft.Padding(14, 14, 14, 24), expand=True)
    phrases_panel = ft.ListView(controls=[
        title("الگوهای دستاورد هم‌راستا با علایق و ارزش‌ها", 19),
        ft.Text("الگوها ادعای دستاورد نمی‌سازند؛ فقط جای خالی برای اقدام و نتیجهٔ واقعی می‌گذارند.", color=MUTED, size=12),
        phrase_host,
    ], spacing=10, padding=ft.Padding(14, 14, 14, 24), expand=True)

    tab_specs = [
        ft.Tab(label="مهارت‌ها", icon=ft.Icons.BUILD_OUTLINED),
        ft.Tab(label="علایق", icon=ft.Icons.FAVORITE_OUTLINE),
        ft.Tab(label="ارزش‌ها", icon=ft.Icons.VERIFIED_OUTLINED),
        ft.Tab(label="خلاصه‌ها", icon=ft.Icons.NOTE_ALT_OUTLINED),
        ft.Tab(label="الگوهای دستاورد", icon=ft.Icons.TIPS_AND_UPDATES_OUTLINED),
    ]
    tabs = ft.Tabs(length=5, expand=True, content=ft.Column([
        ft.TabBar(tabs=tab_specs, scrollable=True),
        ft.TabBarView(controls=panels + [drafts_panel, phrases_panel], expand=True),
    ], expand=True))
    app.compass_tabs = tabs
    root = ft.Container(expand=True, padding=ft.Padding(20, 10, 20, 12), content=ft.Column([
        ft.Row([title("قطب‌نمای مهارت‌ها، علایق و ارزش‌ها", 22),
                action("بازگشت", lambda e: app.return_from_skills_compass(), ft.Icons.ARROW_BACK)],
               wrap=True, alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Text("بانک‌ها، جست‌وجو و پیشنهادها کاملاً آفلاین‌اند. پروفایل انتخابی برای رزومه‌های بعدی روی همین دستگاه می‌ماند.", color=MUTED, size=12),
        recommendation_card,
        tabs,
    ], expand=True, spacing=10))
    return root
