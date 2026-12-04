#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pip install -r requirements.txt
# Set FLET_ANDROID_SIGNING_* variables for a stable production signing key.
# Without a keystore Flet produces a test/debug-signed release-mode APK.
flet build apk --python-version 3.13 --yes "$@"
echo "Output: build/apk (check signing before distribution)"
