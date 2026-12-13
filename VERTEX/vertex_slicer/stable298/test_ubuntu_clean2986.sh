#!/bin/bash
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive
deb=/packages/VERTEX-SLICER-2.9.8.6-Ubuntu-24.04-amd64.deb
apt-get update -qq
apt-get install -y --no-install-recommends "$deb"
dpkg-query -W vertex-slicer
temp=$(mktemp -d)
export HOME="$temp"
export XDG_CONFIG_HOME="$temp/config"
export XDG_STATE_HOME="$temp/state"
vertex-slicer --help >"$temp/help.txt"
[ -s "$temp/help.txt" ]
export VERTEX_VIEWER_LANGUAGE=pl_PL
/opt/vertex-slicer/bin/vertex-viewer --start-viewer &
viewer=$!
trap 'kill "$viewer" 2>/dev/null || true' EXIT
python3 - <<'PY'
import time
import json
from urllib.request import urlopen
host='http://127.0.0.1:8765'
for i in range(24):
    try:
        with urlopen(host+'/api/state',timeout=1) as response:
            state=json.load(response)
        break
    except OSError:
        time.sleep(.25)
else:
    raise RuntimeError('The installed viewer did not start.')
assert state['application']=='vertex-xl-local-viewer' and not state['usb_connected']
with urlopen(host+'/api/locale') as response:
    assert json.load(response)=={'language':'pl_PL'}
print('PASS clean Ubuntu install, native executable and offline USB viewer.')
PY
bash "$(dirname "$0")/test_linux_gcode2986.sh" /opt/vertex-slicer
kill "$viewer"
wait "$viewer" || true
trap - EXIT
apt-get remove -y vertex-slicer
[ ! -e /opt/vertex-slicer ]
if dpkg-query -W -f='${Status}' vertex-slicer 2>/dev/null | grep -q '^install ok installed$'; then
    exit 1
fi
printf '%s\n' 'PASS package removal'