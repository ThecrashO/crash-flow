#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"
python="${PYTHON:-python3}"
build_dir="${CRASHFLOW_BUILD_DIR:-build/macos}"
mkdir -p "$build_dir"
build_dir="$(cd "$build_dir" && pwd)"
dist_dir="$build_dir/dist"

version="$("$python" - "$build_dir/icon.png" <<'PY'
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

with TemporaryDirectory() as directory, patch.object(Path, "home", return_value=Path(directory)):
    import crash_flow

    crash_flow.make_icon(crash_flow.STATE_COLORS["idle"], 512).save(sys.argv[1])
    print(crash_flow.APP_VERSION)
PY
)"

# Some Python distributions load a TLS rejection list alongside ssl.py.
# Keep that policy available when PyInstaller freezes the standard library.
tls_policy="$("$python" -c 'from pathlib import Path; import ssl; print(Path(ssl.__file__).with_name("codex-rejected-cas.pem"))')"
set -- --noconfirm --windowed --name CrashFlow --icon "$build_dir/icon.png" \
    --osx-bundle-identifier com.thecrasho.myanmarflow \
    --hidden-import pystray._darwin --exclude-module platform_win \
    --distpath "$dist_dir" --workpath "$build_dir/work" --specpath "$build_dir"
if [ -f "$tls_policy" ]; then
    set -- "$@" --add-data "$tls_policy:."
fi
"$python" -m PyInstaller "$@" crash_flow.py

app="$dist_dir/CrashFlow.app"
plist="$app/Contents/Info.plist"
set_key() {
    /usr/libexec/PlistBuddy -c "Set :$1 $3" "$plist" 2>/dev/null ||
        /usr/libexec/PlistBuddy -c "Add :$1 $2 $3" "$plist"
}
set_key CFBundleShortVersionString string "$version"
set_key CFBundleDisplayName string "'Crash Flow'"
set_key LSUIElement bool true
set_key NSMicrophoneUsageDescription string "'Crash Flow listens while you hold the hotkey and turns your speech into text.'"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
