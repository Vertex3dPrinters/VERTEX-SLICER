#!/bin/bash
set -euo pipefail

recipe="$(cd "$(dirname "$0")" && pwd -P)"
src="$(cd "${VERTEX_SLICER_SOURCE:-$recipe/../../..}" && pwd -P)"
root="${VERTEX_SLICER_BUILD_ROOT:-/build/linux2986}"
pkg="$root/package"
prefix="$pkg/opt/vertex-slicer"
bin="$prefix/bin"
mkdir -p "$pkg/DEBIAN" "$pkg/usr/bin" "$pkg/usr/share/applications" "$pkg/usr/share/icons/hicolor/192x192/apps"
# With SLIC3R_FHS disabled the packaged native binary looks up its own resources.
[ -d "$prefix/resources/profiles/Vertex" ]
[ -x "$bin/prusa-slicer" ]
if [ -d "$bin/vertex-runtime" ]; then mv -- "$bin/vertex-runtime" "$(mktemp -d "$root/previous-runtime.XXXXXXXX")"; fi
python3 "$recipe/package_posix.py" "$bin" "$root/build/bundled_deps/avrdude/avrdude-slic3r"
rm -f -- "$bin/avrdude-slic3r"
install -m 644 "$prefix/resources/icons/PrusaSlicer_192px.png" "$pkg/usr/share/icons/hicolor/192x192/apps/org.vertex3d.slicer.png"
cat > "$pkg/usr/bin/vertex-slicer" <<'SH'
#!/bin/sh
exec /opt/vertex-slicer/bin/prusa-slicer "$@"
SH
chmod 755 "$pkg/usr/bin/vertex-slicer"
cat > "$pkg/usr/share/applications/org.vertex3d.slicer.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=VERTEX SLICER
Comment=Prepare prints for VERTEX L and XL
Exec=vertex-slicer %F
Icon=org.vertex3d.slicer
Terminal=false
Categories=Graphics;3DGraphics;Engineering;
DESKTOP
desktop-file-validate "$pkg/usr/share/applications/org.vertex3d.slicer.desktop"
mkdir -p "$root/debian"
cat > "$root/debian/control" <<'DEBIAN'
Source: vertex-slicer
Section: graphics
Priority: optional
Maintainer: VERTEX 3D PRINTERS
Standards-Version: 4.6.2

Package: vertex-slicer
Architecture: any
Description: Slicer and USB viewer for VERTEX printers
DEBIAN
cd "$root"
link_deps="$(dpkg-shlibdeps -O -e"$bin/prusa-slicer" -e"$bin/OCCTWrapper.so" -e"$bin/vertex-runtime/avrdude-slic3r" | sed -n 's/^shlibs:Depends=//p')"
[ -n "$link_deps" ]
cat > "$pkg/DEBIAN/control" <<DEBIAN
Package: vertex-slicer
Version: 2.9.8.6
Architecture: amd64
Maintainer: VERTEX 3D PRINTERS
Section: graphics
Priority: optional
Depends: python3, ca-certificates, $link_deps
Description: VERTEX SLICER for VERTEX L and XL
 Native slicer with the VERTEX profile catalog, the live viewer and USB firmware updates.
DEBIAN
install -Dm644 "$src/LICENSE" "$pkg/usr/share/doc/vertex-slicer/copyright"
out_dir="${VERTEX_SLICER_OUTPUT_DIR:-/work}"
mkdir -p "$out_dir"
output="$out_dir/VERTEX-SLICER-2.9.8.6-Ubuntu-24.04-amd64.deb"
[ ! -e "$output" ]
dpkg-deb --root-owner-group --build "$pkg" "$output"
dpkg-deb --info "$output"

VERTEX_SLICER_SOURCE="$src" VERTEX_SLICER_BUILD_ROOT="$root" bash "$recipe/validate_linux2986.sh" "$output"
