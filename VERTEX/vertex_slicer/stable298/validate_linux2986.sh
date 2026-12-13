#!/bin/bash
set -euo pipefail
bash /recipe/test_linux_gcode2986.sh
dpkg-deb --info /work/VERTEX-SLICER-2.9.8.6-Ubuntu-24.04-amd64.deb
sha256sum /work/VERTEX-SLICER-2.9.8.6-Ubuntu-24.04-amd64.deb
