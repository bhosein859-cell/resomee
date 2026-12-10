from pathlib import Path
import os
import sys

APP_NAME = "ResumeForge"
CREATOR_NAME = "حسین بختیاری"
VERSION = "1.1.0"
PRIMARY = "#3B82F6"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
MAX_BACKUP_BYTES = 8 * 1024 * 1024
MAX_PHOTO_BYTES = 2 * 1024 * 1024


def default_data_dir():
    if os.getenv("RESUMEFORGE_DATA_DIR"):
        return Path(os.environ["RESUMEFORGE_DATA_DIR"])
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData/Local")) / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support" / APP_NAME
    return Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share")) / "resumeforge"
