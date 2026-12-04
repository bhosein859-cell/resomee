import flet as ft
from config import PRIMARY

MUTED = ft.Colors.ON_SURFACE_VARIANT


def configure_theme(page):
    page.title = "ResumeForge | رزومه‌ساز آفلاین"
    page.rtl = True
    page.padding = 0
    page.theme_mode = ft.ThemeMode.DARK
    page.fonts = {"Vazirmatn": "fonts/Vazirmatn-Regular.ttf", "VazirmatnBold": "fonts/Vazirmatn-Bold.ttf"}
    page.theme = ft.Theme(color_scheme_seed=PRIMARY, font_family="Vazirmatn")
    page.dark_theme = ft.Theme(color_scheme_seed=PRIMARY, font_family="Vazirmatn")
    page.bgcolor = "#0B1020"


def card(content, padding=22, **kwargs):
    return ft.Container(content=content, padding=padding, border_radius=18,
                        bgcolor=ft.Colors.SURFACE_CONTAINER, **kwargs)


def title(text, size=23):
    return ft.Text(text, size=size, font_family="VazirmatnBold")


def action(text, handler, icon=None, primary=False):
    return ft.Button(text, icon=icon, on_click=handler,
                     bgcolor=PRIMARY if primary else ft.Colors.SURFACE_CONTAINER_HIGH,
                     color="#FFFFFF" if primary else ft.Colors.ON_SURFACE,
                     style=ft.ButtonStyle(padding=16, shape=ft.RoundedRectangleBorder(radius=12)))
