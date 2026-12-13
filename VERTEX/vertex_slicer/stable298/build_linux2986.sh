#!/bin/bash
set -euo pipefail

root=/build/linux2986
src="$root/PrusaSlicer"
build="$root/build"
pkg="$root/package"
prefix="$pkg/opt/vertex-slicer"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends libglew-dev libblosc-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev zlib1g-dev libz3-dev libhidapi-dev libjpeg-dev libcgal-dev

mkdir -p "$root"
python3 - "$root" <<'PY'
from pathlib import Path
from zipfile import ZipFile
from shutil import copyfile
import sys
root = Path(sys.argv[1])
if not (root/'PrusaSlicer/CMakeLists.txt').exists():
    archive = "/release/VERTEX-SLICER-Source-2.9.8.5.zip"
    with ZipFile(archive) as source:
        source.extractall(root, [n for n in source.namelist() if n.startswith('PrusaSlicer/')])
for file in ('MainFrame.cpp', 'GUI_App.cpp', 'WebViewPanel.cpp'):
    upstream=Path('/native-gui')/file
    dest=root/'PrusaSlicer/src/slic3r/GUI'/file
    if not dest.exists() or upstream.read_bytes()!=dest.read_bytes():
        copyfile(upstream,dest)
config=root/'PrusaSlicer/src/occt_wrapper/CMakeLists.txt'
config.write_text(config.read_text().replace('find_package(OpenCASCADE 7.6.1 REQUIRED)', 'find_package(OpenCASCADE 7.6.3 REQUIRED)'))
config=root/'PrusaSlicer/src/libseqarrange/CMakeLists.txt'
config.write_text(config.read_text().replace('find_package(Z3 REQUIRED)', 'pkg_check_modules(VERTEX_Z3 REQUIRED IMPORTED_TARGET z3)\nadd_library(z3::libz3 ALIAS PkgConfig::VERTEX_Z3)').replace('slic3r_remap_configs("z3::libz3" RelWithDebInfo Release)', ''))
config=root/'PrusaSlicer/src/libslic3r/CMakeLists.txt'
text=config.read_text()
before="target_include_directories(libslic3r_cgal PRIVATE ${CMAKE_CURRENT_BINARY_DIR})"
after="target_include_directories(libslic3r_cgal PRIVATE ${CMAKE_CURRENT_BINARY_DIR} " + str(root/'deps-prefix/include') + ")"
if before in text:
    config.write_text(text.replace(before,after))
PY
cmake -S "$src/deps" -B "$root/deps" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DPrusaSlicer_deps_DEP_INSTALL_PREFIX="$root/deps-prefix" \
  -DPrusaSlicer_deps_SELECT_ALL=OFF -DPrusaSlicer_deps_SELECT_heatshrink=ON \
  -DPrusaSlicer_deps_SELECT_LibBGCode=ON -DPrusaSlicer_deps_SELECT_NanoSVG=ON
cmake --build "$root/deps" --parallel 3
# Use distro wxGTK with WebKit and the packaged libraries on the target Ubuntu release.
cmake -S "$src" -B "$build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/vertex-slicer \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DSLIC3R_GTK=3 \
  -DCMAKE_PREFIX_PATH="$root/deps-prefix" -DOPENVDB_FIND_MODULE_PATH=/usr/lib/x86_64-linux-gnu/cmake/OpenVDB -DSLIC3R_STATIC=OFF -DSLIC3R_BUILD_TESTS=OFF -DSLIC3R_PCH=ON \
  -DSLIC3R_DESKTOP_INTEGRATION=OFF -DSLIC3R_FHS=OFF
cmake --build "$build" --parallel 4 --target PrusaSlicer OCCTWrapper avrdude-slic3r gettext_po_to_mo
DESTDIR="$pkg" cmake --install "$build"
install -m755 "$build/bundled_deps/avrdude/avrdude-slic3r" "$prefix/bin/avrdude-slic3r"
"$prefix/bin/prusa-slicer" --help >"$root/slicer-help.txt"
"$prefix/bin/avrdude-slic3r" -? >"$root/programmer-help.txt" 2>&1

bash /recipe/package_linux2986.sh
