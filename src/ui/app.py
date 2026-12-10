"""UI controller; native pickers use bytes to work with Android scoped storage."""
from pathlib import Path
import asyncio
import logging
import re
import flet as ft
from config import CREATOR_NAME, MAX_BACKUP_BYTES, VERSION
from logic.resume_engine import blank_resume, sample_resume, import_json, export_json
from logic.workshop_content import LESSON_IDS
from logic.html_generator import html_bytes
from logic.pdf_generator import pdf_bytes
from logic.docx_generator import docx_bytes
from ui.theme import title, MUTED
from ui.welcome_page import build_welcome
from ui.home_page import build_home
from ui.editor_page import EditorPage
from ui.preview_page import build_preview
from ui.workshop_page import build_workshop

log = logging.getLogger(__name__)


class ResumeForgeApp:
    def __init__(self, page, db):
        self.page, self.db = page, db
        self.editor = None
        self.dirty = False
        self.busy = False
        self._autosave_task = None
        self.mode = "home"
        self.home_query = ""
        self.workshop_language = "fa"
        self.workshop_focus = None
        self.workshop_selected_index = 0
        self.workshop_return_mode = "home"
        self.workshop_tabs = None
        self.content = ft.Container(expand=True)
        self.theme_button = ft.IconButton(ft.Icons.LIGHT_MODE_OUTLINED, on_click=self.toggle_theme, tooltip="تم روشن / تیره")
        self.page.add(ft.SafeArea(expand=True, content=ft.Column([
            ft.Container(padding=ft.Padding(22, 14, 22, 14), content=ft.Row([
                ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, color="#60A5FA", size=28),
                ft.Column([ft.Text("ResumeForge", size=21, font_family="VazirmatnBold"),
                           ft.Text("محلی • رایگان • متن‌باز", size=10, color=MUTED)], spacing=0, expand=True),
                ft.IconButton(ft.Icons.HOME_OUTLINED, on_click=lambda e: self.go_home(), tooltip="خانه"),
                ft.IconButton(ft.Icons.INFO_OUTLINE, on_click=lambda e: self.go_welcome(), tooltip="خوش‌آمدگویی و دربارهٔ سازنده"),
                self.theme_button,
            ])), self.content,
            ft.Container(padding=ft.Padding(24, 8, 24, 8), content=ft.Text(f"نسخه {VERSION}  ·  سازنده: {CREATOR_NAME}  ·  داده‌های شما نزد شما می‌مانند", size=10, color=MUTED)),
        ], expand=True, spacing=0)))

    def notify(self, message, error=False):
        self.page.show_dialog(ft.SnackBar(ft.Text(message), bgcolor="#9F1239" if error else "#14532D"))

    def mark_dirty(self, e=None):
        self.dirty = True
        if self.editor:
            self.editor.status.value = "در حال ذخیرهٔ خودکار تغییرات…"
        self.page.update()
        # Flet event callbacks run on the app loop; debounce rapid keystrokes.
        # In synchronous controller tests there may be no event loop, so the
        # explicit Save button remains a deterministic fallback.
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        if self._autosave_task and not self._autosave_task.done():
            self._autosave_task.cancel()
        self._autosave_task = loop.create_task(self._autosave_after_delay())

    async def _autosave_after_delay(self):
        try:
            await asyncio.sleep(0.8)
            if self.dirty and self.editor and self.mode in ("editor", "preview"):
                self.save(quiet=True)
        except asyncio.CancelledError:
            return

    def toggle_theme(self, e):
        dark = self.page.theme_mode != ft.ThemeMode.DARK
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.page.bgcolor = "#0B1020" if dark else "#F1F5F9"
        self.theme_button.icon = ft.Icons.LIGHT_MODE_OUTLINED if dark else ft.Icons.DARK_MODE_OUTLINED
        self.page.update()

    def show_welcome(self):
        self.editor = None
        self.dirty = False
        self.mode = "welcome"
        self.page.floating_action_button = None
        self.content.content = build_welcome(self)
        self.page.update()

    def go_welcome(self):
        if self.dirty:
            self.confirm("تغییرات ذخیره نشده‌اند", "با خروج از ویرایش، تغییرات ذخیره‌نشده از بین می‌روند. ادامه می‌دهید؟", self.show_welcome)
        else:
            self.show_welcome()

    def show_home(self):
        self.editor = None
        self.dirty = False
        self.mode = "home"
        self.page.floating_action_button = None
        self.content.content = build_home(self)
        self.page.update()

    def go_home(self):
        if self.dirty:
            self.confirm("تغییرات ذخیره نشده‌اند", "با خروج از ویرایش، تغییرات ذخیره‌نشده از بین می‌روند. ادامه می‌دهید؟", self.show_home)
        else:
            self.show_home()

    def show_workshop(self, lesson_id=None):
        if self.mode != "workshop":
            self.workshop_return_mode = "editor" if self.mode == "editor" else "home"
        self.workshop_focus = lesson_id
        self.workshop_selected_index = (LESSON_IDS.index(lesson_id) if lesson_id in LESSON_IDS
                                        else getattr(self, "workshop_selected_index", 0))
        self.mode = "workshop"
        self.page.floating_action_button = None
        self.content.content = build_workshop(self, lesson_id)
        self.page.update()

    def return_from_workshop(self):
        if self.workshop_return_mode == "editor" and self.editor:
            self.return_to_editor()
        else:
            self.show_home()

    def apply_workshop_example(self, example):
        """Create/open an editor, apply an offline example, and focus its target tab."""
        if not self.editor:
            self.new_resume()
        target = example.get("target")
        value = example.get("value", "")
        tab_index = 0
        if target == "summary":
            self.editor.personal["summary"].value = value
            tab_index = 0
        elif target == "experience":
            self.editor.add_record("experience", example.get("record", {}), dirty=False)
            tab_index = 2
        elif target == "skills":
            current = self.editor.skills_field.value or ""
            self.editor.skills_field.value = current + (("\n" if current else "") + value if value else "")
            tab_index = 3
        else:
            self.notify("نمونه به فیلد قابل اعمال متصل نیست؛ از راهنمای درس استفاده کنید.", True)
            return
        self.editor.tabs.selected_index = tab_index
        self.mark_dirty()
        self.return_to_editor()
        self.editor.tabs.selected_index = tab_index
        self.page.update()
        self.notify("الگوی نمونه وارد شد؛ عبارت‌های داخل [کروشه] را با تجربهٔ واقعی خودتان جایگزین کنید.")

    def confirm(self, heading, message, callback):
        def yes(e):
            self.page.pop_dialog()
            callback()
        self.page.show_dialog(ft.AlertDialog(modal=True, title=title(heading, 18),
            content=ft.Text(message), actions=[ft.TextButton("انصراف", on_click=lambda e: self.page.pop_dialog()),
                                              ft.TextButton("تأیید", on_click=yes)]))

    def duplicate_resume(self, rid):
        try:
            copy_doc = self.db.duplicate(rid)
            self.edit(copy_doc)
            self.notify("رزومه تکثیر شد؛ می‌توانید مستقل ویرایشش کنید.")
        except Exception:
            log.exception("Duplicate failed")
            self.notify("تکثیر رزومه انجام نشد.", True)

    def confirm_delete(self, rid):
        def delete():
            try:
                self.db.delete(rid)
                self.show_home()
                self.notify("رزومه حذف شد.")
            except Exception:
                log.exception("Delete failed")
                self.notify("حذف انجام نشد؛ دسترسی به پایگاه داده را بررسی کنید.", True)
        self.confirm("حذف دائمی رزومه؟", "این عملیات قابل بازگشت نیست. ابتدا از رزومه پشتیبان بگیرید.", delete)

    def new_resume(self):
        self.edit(blank_resume())

    def new_sample(self):
        self.edit(sample_resume())
        self.mark_dirty()

    def open_resume(self, rid):
        try:
            self.edit(self.db.get(rid))
        except Exception:
            log.exception("Load failed")
            self.notify("باز کردن رزومه ناموفق بود.", True)

    def edit(self, doc):
        self.dirty = False
        self.editor = EditorPage(self, doc)
        self.return_to_editor()

    def return_to_editor(self):
        self.mode = "editor"
        self.content.content = self.editor.control
        self.page.floating_action_button = ft.FloatingActionButton(content=ft.Text("ذخیره"), icon=ft.Icons.SAVE_OUTLINED,
                                                                  bgcolor="#3B82F6", foreground_color="#FFFFFF", on_click=self.save)
        self.page.update()

    def save(self, e=None, quiet=False):
        if not quiet and self._autosave_task:
            try:
                current = asyncio.current_task()
            except RuntimeError:
                current = None
            if self._autosave_task is not current:
                self._autosave_task.cancel()
        if not self.editor:
            return False
        try:
            doc = self.editor.collect()
            self.editor.document = self.db.save(doc)
            self.dirty = False
            self.editor.status.value = "همهٔ تغییرات به‌طور خودکار و محلی ذخیره شد."
            self.page.update()
            if not quiet:
                self.notify("رزومه ذخیره شد.")
            return True
        except ValueError as exc:
            if self.editor:
                self.editor.status.value = "برای ذخیره، خطاهای فرم را اصلاح کنید."
            self.page.update()
            if not quiet:
                self.notify(str(exc), True)
            return False
        except Exception:
            log.exception("Save failed")
            if self.editor:
                self.editor.status.value = "ذخیرهٔ خودکار ناموفق بود؛ فضای آزاد و دسترسی پوشه را بررسی کنید."
            self.page.update()
            if not quiet:
                self.notify("ذخیره انجام نشد؛ فضای آزاد و دسترسی پوشهٔ داده را بررسی کنید.", True)
            return False

    def show_preview(self):
        try:
            doc = self.editor.collect()
            self.content.content = build_preview(self, doc)
            self.mode = "preview"
            self.page.floating_action_button = None
            self.page.update()
        except ValueError as exc:
            self.page.update()
            self.notify(str(exc), True)

    @staticmethod
    def export_filename(doc, kind):
        """Portable default: Name-JobTitle-Resume.ext, without path characters."""
        person = doc.get("personal", {})
        parts = [person.get("full_name", ""), person.get("headline", ""), "Resume"]
        clean = []
        for part in parts:
            part = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", " ", str(part))
            part = re.sub(r"\s+", "-", part.strip())[:48].strip("-._")
            if part and part not in clean:
                clean.append(part)
        return "-".join(clean or ["ResumeForge"]) + "." + kind

    async def export(self, kind, doc):
        if self.busy:
            return
        self.busy = True
        try:
            producers = {"pdf": pdf_bytes, "docx": docx_bytes, "html": html_bytes, "json": export_json}
            payload = await asyncio.to_thread(producers[kind], doc)
            # Native system save dialog works offline. Android SAF needs src_bytes;
            # its returned location may be a content URI, not a Python file path.
            downloads = None
            if not self.page.web and self.page.platform != ft.PagePlatform.ANDROID:
                try:
                    downloads = await ft.StoragePaths().get_downloads_directory()
                except Exception:
                    downloads = str(Path.home() / "Downloads")
            result = await ft.FilePicker().save_file(
                file_name=self.export_filename(doc, kind), initial_directory=downloads,
                file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=[kind], src_bytes=payload)
            if result:
                self.notify("فایل صادر شد. برای حفظ نسخهٔ قابل ویرایش، رزومه را نیز ذخیره کنید.")
        except Exception:
            log.exception("Export failed")
            self.notify("خروجی ذخیره نشد؛ پوشهٔ دیگری انتخاب و فضای آزاد دستگاه را بررسی کنید.", True)
        finally:
            self.busy = False

    async def import_backup(self, e):
        try:
            files = await ft.FilePicker().pick_files(allow_multiple=False, with_data=True,
                         file_type=ft.FilePickerFileType.CUSTOM, allowed_extensions=["json"])
            if not files:
                return
            chosen = files[0]
            if chosen.size > MAX_BACKUP_BYTES:
                raise ValueError("حجم فایل بیشتر از ۸ مگابایت است.")
            payload = chosen.bytes
            if payload is None and chosen.path and not self.page.web:
                with Path(chosen.path).open("rb") as f:
                    payload = f.read(MAX_BACKUP_BYTES + 1)
            doc = import_json(payload)
            saved = self.db.save(doc)
            self.edit(saved)
            self.notify("پشتیبان به‌عنوان یک رزومهٔ جدید بازیابی شد.")
        except ValueError as exc:
            self.notify(str(exc), True)
        except Exception:
            log.exception("Import failed")
            self.notify("فایل خوانده نشد یا پشتیبان نامعتبر است.", True)
