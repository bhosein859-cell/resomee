"""Publish only on push; handles both platforms racing to create the same release."""
import os
from pathlib import Path
import subprocess
import sys


def gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check)


if __name__ == "__main__":
    ref = os.environ["GITHUB_REF"]
    sha = os.environ["GITHUB_SHA"]
    tag = ref.removeprefix("refs/tags/") if ref.startswith("refs/tags/") else "build-" + sha[:12]
    args = ["release", "create", tag, "--target", sha, "--title", "ResumeForge " + tag,
            "--notes", "Offline builds. Windows: extract the full ZIP before running the EXE. Android: use the signed APK. Source and font license are included in the repository."]
    if not ref.startswith("refs/tags/"):
        args += ["--prerelease", "--latest=false"]
    if gh("release", "view", tag, check=False).returncode:
        if gh(*args, check=False).returncode:
            gh("release", "view", tag)  # If creation raced, verify the winner exists.
    files = [str(p) for p in Path(sys.argv[1]).glob("*") if p.is_file()]
    if not files:
        raise SystemExit("No artifacts to release")
    gh("release", "upload", tag, *files, "--clobber")
