"""Record conservative reference moves through the serial server's private queue."""
import json
import math
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
private = None
base = None


def state():
    with urllib.request.urlopen(base + '/api/state', timeout=5) as response:
        return json.load(response)


def command(text):
    request = urllib.request.Request(base + '/api/command',
        data=json.dumps({'command': text}).encode(),
        headers={'Content-Type': 'application/json', 'X-Printer-Key': private['token']})
    with urllib.request.urlopen(request, timeout=100) as response:
        return json.load(response)['response']


def move(text, target):
    command(text)
    deadline, stable_since, previous = time.monotonic()+60, None, None
    while time.monotonic() < deadline:
        snapshot = state()
        if not snapshot['connected'] or not snapshot['homed']:
            raise RuntimeError('Position reference lost')
        position = snapshot['position']
        planned, machine = position['planned'], position['machine']
        reached = all(abs(planned[a]-v) < 0.03 for a, v in target.items())
        still = previous and math.dist(list(machine.values()), list(previous.values())) < 0.002
        if reached and still:
            stable_since = stable_since or time.monotonic()
            if time.monotonic()-stable_since > 1.0:
                return snapshot
        else:
            stable_since = None
        previous = machine
        time.sleep(0.3)
    raise TimeoutError('Move did not settle; do not retry without inspection')


def fit_transform(records):
    points = [r['position'] for r in records if r.get('fit')]
    if len(points) != 4:
        raise ValueError('Need four stationary XY observations')
    p, q, r, check = points
    dx, dy = q['planned']['x']-p['planned']['x'], r['planned']['y']-p['planned']['y']
    a = [[(q['machine'][axis]-p['machine'][axis])/dx,
          (r['machine'][axis]-p['machine'][axis])/dy] for axis in ('x','y')]
    b = [p['machine'][axis]-a[i][0]*p['planned']['x']-a[i][1]*p['planned']['y'] for i, axis in enumerate(('x','y'))]
    det = a[0][0]*a[1][1]-a[0][1]*a[1][0]
    if not 0.95 < det < 1.05:
        raise ValueError('Unexpected calibration scale or handedness')
    inverse = [[a[1][1]/det,-a[0][1]/det],[-a[1][0]/det,a[0][0]/det]]
    residual = [check['machine'][axis]-(a[i][0]*check['planned']['x']+a[i][1]*check['planned']['y']+b[i]) for i,axis in enumerate(('x','y'))]
    if math.hypot(*residual) > 0.08:
        raise ValueError('Fourth reference is inconsistent')
    return dict(matrix=a, inverse=inverse, offset=b,
                z_offset=sum(p['machine']['z']-p['planned']['z'] for p in points)/4,
                fourth_point_residual_mm=residual)


def main():
    global private, base
    private = json.loads((ROOT / '.private.json').read_text())
    base = f"http://127.0.0.1:{private['port']}"
    observed = []
    current = state()
    if not current['connected'] or not current['temperature']:
        raise RuntimeError('Printer is not ready')
    if current['temperature']['nozzle_target'] or current['temperature']['bed_target']:
        raise RuntimeError('This alignment session requires heaters off')
    print('Homing with installed firmware', flush=True)
    command('G28 W')
    observed.append({'label':'home', **state()})
    move('G1 Z20 F600', {'z':20})
    sequence = [(30,30),(270,30),(30,270),(270,270),(300,270),(300,300)]
    try:
        for i,(x,y) in enumerate(sequence):
            print(f'Reference move X{x} Y{y} Z20', flush=True)
            snapshot=move(f'G1 X{x} Y{y} F1200', {'x':x,'y':y,'z':20})
            observed.append({'label':f'xy-{i+1}', 'fit':i<4, **snapshot})
        print('Conservative Z travel check to 80 mm', flush=True)
        observed.append({'label':'z-80', **move('G1 Z80 F600', {'z':80})})
        move('G1 X150 Y150 F1800', {'x':150,'y':150,'z':80})
        observed.append({'label':'final', **move('G1 Z20 F600', {'z':20})})
        result=dict(observations=observed, machine_to_world=fit_transform(observed),
                    verified_range={axis:[min(r['position']['planned'][axis] for r in observed),max(r['position']['planned'][axis] for r in observed)] for axis in 'xyz'},
                    limits_status='nominal maximum limits; no physical endstop contact test',
                    firmware_modified=False)
        (ROOT/'calibration_observations.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result['machine_to_world'],indent=2),flush=True)
    finally:
        (ROOT/'motion_observations.json').write_text(json.dumps(observed,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
