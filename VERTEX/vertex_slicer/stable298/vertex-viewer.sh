#!/bin/bash
# Called by the native UI or the distribution's launcher.
set -euo pipefail

bin="$(cd "$(dirname "$0")" && pwd -P)"
bundle="$bin/vertex-runtime"
case "$(uname -s)" in
  Darwin)
    bundle="$bin/../Resources/vertex-runtime"
    config="$HOME/Library/Application Support/VERTEXSlicer"
    state="$HOME/Library/Caches/Vertex3dPrinters/Viewer"
    python="$bundle/python/bin/python3"
    ;;
  Linux)
    config="${XDG_CONFIG_HOME:-$HOME/.config}/VERTEXSlicer"
    state="${XDG_STATE_HOME:-$HOME/.local/state}/vertex-slicer/viewer"
    python=/usr/bin/python3
    ;;
  *) exit 1 ;;
esac
[ "${1:-}" = "--start-viewer" ] || exit 0
umask 077
mkdir -p "$state/validacion_xl"
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$bundle/site-packages"
export VERTEX_SLICER_DATA="$config"
export VERTEX_VIEWER_STATE="$state"
export VERTEX_AVR_SHA256
read -r VERTEX_AVR_SHA256 < "$bundle/programmer.sha256" || [ -n "$VERTEX_AVR_SHA256" ]
# The viewer binds loopback before opening USB. A second launch cannot take ownership.
exec "$python" "$bundle/visor3d/server.py" --port auto >>"$state/viewer.log" 2>&1
