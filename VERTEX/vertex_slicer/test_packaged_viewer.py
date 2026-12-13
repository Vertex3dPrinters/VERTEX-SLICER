"""Start only the packaged viewer on an invalid serial port; require no project files."""
import json
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path


def validate(archive):
    with tempfile.TemporaryDirectory(prefix='vertex-offline-viewer-') as temporary:
        root = Path(temporary)
        with zipfile.ZipFile(archive) as package:
            package.extractall(root)
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
        process = subprocess.Popen([str(root / 'python/python.exe'), '-u',
            str(root / 'viewer-service.py'), '--port', 'VERTEX_TEST_NO_USB',
            '--http-port', str(port)], cwd=root)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f'http://127.0.0.1:{port}'
        def get(path):
            with opener.open(base + path, timeout=4) as response:
                assert response.status == 200, path
                return response.read()
        try:
            for attempt in range(60):
                if process.poll() is not None:
                    raise RuntimeError((root / 'viewer-service.log').read_text(encoding='utf-8'))
                try:
                    state = json.loads(get('/api/state'))
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise AssertionError('Packaged viewer did not start')
            assert state['application'] == 'vertex-xl-local-viewer'
            assert not state['usb_connected'] and state['port'] == 'VERTEX_TEST_NO_USB'
            pending = ['/', '/app.js', '/lcd.js', '/filament.js', '/bed_surface.js',
                '/mechanisms.js', '/style.css', '/assets/model.json', '/assets/model.bin',
                '/assets/alignment.json', '/assets/collision-check.json',
                '/assets/vertex-xl-logo.png', '/assets/vertex-xl-sheet.svg',
                '/assets/vertex-l-logo.svg', '/assets/vertex-l-sheet.svg',
                '/assets/vertex-l-wordmark.svg', '/assets/extruder-motor-front.png',
                '/assets/lcd-font.json']
            checked = set()
            while pending:
                path = pending.pop()
                if path in checked:
                    continue
                data = get(path)
                checked.add(path)
                if path == '/' or path.endswith(('.js', '.css')):
                    text = data.decode('utf-8')
                    assert not re.search(r'(?:src|href)=[\"\']https?://', text), path
                    for module in re.findall(r'(?:from\s*|import\s*)[\"\']([^\"\']+)[\"\']', text):
                        if module == 'three':
                            pending.append('/vendor/three/build/three.module.js')
                        elif module.startswith('three/addons/'):
                            pending.append('/vendor/three/examples/jsm/' + module[len('three/addons/'):])
                        elif module.startswith('.'):
                            from posixpath import dirname, normpath
                            pending.append(normpath(dirname(path) + '/' + module))
            print(f'PASS: isolated packaged viewer, {len(checked)} HTTP resources, no USB or source checkout')
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == '__main__':
    validate(Path(sys.argv[1]).resolve())