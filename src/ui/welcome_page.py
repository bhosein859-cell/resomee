import flet as ft
from config import CREATOR_NAME, VERSION
from ui.theme import action, card, MUTED


def _feature_badge(icon, text):
    return ft.Container(
        padding=ft.Padding(12, 8, 12, 8),
        border_radius=12,
        bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
        content=ft.Row(
            [
                ft.Icon(icon, size=18, color="#60A5FA"),
                ft.Text(text, size=12),
            ],
            tight=True,
            spacing=6,
        ),
    )


def build_welcome(app):
    welcome_card = card(
        ft.Column(
            [
                ft.Container(
                    width=80,
                    height=80,
                    border_radius=24,
                    bgcolor="#1E3A8A",
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(
                        ft.Icons.WORKSPACE_PREMIUM_OUTLINED,
                        size=42,
                        color="#60A5FA",
                    ),
                ),
                ft.Text(
                    "خوش آمدید",
                    size=14,
                    color="#60A5FA",
                    font_family="VazirmatnBold",
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "به رزومه‌ساز آفلاین ResumeForge خوش آمدید",
                    size=25,
                    font_family="VazirmatnBold",
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Text(
                    "ساخت رزومهٔ فارسی با ذخیره‌سازی روی همین دستگاه؛ برنامه برای ساخت و ویرایش به اینترنت نیاز ندارد.",
                    size=14,
                    color=MUTED,
                    text_align=ft.TextAlign.CENTER,
                ),
                ft.Container(
                    padding=ft.Padding(20, 16, 20, 16),
                    border_radius=16,
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                    border=ft.Border.all(1.5, "#3B82F6"),
                    content=ft.Column(
                        [
                            ft.Row(
                                [
                                    ft.Icon(ft.Icons.VERIFIED_OUTLINED, size=22, color="#60A5FA"),
                                    ft.Text(
                                        f"سازندهٔ این برنامه: {CREATOR_NAME}",
                                        size=18,
                                        font_family="VazirmatnBold",
                                        color="#60A5FA",
                                        text_align=ft.TextAlign.CENTER,
                                    ),
                                ],
                                alignment=ft.MainAxisAlignment.CENTER,
                                spacing=8,
                                wrap=True,
                            ),
                            ft.Text(
                                f"طراحی و توسعه توسط {CREATOR_NAME}  ·  نسخه {VERSION}",
                                size=12,
                                color=MUTED,
                                text_align=ft.TextAlign.CENTER,
                            ),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=6,
                    ),
                ),
                ft.Row(
                    [
                        _feature_badge(ft.Icons.OFFLINE_BOLT_OUTLINED, "بدون نیاز به اینترنت"),
                        _feature_badge(ft.Icons.PICTURE_AS_PDF_OUTLINED, "خروجی PDF و HTML فارسی"),
                        _feature_badge(ft.Icons.PHONE_ANDROID_OUTLINED, "اطلاعات روی همین دستگاه"),
                    ],
                    alignment=ft.MainAxisAlignment.CENTER,
                    wrap=True,
                    spacing=10,
                    run_spacing=10,
                ),
                ft.Container(
                    padding=ft.Padding(16, 12, 16, 12),
                    border_radius=12,
                    bgcolor=ft.Colors.SURFACE_CONTAINER_HIGH,
                    content=ft.Row(
                        [
                            ft.Icon(ft.Icons.INFO_OUTLINE, color="#F59E0B", size=22),
                            ft.Text(
                                "نکتهٔ حریم خصوصی: پایگاه‌دادهٔ این نسخه رمزگذاری نشده است. از قفل دستگاه استفاده کنید؛ برای پشتیبان‌گیری یا انتقال، خروجی JSON بگیرید و آن را امن نگه دارید.",
                                size=12,
                                color=MUTED,
                                expand=True,
                            ),
                        ],
                        vertical_alignment=ft.CrossAxisAlignment.START,
                        spacing=10,
                    ),
                ),
                ft.Container(
                    padding=ft.Padding(0, 6, 0, 0),
                    content=action(
                        "ورود به برنامه",
                        lambda e: app.show_home(),
                        ft.Icons.ROCKET_LAUNCH_OUTLINED,
                        primary=True,
                    ),
                ),
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=18,
        ),
        padding=28,
        col={"xs": 12, "md": 9, "lg": 7},
    )

    return ft.ListView(
        expand=True,
        padding=ft.Padding(20, 24, 20, 32),
        controls=[
            ft.ResponsiveRow(
                [welcome_card],
                alignment=ft.MainAxisAlignment.CENTER,
            )
        ],
    )
