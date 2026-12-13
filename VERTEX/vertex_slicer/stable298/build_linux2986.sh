#!/bin/bash
set -euo pipefail

recipe="$(cd "$(dirname "$0")" && pwd -P)"
src="$(cd "${VERTEX_SLICER_SOURCE:-$recipe/../../..}" && pwd -P)"
root="${VERTEX_SLICER_BUILD_ROOT:-/build/linux2986}"
test -f "$src/CMakeLists.txt"
build="$root/build"
pkg="$root/package"
prefix="$pkg/opt/vertex-slicer"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends libglew-dev libblosc-dev libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev zlib1g-dev libz3-dev libhidapi-dev libjpeg-dev libcgal-dev

mkdir -p "$root"
cmake -S "$src/deps" -B "$root/deps" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DPrusaSlicer_deps_DEP_INSTALL_PREFIX="$root/deps-prefix" \
  -DPrusaSlicer_deps_SELECT_ALL=OFF -DPrusaSlicer_deps_SELECT_heatshrink=ON \
  -DPrusaSlicer_deps_SELECT_LibBGCode=ON -DPrusaSlicer_deps_SELECT_NanoSVG=ON
cmake --build "$root/deps" --parallel 3
# Use distro wxGTK with WebKit and the packaged libraries on the target Ubuntu release.
cmake -S "$src" -B "$build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/vertex-slicer \
  -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DSLIC3R_GTK=3 \
  -DVERTEX_UBUNTU_PACKAGING=ON -DVERTEX_UBUNTU_DEPS_INCLUDE="$root/deps-prefix/include" \
  -DCMAKE_PREFIX_PATH="$root/deps-prefix" -DOPENVDB_FIND_MODULE_PATH=/usr/lib/x86_64-linux-gnu/cmake/OpenVDB -DSLIC3R_STATIC=OFF -DSLIC3R_BUILD_TESTS=OFF -DSLIC3R_PCH=ON \
  -DSLIC3R_DESKTOP_INTEGRATION=OFF -DSLIC3R_FHS=OFF
cmake --build "$build" --parallel "${BUILD_JOBS:-4}" --target PrusaSlicer OCCTWrapper avrdude-slic3r gettext_po_to_mo
DESTDIR="$pkg" cmake --install "$build"
install -m755 "$build/bundled_deps/avrdude/avrdude-slic3r" "$prefix/bin/avrdude-slic3r"
"$prefix/bin/prusa-slicer" --help >"$root/slicer-help.txt"
"$prefix/bin/avrdude-slic3r" -? >"$root/programmer-help.txt" 2>&1

VERTEX_SLICER_SOURCE="$src" VERTEX_SLICER_BUILD_ROOT="$root" bash "$recipe/package_linux2986.sh"
