"""Run the local viewer independently of the desktop launcher's standard streams."""
import pathlib
import runpy
import sys

root = pathlib.Path(__file__).resolve().parent
sys.stdout = open(root / 'viewer-service.log', 'a', buffering=1, encoding='utf-8')
sys.stderr = sys.stdout
server = root / 'visor3d/server.py'
sys.argv = [str(server), *sys.argv[1:]]
runpy.run_path(str(server), run_name='__main__')
