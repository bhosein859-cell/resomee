"""Offline catalogue of ready-to-copy, privacy-conscious resume prompts."""

import flet as ft
from logic.resume_guides import OUTPUT_FORMATS, compose_prompt, guides
from ui.theme import action, card, title, MUTED


def build_guides_page(app):
    def format_changed(e):
        app.guides_format = e.control.value
        app.content.content = build_guides_page(app)
        app.page.update()

    format_picker = ft.Dropdown(
        label="قالب متنی برای دستور کپی‌شده",
        value=getattr(app, "guides_format", "markdown"),
        options=[ft.DropdownOption(key=key, text=value[0]) for key, value in OUTPUT_FORMATS.items()],
        on_select=format_changed,
    )

    async def copy_prompt(guide_id):
        await ft.Clipboard().set(compose_prompt(guide_id, app.guides_format))
        app.notify("دستورالعمل کپی شد؛ برای حفظ حریم خصوصی، اطلاعات شخصی را پیش از ارسال به ابزار بیرونی حذف کنید.")

    def show_prompt(guide):
        prompt = compose_prompt(guide["id"], app.guides_format)

        async def copy_from_dialog(e):
            await ft.Clipboard().set(prompt)
            app.page.pop_dialog()
            app.notify("دستورالعمل کپی شد؛ پیش از استفاده در ابزار بیرونی اطلاعات شخصی را بازبینی کنید.")

        app.page.show_dialog(ft.AlertDialog(
            modal=True,
            title=title(guide["title"], 17),
            content=ft.Container(
                content=ft.Column([
                    ft.Text(guide["description"], size=12, color=MUTED),
                    ft.Text(prompt, selectable=True, text_align=ft.TextAlign.RIGHT),
                ], spacing=12, scroll=ft.ScrollMode.AUTO, height=340),
            ),
            actions=[
                ft.TextButton("بستن", on_click=lambda e: app.page.pop_dialog()),
                ft.Button("کپی دستورالعمل", on_click=copy_from_dialog,
                          bgcolor="#3B82F6", color="#FFFFFF"),
            ],
        ))

    def copy_button_handler(guide_id):
        async def handler(e):
            await copy_prompt(guide_id)
        return handler

    guide_cards = []
    for guide in guides():
        guide_cards.append(card(ft.Column([
            ft.Row([
                ft.Icon(ft.Icons.TIPS_AND_UPDATES_OUTLINED, color="#60A5FA"),
                ft.Text(guide["title"], size=15, font_family="VazirmatnBold", expand=True),
            ], spacing=8),
            ft.Text(guide["description"], size=12, color=MUTED),
            ft.Row([
                action("نمایش دستور", lambda e, item=guide: show_prompt(item), ft.Icons.VISIBILITY_OUTLINED),
                action("کپی دستور", copy_button_handler(guide["id"]), ft.Icons.CONTENT_COPY_OUTLINED, True),
            ], wrap=True, spacing=8),
        ], spacing=12), padding=18, col={"xs": 12, "md": 6, "lg": 4}))

    return ft.ListView(expand=True, padding=ft.Padding(24, 12, 24, 32), spacing=18, controls=[
        ft.Row([
            title("راهنماهای آمادهٔ رزومه", 23),
            action("بازگشت", lambda e: app.return_from_guides(), ft.Icons.ARROW_BACK_OUTLINED),
        ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN, wrap=True),
        ft.Text("۱۲ دستور آماده برای انتخاب ساختار و لحن رزومه، با امکان کپی برای استفاده در ابزار دلخواه.",
                size=13, color=MUTED),
        card(ft.Row([
            ft.Icon(ft.Icons.SHIELD_OUTLINED, color="#F59E0B", size=24),
            ft.Column([
                ft.Text("این برنامه هوش مصنوعی یا اتصال اینترنتی برای بازنویسی متن ندارد.",
                        font_family="VazirmatnBold"),
                ft.Text("این‌ها فقط دستورهای عمومی‌اند؛ ResumeForge هیچ اطلاعاتی را به بیرون نمی‌فرستد. اگر دستور را در یک ابزار خارجی به کار می‌برید، رزومه را جداگانه و فقط پس از حذف/ناشناس‌سازی اطلاعات شخصی ارسال کنید. عدد، دستاورد یا مهارت تأییدنشده در راهنماها ساخته نمی‌شود.",
                        size=12, color=MUTED),
            ], expand=True, spacing=6),
        ], vertical_alignment=ft.CrossAxisAlignment.START, spacing=12), padding=18),
        format_picker,
        ft.Text("قالب پاسخِ انتخاب‌شده به انتهای دستور اضافه می‌شود:", size=12, color=MUTED),
        ft.ResponsiveRow(guide_cards, spacing=14, run_spacing=14),
    ])
