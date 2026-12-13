# Building VERTEX SLICER 2.9.8.6 for macOS

Use a native Apple Silicon or Intel Mac with Xcode and Homebrew. Install
`cmake ninja gettext autoconf automake libtool texinfo` with Homebrew. Add
the bin folders for gettext, autoconf, automake, libtool and texinfo and
the `libexec/gnubin` folder for libtool to PATH.

Extract this ZIP into a folder named `source` under a fresh build directory.
Run the following commands from that build directory.

```bash
export ARCH="$(uname -m)"
export BUILD_JOBS=2
export CMAKE_POLICY_VERSION_MINIMUM=3.5
recipe="$PWD/source/VERTEX/vertex_slicer/stable298"
python3 "$recipe/prepare-macos.py"
bash "$recipe/macos-build.sh" deps
bash "$recipe/macos-build.sh" compile
bash "$recipe/macos-build.sh"
python3 "$recipe/verify-macos.py" "dist/VERTEX-SLICER-2.9.8.6-macOS-$ARCH.dmg"
```

The verification mounts the disk image, verifies its app signature and
architecture, and exercises the bundled profiles, 3D viewer and USB detection with a simulated printer.
