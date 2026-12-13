#!/bin/bash
# Package the native build and its matching programmer on a macOS build host.
set -euo pipefail

[ "$(uname -s)" = Darwin ] || { printf '%s\n' 'A macOS host is required to build and validate this disk image.' >&2; exit 1; }
if [ "$#" -ne 4 ]; then
  printf '%s\n' 'Usage: package_macos.sh PRUSASLICER_BUILD PRUSASLICER_SOURCE PYTHON_RUNTIME OUTPUT_DIR' >&2
  exit 2
fi
recipe="$(cd "$(dirname "$0")" && pwd -P)"
build="$(cd "$1" && pwd -P)"
src="$(cd "$2" && pwd -P)"
python="$(cd "$3" && pwd -P)"
mkdir -p "$4"
output="$(cd "$4" && pwd -P)"
arch="$(uname -m)"
dmg="$output/VERTEX-SLICER-2.9.8.6-macOS-$arch.dmg"
[ ! -e "$dmg" ] || { printf '%s\n' 'Output already exists.' >&2; exit 1; }

stage="$(mktemp -d "$output/.vertex-macos.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
app="$stage/VERTEX SLICER.app"
bin="$app/Contents/MacOS"
resources="$app/Contents/Resources"
mkdir -p "$bin" "$resources"
install -m 755 "$build/src/PrusaSlicer" "$bin/PrusaSlicer"
ditto "$src/resources" "$resources"
cp "$src/LICENSE" "$resources/AGPL-3.0.txt"
icon="$stage/VERTEX.iconset"
mkdir "$icon"
for size in 16 32 128 256 512; do
    sips -z "$size" "$size" "$resources/icons/PrusaSlicer.png" --out "$icon/icon_${size}x${size}.png" >/dev/null
    double=$((size*2))
    sips -z "$double" "$double" "$resources/icons/PrusaSlicer.png" --out "$icon/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$icon" -o "$resources/VertexSlicer.icns"
"$python/bin/python3" - "$build/src/Info.plist" "$app/Contents/Info.plist" <<'PY'
import plistlib
from pathlib import Path
import sys
with open(sys.argv[1], 'rb') as original:
    data = plistlib.load(original)
data.update(CFBundleExecutable='PrusaSlicer', CFBundleName='VERTEX SLICER',
            CFBundleDisplayName='VERTEX SLICER', CFBundleIconFile='VertexSlicer.icns',
            CFBundleShortVersionString='2.9.8', CFBundleVersion='2.9.8.6',
            CFBundleIdentifier='org.vertex3d.slicer')
for item in data.get('CFBundleDocumentTypes', []):
    item['CFBundleTypeIconFile'] = 'VertexSlicer.icns'
Path(sys.argv[2]).write_bytes(plistlib.dumps(data))
PY
"$python/bin/python3" "$recipe/package_posix.py" "$resources" "$build/bundled_deps/avrdude/avrdude-slic3r" --python "$python"
ln -s ../Resources/vertex-viewer "$bin/vertex-viewer"
runtime="$resources/vertex-runtime"

# Sign bundled executables before sealing the application resources.
while IFS= read -r -d '' candidate; do
    case "$(file -b "$candidate")" in
        Mach-O*) codesign --force --sign - "$candidate" ;;
    esac
done < <(find "$runtime" -type f \( -perm -111 -o -name '*.dylib' -o -name '*.so' \) -print0)
shasum -a 256 "$runtime/avrdude-slic3r" | cut -d ' ' -f1 >"$runtime/programmer.sha256"

plutil -lint "$app/Contents/Info.plist"
"$bin/PrusaSlicer" --help >"$output/macos-slicer-help-$arch.txt"
"$runtime/avrdude-slic3r" -? >"$output/macos-usb-help-$arch.txt" 2>&1
# Test run on the build host with an ad-hoc signature.
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir "$stage/image"
mv "$app" "$stage/image/"
ln -s /Applications "$stage/image/Applications"
hdiutil create -fs HFS+ -volname 'VERTEX SLICER' -srcfolder "$stage/image" -format UDZO "$dmg"
hdiutil verify "$dmg"
