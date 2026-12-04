"""Native offline entry point. `python src/main.py` or `flet run src/main.py`."""
from pathlib import Path
import os
import flet as ft

from config import ASSETS_DIR, default_data_dir
from database import Database
from ui.theme import configure_theme


async def main(page: ft.Page):
    configure_theme(page)
    # Packaged Android uses an app-private writable directory, never Downloads.
    if os.getenv("RESUMEFORGE_DATA_DIR"):
        directory = Path(os.environ["RESUMEFORGE_DATA_DIR"])
    elif page.platform == ft.PagePlatform.ANDROID and not page.web:
        directory = Path(await ft.StoragePaths().get_application_support_directory())
    else:
        directory = default_data_dir()
    db = Database(directory / "resume.db")
    from ui.app import ResumeForgeApp
    app = ResumeForgeApp(page, db)
    app.show_welcome()


if __name__ == "__main__":
    # The web mode is for local development only, not the offline deliverable.
    web = os.getenv("RESUMEFORGE_WEB") == "1"
    ft.run(main, assets_dir=str(ASSETS_DIR), no_cdn=True,
           view=ft.AppView.WEB_BROWSER if web else ft.AppView.FLET_APP,
           host=os.getenv("FLET_SERVER_IP", "127.0.0.1"),
           port=int(os.getenv("FLET_SERVER_PORT", "0")))
