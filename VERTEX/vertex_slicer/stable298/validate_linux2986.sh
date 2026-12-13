#!/bin/bash
set -euo pipefail

recipe="$(cd "$(dirname "$0")" && pwd -P)"
package="$1"
bash "$recipe/test_linux_gcode2986.sh"
dpkg-deb --info "$package"
sha256sum "$package"
