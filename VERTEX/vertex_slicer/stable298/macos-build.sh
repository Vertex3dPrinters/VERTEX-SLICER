#!/bin/bash
set -euo pipefail

recipe="$(cd "$(dirname "$0")" && pwd -P)"
src="$(cd "${VERTEX_SLICER_SOURCE:-$recipe/../../..}" && pwd -P)"
prefix="$PWD/deps-prefix"
build="$PWD/build"
test -f "$src/CMakeLists.txt"
sdk="$(xcrun --sdk macosx --show-sdk-path)"
export MACOSX_DEPLOYMENT_TARGET=13.0
test "$(uname -m)" = "$ARCH"

if [ "${1:-build}" = deps ]; then
    if [ -f "$prefix/.vertex-deps-complete" ]; then
        exit 0
    fi
    cmake -S "$src/deps" -B deps-build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES="$ARCH" \
        -DCMAKE_OSX_SYSROOT="$sdk" -DCMAKE_OSX_DEPLOYMENT_TARGET="$MACOSX_DEPLOYMENT_TARGET" \
        -DPrusaSlicer_deps_DEP_INSTALL_PREFIX="$prefix" \
        -DDEP_DEBUG=OFF -DDEP_MAX_THREADS="$BUILD_JOBS"
    cmake --build deps-build --parallel 2
    touch "$prefix/.vertex-deps-complete"
    rm -rf -- "$PWD/deps-build"
    exit 0
fi

test -f "$prefix/.vertex-deps-complete"

if [ "${1:-build}" = compile ]; then
    cmake -S "$src" -B "$build" -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES="$ARCH" \
        -DCMAKE_OSX_SYSROOT="$sdk" -DCMAKE_OSX_DEPLOYMENT_TARGET="$MACOSX_DEPLOYMENT_TARGET" \
        -DCMAKE_PREFIX_PATH="$prefix" -DSLIC3R_STATIC=ON -DSLIC3R_BUILD_TESTS=OFF \
        -DSLIC3R_PCH=ON -DSLIC3R_DESKTOP_INTEGRATION=OFF
    cmake --build "$build" --parallel "$BUILD_JOBS" \
        --target PrusaSlicer avrdude-slic3r gettext_po_to_mo
    exit 0
fi
test -x "$build/src/PrusaSlicer"
test -x "$build/bundled_deps/avrdude/avrdude-slic3r"

case "$ARCH" in
    arm64)
        python_arch=aarch64
        python_sha=137a78fae17e63f1e099bb4efb721bcdd71325ad56bb2d548611a641e794f26f
        ;;
    x86_64)
        python_arch=x86_64
        python_sha=12948b9d71fc1e7818bb5087dd17a0a04fd8e293eab2d9a6603ad97c557c1430
        ;;
    *) exit 1 ;;
esac
url="https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.13.18%2B20261211-$python_arch-apple-darwin-install_only.tar.gz"
curl -fLSs --retry 3 "$url" -o python.tar.gz
echo "$python_sha  python.tar.gz" | shasum -a 256 -c
mkdir python-dist
tar -xzf python.tar.gz -C python-dist

bash "$recipe/package_macos.sh" "$build" "$src" "$PWD/python-dist/python" "$PWD/dist"
