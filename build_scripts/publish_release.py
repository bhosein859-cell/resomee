"""Publish release artifacts on push or workflow_dispatch; handles concurrent platform uploads."""
import os
from pathlib import Path
import subprocess
import sys
import time


def gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check)


if __name__ == "__main__":
    ref = os.environ["GITHUB_REF"]
    sha = os.environ["GITHUB_SHA"]
    tag = ref.removeprefix("refs/tags/") if ref.startswith("refs/tags/") else "build-" + sha[:12]
    notes = (
        "نسخه‌های آفلاین ویندوز و اندروید ResumeForge (سازنده: حسین بختیاری):\n"
        "- **اندروید (`ResumeForge-android.apk`)**: فایل APK را دانلود و روی اندروید ۷.۰ به بالا نصب کنید.\n"
        "- **ویندوز (`ResumeForge-windows-x64.zip`)**: ابتدا کل فایل ZIP را استخراج (Extract) کنید و سپس `ResumeForge.exe` را اجرا نمایید.\n\n"
        "Offline builds (Created by Hossein Bakhtiari). Windows: extract the full ZIP before running ResumeForge.exe. "
        "Android: install ResumeForge-android.apk (Android 7.0+ / API 24+)."
    )
    args = ["release", "create", tag, "--target", sha, "--title", "ResumeForge " + tag, "--notes", notes]
    if not ref.startswith("refs/tags/"):
        args += ["--prerelease", "--latest=false"]
    if gh("release", "view", tag, check=False).returncode:
        if gh(*args, check=False).returncode:
            time.sleep(3)
            gh("release", "view", tag)  # If creation raced, verify the winner exists.
    files = [str(p) for p in Path(sys.argv[1]).glob("*") if p.is_file()]
    if not files:
        raise SystemExit("No artifacts to release")
    gh("release", "upload", tag, *files, "--clobber")
