"""Loopback-only STEP viewer and a single owner for the printer serial port."""
import argparse
import hashlib
import json
import math
import mimetypes
import os
import queue
import re
import secrets
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, quote
from firmware_update import Updates, identify
from extrusion import ExtrusionTrace
from slicer import Slicer, removable_drives, MAX_UPLOAD

import serial

ROOT = Path(__file__).resolve().parent
RUNTIME_STATE = Path(os.environ['VERTEX_VIEWER_STATE']) if os.environ.get('VERTEX_VIEWER_STATE') else ROOT.parent
VALIDATION = RUNTIME_STATE / 'validacion_xl'
AXES = re.compile(r'X:\s*(-?[\d.]+)\s+Y:\s*(-?[\d.]+)\s+Z:\s*(-?[\d.]+)')
BOUNDS = {'X': (1, 266), 'Y': (0, 278.6), 'Z': (5, 35)}
PREHEATS = {'PLA': (215, 60), 'PETG': (230, 85)}


def control_commands(body, state):
    if not isinstance(body, dict):
        raise ValueError('Acción no válida')
    action = body.get('action')
    if state.get('sensor_diagnostic') and action in ('home','jog','preheat','temperature'):
        raise ValueError('Sensor fault: physical inspection and restart required')
    if state.get('motion_scope') in ('hardware_diagnosis_only','cold_sensor_validation','z_speed_validation','thermal_characterization','first_layer_validation') and action in ('home','jog','preheat','temperature'):
        raise ValueError(state['motion_hold'])
    if action == 'home' and set(body) == {'action'}:
        return ['G28 W']
    if action == 'off' and set(body) == {'action'}:
        return ['M104 S0', 'M140 S0']
    if action == 'preheat' and set(body) == {'action', 'material'}:
        if body['material'] not in PREHEATS:
            raise ValueError('Material no válido')
        nozzle, bed = PREHEATS[body['material']]
        return [f'M140 S{bed}', f'M104 S{nozzle}']
    if action == 'temperature' and set(body) == {'action', 'heater', 'value'}:
        heater, value = body['heater'], body['value']
        if heater not in ('nozzle', 'bed') or type(value) is not int or not 0 <= value <= (260 if heater == 'nozzle' else 100):
            raise ValueError('Temperatura fuera de rango')
        return [f'{"M104" if heater == "nozzle" else "M140"} S{value}']
    if action == 'jog' and set(body) == {'action', 'axis', 'distance'}:
        axis, distance = body['axis'], body['distance']
        if axis not in BOUNDS or type(distance) not in (int, float) or distance not in (-10, -1, -.1, .1, 1, 10):
            raise ValueError('Movimiento no válido')
        if not state.get('homed'):
            raise ValueError('Haz Home XYZ antes de mover los ejes')
        if state.get('motion_hold') and state.get('motion_scope') != 'bed_probe':
            raise ValueError('Movimiento bloqueado por la validación de recorridos')
        if time.time()-state.get('position_at', 0) > 2:
            raise ValueError('La posición no está actualizada')
        position = (state.get('position') or {}).get('planned', {})
        current = position.get(axis.lower())
        if current is None or not math.isfinite(current):
            raise ValueError('Posición desconocida')
        target = round(current+distance, 3)
        returning_bed = axis=='Y' and BOUNDS['Y'][1]<current<=295 and distance<0
        if not BOUNDS[axis][0] <= target <= (current if returning_bed else BOUNDS[axis][1]):
            raise ValueError(f'Límite {axis}: {BOUNDS[axis][0]}–{BOUNDS[axis][1]} mm')
        if axis in 'XY' and position.get('z', 0) < 10:
            raise ValueError('Sube Z a 10 mm antes de mover X o Y')
        return ['G90', f'G1 {axis}{target:g} F{960 if axis == "Z" else 6000}']
    raise ValueError('Acción no válida')


def parse_lcd(line):
    match = re.fullmatch(r'LCD:1 ([0-9a-fA-F]{2}) ([0-9a-fA-F]{2}) ([0-9a-fA-F]{160}) ([0-9a-fA-F]{128})', line)
    if not match:
        return None
    control, cursor = (int(match[i], 16) for i in (1, 2))
    cells, glyphs = bytes.fromhex(match[3]), bytes.fromhex(match[4])
    if control > 7 or (cursor > 127 and cursor != 255) or any(v > 31 for v in glyphs):
        return None
    rows = [''.join(chr(c) if 32 <= c < 127 else '·' for c in cells[row*20:(row+1)*20]) for row in range(4)]
    signature = hashlib.sha256(bytes([control, cursor])+cells+glyphs).hexdigest()
    return dict(control=control, cursor=cursor, cells=list(cells), glyphs=list(glyphs), rows=rows, signature=signature)


def parse_position(line):
    if not line.startswith('X:'):
        return None
    parts = line.split('Count', 1)
    planned = AXES.search(parts[0])
    actual = AXES.search(parts[1]) if len(parts) > 1 else planned
    if not planned or not actual:
        return None
    result = {'planned': dict(zip('xyz', map(float, planned.groups()))),
              'machine': dict(zip('xyz', map(float, actual.groups())))}
    if not all(math.isfinite(v) for p in result.values() for v in p.values()):
        return None
    return result


def validate_command(command, state):
    z_test = state.get('motion_scope') == 'z_speed_validation'
    thermal = state.get('motion_scope') == 'thermal_characterization'
    cold = state.get('motion_scope') in ('cold_sensor_validation','z_speed_validation')
    temperature = state.get('temperature') or {}
    if thermal and command.startswith(('M500','G80','M45')):
        raise ValueError('Isolated thermal validation does not permit saving or calibration')
    if cold and (command.startswith(('M45','M310 C')) or (command.startswith(('G80','M500')) and not z_test) or (not z_test and command=='G30')):
        raise ValueError('Cold sensor validation does not permit probing, calibration or settings changes')
    if (cold or thermal) and command.startswith(('G1 ','G28','D71','G30','G80','M203','M500','M117 Z test')):
        if not (all(0<=temperature.get(k,1000)<40 for k in ('nozzle','bed'))
                and all(temperature.get(k,-1)==0 for k in ('nozzle_target','bed_target'))):
            raise ValueError('Sensor validation requires a cold printer with heaters off')
    if command in ('D71 I0','D71 I1'):
        if (cold or thermal) and state.get('homed') and not state.get('sensor_diagnostic') and not state.get('error'):
            return command
        raise ValueError('Sensor self-test requires cold validation scope and known position')
    if state.get('sensor_diagnostic') and (command.startswith(('G1 ','G28','G30','G80','M45','M310 C')) or command in ('M500','G87')
            or (re.fullmatch(r'M1(?:04|40) S\d+(?:\.\d+)?',command) and float(command.split('S')[1])>0)):
        raise ValueError('Sensor fault: motion, heating and saving settings are blocked until restart')
    if z_test and re.fullmatch(r'M203 Z(?:12|16|20|24|28|32)',command):
        return command
    if z_test and re.fullmatch(r'M117 Z test (?:12|16|20|24|28|32) mm/s',command):
        return command
    if z_test and command=='M500':
        proof=ROOT.parent/'validacion_xl/z16_puesta_en_marcha.json'
        if not proof.exists() or json.loads(proof.read_text()).get('status')!='cold_probing_and_mesh_repeatability_passed':
            raise ValueError('Saving Z16 requires verified cold probing and repeatable meshes')
    corner=state.get('motion_scope')=='corner_validation'
    if command == 'G80 N7 C3 L0 R0 F0 B0':
        if state.get('homed') and state.get('motion_scope') in ('bed_probe','z_speed_validation','first_layer_validation'):
            return command
        raise ValueError('Native mesh requires home and the verified XL probing area')
    if state.get('motion_hold') and state.get('motion_scope') not in ('bed_probe','corner_validation','cold_sensor_validation','z_speed_validation','thermal_characterization','first_layer_validation') and command.startswith(('G1 ', 'G30')):
        raise ValueError(state['motion_hold'])
    if command=='M45 Z':
        temperature=state.get('temperature') or {}
        if all(0<=temperature.get(k,1000)<40 for k in ('nozzle','bed')) and all(temperature.get(k,-1)==0 for k in ('nozzle_target','bed_target')):
            return command
        raise ValueError('Z calibration requires a cold printer with both heater targets off')
    if command=='G86':
        if (all(0<=temperature.get(k,1000)<40 for k in ('nozzle','bed'))
                and all(temperature.get(k,-1)==0 for k in ('nozzle_target','bed_target'))):
            return command
        raise ValueError('Invalidating Live Z requires a cold printer with heaters off')
    if command=='G87':
        proof=ROOT.parent/'validacion_xl/primera_capa_025_z16/sondeo150_operador.json'
        if all(temperature.get(k,-1)==0 for k in ('nozzle_target','bed_target')) and proof.exists():
            confirmed=json.loads(proof.read_text())
            height=confirmed.get('live_z_mm')
            if (confirmed.get('result')=='operator_reports_perfect_lines' and confirmed.get('probe_temperature_c')==150
                    and isinstance(height,(int,float)) and not isinstance(height,bool) and math.isfinite(height) and -2<=height<=0):
                return command
        raise ValueError('Live Z validation requires confirmed calibration lines and idle heaters')
    if command in ('M310 C7.8 D0.24','M500','M117 Vertex XL OK.'):
        temperature=state.get('temperature') or {}
        recent_warning=any(d['text'].startswith('TM: error') and time.time()-d['time']<15 for d in state.get('diagnostics',[]))
        if (not recent_warning and (command!='M310 C7.8 D0.24' or temperature.get('nozzle',1000)<40)
                and all(temperature.get(k,-1)==0 for k in ('nozzle_target','bed_target'))):
            return command
        raise ValueError('Model adjustment/save/ack requires idle heaters and no recent model warning; adjust only cold')
    if command in ('M114', 'M105', 'M27', 'M119', 'M400', 'M115', 'M503', 'M220', 'M123', 'M107', 'M112', 'G81', 'G90', 'G28 W',
                   'M310', 'D70 S0', 'D70 S1', 'M155 S1 C7'):
        return command
    if command in ('M301 P25 I4.8 D32.6','M301 P16.13 I1.1625 D56.23',
                   'M304 P67.37 I1.6 D353.32','M304 P67.37 I3.21 D353.32'):
        return command
    heater=re.fullmatch(r'(M104|M140) S(\d+(?:\.\d+)?)',command)
    if heater:
        if thermal and float(heater[2])>0:
            other='nozzle_target' if heater[1]=='M140' else 'bed_target'
            allowed=(40,60) if heater[1]=='M140' else (90,150,215)
            if float(heater[2]) not in allowed or temperature.get(other,-1)!=0:
                raise ValueError('Validate one heater at a time at the designated setpoints')
        if float(heater[2])>0 and state.get('motion_scope') in ('hardware_diagnosis_only','cold_sensor_validation','z_speed_validation'):
            raise ValueError('Heating blocked pending sensor diagnosis')
        if float(heater[2])<=({'M104':215,'M140':60}[heater[1]]):return command
        raise ValueError('Temperature exceeds the validation range')
    fan=re.fullmatch(r'M106 S(\d+)',command)
    if fan and int(fan[1])<=255:return command
    if command=='G30':
        if corner:raise ValueError('Corner validation does not permit probing')
        p=(state.get('position') or {}).get('planned',{})
        if z_test and not 5<=p.get('z',0)<=6:
            raise ValueError('Z return check requires positioning at Z5 before probing')
        if state.get('homed') and p.get('z',0)>=5 and 1<=p.get('x',-1)<=266.01 and 0<=p.get('y',-1)<=278.61:return command
        raise ValueError('Probe requires home, clearance and a reachable sensor point')
    memory = re.fullmatch(r'D([356]) A(x[0-9a-f]+|\d+) C(\d+)', command)
    if memory:
        kind=int(memory[1]); address=int(memory[2][1:],16) if memory[2].startswith('x') else int(memory[2]); count=int(memory[3])
        limit={3:4096,5:262144,6:262144}[kind]
        if 0<count<=8192 and address>=0 and address+count<=limit:
            return command
        raise ValueError('Memory read is outside the allowed range')
    ram = re.fullmatch(r'D2 A(x[0-9a-f]+|\d+) C(\d+)',command)
    if ram:
        address=int(ram[1][1:],16) if ram[1].startswith('x') else int(ram[1])
        if 0x200<=address and 0<int(ram[2])<=32 and address+int(ram[2])<=0x2200:
            return command
        raise ValueError('Diagnostic RAM read is outside SRAM or exceeds 32 bytes')
    words = command.split()
    if not words or words[0] != 'G1' or len(words) < 2:
        raise ValueError('Command not allowed')
    if not state.get('homed'):
        raise ValueError('Home is required before motion')
    seen = set()
    target=dict((state.get('position') or {}).get('planned',{}))
    bounds={'X':(-1,301),'Y':(-15,302),'Z':(5,35)} if corner else BOUNDS
    if cold: bounds={'X':(80,120),'Y':(80,120),'Z':(10,35)}
    if thermal: bounds={'X':(80,120),'Y':(80,120),'Z':(10,35)}
    if z_test: bounds={'X':(80,120),'Y':(80,120),'Z':(5,405)}
    for word in words[1:]:
        match = re.fullmatch(r'([XYZF])(-?\d+(?:\.\d+)?)', word)
        if not match or match[1] in seen:
            raise ValueError('Invalid or repeated motion parameter')
        axis, value = match[1], float(match[2])
        seen.add(axis)
        low, high = bounds[axis] if axis != 'F' else (1, 900 if corner else 6000)
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError('Motion is outside the configured limits')
        if axis!='F':target[axis.lower()]=value
    if not seen.intersection('XYZ'):
        raise ValueError('Motion needs an axis')
    if z_test and 'Z' in seen and (seen.intersection('XY') or next((float(w[1:]) for w in words[1:] if w.startswith('F')),0)>1920):
        raise ValueError('Z validation requires a separate Z move at no more than 32 mm/s')
    if seen.intersection('XY') and (state.get('position') or {}).get('planned', {}).get('z', 0) < 10:
        raise ValueError('Raise Z to at least 10 mm before XY motion')
    if corner:
        transform=state.get('motion_transform')
        if not transform or not all(k in target for k in ('x','y')):
            raise ValueError('Corner validation requires the measured XY transform')
        actual=[sum(transform['matrix'][i][j]*target[k] for j,k in enumerate(('x','y')))+transform['offset'][i] for i in range(2)]
        if not (0<=actual[0]<=297 and -13.4<=actual[1]<=298):
            raise ValueError('Corrected motion exceeds conservative machine limits')
    return command


def detect_printer_port():
    from serial.tools import list_ports
    # Ignore Bluetooth and other unrelated serial devices. Never guess between printers.
    ports = [p.device for p in list_ports.comports()
             if p.vid == 0x2C99 or re.search(r'\b(?:VERTEX|PRUSA)\b', str(p.description), re.I)]
    if 'COM4' in ports:
        return 'COM4'
    return ports[0] if len(ports)==1 else None


def viewer_language():
    # Only the desktop launcher supplies the preferences directory.
    folder = os.environ.get('VERTEX_SLICER_DATA')
    if folder:
        try:
            with (Path(folder)/'PrusaSlicer.ini').open(encoding='utf-8-sig') as config:
                for line in config:
                    if line.lstrip().startswith('['):
                        break
                    key,_,value=line.partition('=')
                    if key.strip()=='translation_language' and re.fullmatch(r'[A-Za-z]{2,3}(?:[-_][A-Za-z]{2,4})?',value.strip()):
                        return value.strip()
        except (OSError, UnicodeError):
            pass
    return os.environ.get('VERTEX_VIEWER_LANGUAGE','')


class Printer:
    def __init__(self, port):
        self.extrusion = ExtrusionTrace()
        self.port_name = port
        self.commands = queue.Queue()
        self.updates = Updates()
        self.lock = threading.Lock()
        self.write_lock = threading.Lock()
        self.pending_lcd_sequence = None
        self.events = deque(maxlen=70)
        self.state = dict(application='vertex-xl-local-viewer', connected=False, usb_connected=False, homed=False, port=None if port=="auto" else port, position=None,
                          temperature=None, temperature_at=None, lcd=None, lcd_at=None, busy=None,
                          lcd_input_sequence=None, lcd_input_at=None,
                          position_at=None, error=None, command=None, logging_error=None, sensor_diagnostic=None,
                          probe=None, probe_at=None)
        hold = VALIDATION / 'motion_hold.json'
        restriction=json.loads(hold.read_text()) if hold.exists() else {}
        self.state['motion_hold'] = restriction.get('reason')
        self.state['motion_scope'] = restriction.get('allowed_motion')
        if self.state['motion_scope']=='corner_validation':
            self.state['motion_transform']=json.loads((ROOT/'calibration_observations.json').read_text())['machine_to_world']
        log=VALIDATION / 'driver_diagnostics.jsonl'
        try:
            self.state['diagnostics']=[json.loads(line) for line in log.read_text().splitlines()[-100:]] if log.exists() else []
        except json.JSONDecodeError:
            self.state['diagnostics']=[]

    def snapshot(self):
        with self.lock:
            return {**self.state, 'events': list(self.events)[-12:], 'server_time': time.time(),
                    'mechanisms':dict(e_mm=self.extrusion.motor_e_mm,e_partial=self.extrusion.motor_e_partial,
                        generation=self.extrusion.generation,steps_per_mm=self.extrusion.scale,
                        e_at=self.state.get('motor_e_at'),fans=self.state.get('fans'),fans_at=self.state.get('fans_at'),
                        probe=self.state.get('probe'),probe_at=self.state.get('probe_at'))}

    def append_log(self, name, entry):
        try:
            with (VALIDATION / name).open('a',encoding='utf-8') as log:
                log.write(json.dumps(entry)+'\n')
        except OSError as error:
            with self.lock:
                self.state['logging_error'] = dict(file=name,error=str(error),time=time.time())

    def record(self, line):
        probe = re.fullmatch(r'XL_PROBE:([01])', line)
        if probe:
            with self.lock:
                self.state.update(probe=int(probe[1]),probe_at=time.time())
            return
        if line in ('XL_REF:0','XL_REF:1','XL_REF:\x00','XL_REF:\x01'):
            with self.lock:
                self.state['homed']=line in ('XL_REF:1','XL_REF:\x01')
                if not self.state['homed']:
                    self.extrusion.previous=None
                    self.extrusion.sequence=None
            return
        if line.startswith(('XL_PATH:','XL_PATH_SCALE:','XLP:')):
            with self.lock:
                position=self.extrusion.record(line,self.state.get('homed',False))
                if position:self.state['motor_e_at']=time.time()
                if position and self.state.get('position'):
                    self.state['position']={**self.state['position'],'machine':dict(zip('xyz',position))}
                    self.state['position_at']=time.time()
            return
        if line.startswith('XL_SENSOR stage=begin') or (line.startswith('Error:') and re.search('MINTEMP|MAXTEMP|SENSOR|Heaters switched off',line)):
            while True:
                try: waiting = self.commands.get_nowait()
                except queue.Empty: break
                waiting['error'] = 'Cancelled after a sensor/thermal incident; do not resume automatically'
                waiting['done'].set()
        key_ack = re.fullmatch(r'LCDKEY:([0-9a-fA-F]{2})', line)
        if key_ack:
            with self.lock:
                if self.state.get('lcd_input_sequence') != int(key_ack[1], 16):
                    self.state['lcd_input_changed_at'] = time.time()
                self.state.update(lcd_input_sequence=int(key_ack[1], 16), lcd_input_at=time.time())
            return
        lcd = parse_lcd(line)
        if lcd:
            with self.lock:
                changed = self.state['lcd'] != lcd
                self.state.update(lcd=lcd, lcd_at=time.time())
            if changed:
                self.append_log('lcd_recibida.jsonl',dict(time=time.time(), **lcd))
            return
        if line.startswith('LCD:'):
            line = 'LCD: invalid frame ignored'
        diagnostic = bool(re.search(r'AXIS SG\d*=|Measured axis length|Axis length difference|tmc2130_home_|^(?:echo:)?busy:|^Error:|^TM(?:L |:)|^XL_SENSOR |^XL probe|^Bed X:',line))
        if diagnostic:
            entry={'time':time.time(),'text':line}
            self.append_log('driver_diagnostics.jsonl',entry)
        with self.lock:
            self.events.append({'time': time.time(), 'text': line})
            fans=re.fullmatch(r'E0:(\d+) RPM PRN1:(\d+) RPM E0@:(\d+) PRN1@:(\d+)',line)
            if fans and all(int(v)<=limit for v,limit in zip(fans.groups(),(60000,60000,255,255))):
                self.state.update(fans=dict(zip(('hotend_rpm','print_rpm','hotend_pwm','print_pwm'),map(int,fans.groups()))),fans_at=time.time())
            if line.startswith('XL_SENSOR '):
                fields = dict(re.findall(r'([a-z_]+)=([^\s]+)',line))
                if fields.get('stage') in ('ready','rejected'):
                    self.state['sensor_diagnostic'] = None
                elif fields.get('stage') not in ('history','sample'):
                    self.state['sensor_diagnostic'] = dict(fields,time=time.time())
            busy = re.fullmatch(r'(?:echo:)?busy: (processing|paused for user|paused for input)', line)
            if busy:
                self.state['busy'] = dict(state=busy[1], time=time.time())
            elif re.match(r'^ok(?:\s|$)', line):
                self.state['busy'] = None
            if diagnostic:
                self.state['diagnostics']=(self.state.get('diagnostics',[])+[entry])[-100:]
            if 'tmc2130_home_enter' in line:
                self.state['homed']=False
            position = parse_position(line)
            if position:
                self.state.update(position=position, position_at=time.time())
                reference=re.search(r' H:([01])$',line)
                if reference:self.state['homed']=reference[1]=='1'
            temperature = re.search(r'T:([\d.]+)\s*/([\d.]+).*?B:([\d.]+)\s*/([\d.]+)', line)
            if temperature:
                values = list(map(float, temperature.groups()))
                self.state['temperature'] = dict(zip(['nozzle', 'nozzle_target', 'bed', 'bed_target'], values))
                self.state['temperature_at'] = time.time()
            if line == 'start' or 'FIRMWARE_RESTART' in line:
                self.state['homed'] = False
                self.state.update(fans=None,fans_at=None,probe=None,probe_at=None)

    def capture_sensor_diagnosis(self):
        deadline = time.monotonic() + 50
        while time.monotonic() < deadline:
            line = self.serial.readline().decode('utf-8', errors='replace').strip()
            if not line:
                continue
            self.record(line)
            if line == 'start' or line.startswith(('XL_SENSOR stage=result ', 'FIRMWARE_RESTART')):
                break

    def exchange(self, command, expected=None, timeout=30):
        self.record('> ' + command)
        with self.write_lock:
            self.serial.write((command + '\n').encode('ascii'))
        deadline = time.monotonic() + timeout
        hard_deadline = time.monotonic() + max(timeout,180)
        response, found = [], expected is None
        while time.monotonic() < deadline:
            raw = self.serial.readline()
            if not raw:
                continue
            line = raw.decode('utf-8', errors='replace').strip()
            if not line:
                continue
            self.record(line)
            response.append(line)
            if line=='start' or 'FIRMWARE_RESTART' in line or line=='RX timeout':
                raise RuntimeError('Printer serial session restarted; reconnecting telemetry')
            if line == 'TM: calibration start':
                hard_deadline = max(hard_deadline, time.monotonic()+1800)
            if re.match(r'^(?:echo:)?busy:',line):
                deadline=min(hard_deadline,time.monotonic()+timeout)
            if line.startswith('Error:') or any(s in line for s in ('Printer halted', 'Command not found', 'Unknown command')):
                if re.search(r'\b(?:SENSOR|MINTEMP)(?: BED| HOTEND)? triggered!', line):
                    with self.lock:
                        self.state['error'] = line
                    self.capture_sensor_diagnosis()
                raise RuntimeError(line)
            if expected and re.search(expected, line):
                found = True
            if found and re.match(r'^ok(?:\s|$)', line):
                return response
        raise TimeoutError('Printer did not finish ' + command)

    def lcd_input(self, action, signature):
        if action not in ('L', 'R', 'C') or not isinstance(signature, str) or not re.fullmatch(r'[0-9a-f]{64}', signature):
            raise ValueError('LCD input must be one left/right step or one click')
        with self.write_lock:
            if self.updates.occupied(): raise ValueError('Actualización en curso')
            with self.lock:
                s = self.state
                if (not s.get('lcd') or not s.get('lcd_at') or time.time()-s['lcd_at'] > 5 or
                    s.get('lcd_input_sequence') is None or not s.get('lcd_input_at') or time.time()-s['lcd_input_at'] > 5):
                    raise ValueError('Live LCD input protocol is not available')
                if not secrets.compare_digest(signature, s['lcd']['signature']):
                    raise ValueError('LCD changed; inspect the new screen before acting')
                if self.pending_lcd_sequence == s['lcd_input_sequence']:
                    raise ValueError('Wait for LCD acknowledgement and inspect the screen')
                sequence = s['lcd_input_sequence']
            if not hasattr(self, 'serial') or not self.serial.is_open:
                raise ValueError('USB is not available')
            code = ord(action)
            packet = bytes([27, ord('X'), code, code ^ 255, 10])
            if self.serial.write(packet) != len(packet):
                raise RuntimeError('LCD input write incomplete; inspect before retrying')
            self.pending_lcd_sequence = sequence
        self.append_log('lcd_input_commands.jsonl',dict(time=time.time(),action=action,prior_sequence=sequence,signature=signature))
        return dict(sent=True, prior_sequence=sequence)

    def submit(self, command):
        validate_command(command, self.snapshot())
        job = dict(command=command, done=threading.Event(), response=None, error=None)
        if self.commands.qsize() >= 4:
            raise ValueError('Printer queue is busy')
        with self.updates.lock:
            if self.updates.occupied(): raise ValueError('Actualización en curso')
            self.commands.put(job)
        if not job['done'].wait(1000 if command in ('M45 Z','G80 N7 C3 L0 R0 F0 B0') else 100):
            raise TimeoutError('Command is still pending; do not retry blindly')
        if job['error']:
            raise RuntimeError(job['error'])
        return job['response']

    def submit_control(self, body):
        state = self.snapshot()
        if isinstance(body, dict) and body.get('action') == 'lcd' and set(body) == {'action', 'key', 'signature'}:
            return self.lcd_input(body['key'], body['signature'])
        if isinstance(body, dict) and body.get('action') == 'resume' and set(body) == {'action', 'signature'}:
            busy = state.get('busy') or {}
            if busy.get('state') != 'paused for user' or time.time()-busy.get('time', 0)>6:
                raise ValueError('La impresora no está esperando una confirmación')
            return self.lcd_input('C', body['signature'])
        if not state['connected'] or state.get('command') or not self.commands.empty():
            raise ValueError('Impresora desconectada u ocupada')
        control_commands(body, state)
        job = dict(command='Control local', control=body, done=threading.Event(), response=None, error=None)
        with self.updates.lock:
            if self.updates.occupied(): raise ValueError('Actualización en curso')
            self.commands.put(job)
        if not job['done'].wait(120):
            raise TimeoutError('La orden sigue pendiente. No la repitas')
        if job['error']:
            raise RuntimeError(job['error'])
        return job['response']

    def execute_control(self, body):
        motion = body['action'] in ('home', 'jog')
        if motion:
            if 'Not SD printing' not in self.exchange('M27', 'printing'):
                raise ValueError('Movimiento bloqueado durante una impresión')
            self.exchange('M114', '^X:')
        commands = control_commands(body, self.snapshot())
        response = []
        if body['action'] == 'home':
            with self.lock:
                self.state['homed'] = False
        for command in commands:
            response.extend(self.exchange(command, timeout=90))
        if motion:
            self.exchange('M400')
            self.exchange('M114', '^X:')
            if body['action'] == 'home':
                with self.lock:
                    self.state['homed'] = True
        else:
            self.exchange('M105', '^ok T:')
        return response

    def run(self):
        while True:
            try:
                port = detect_printer_port() if self.port_name == 'auto' else self.port_name
                if not port:
                    time.sleep(2)
                    continue
                self.serial = serial.Serial()
                self.serial.port = port
                self.serial.baudrate = 115200
                self.serial.timeout = 0.2
                self.serial.write_timeout = 2
                self.serial.dtr = False
                self.serial.rts = False
                self.serial.open()
                with self.lock:
                    self.state.update(usb_connected=True,port=port)
                    self.state['lcd_input_sequence'] = None
                    self.state.update(probe=None,probe_at=None)
                    self.extrusion.scale = None
                    self.extrusion.previous = None
                    self.extrusion.sequence = None
                    self.extrusion.partial = True
                self.pending_lcd_sequence = None
                self.serial.reset_input_buffer()
                # Resynchronize a truncated host line before sending the identity request.
                self.serial.write(b'\n\n')
                self.serial.flush()
                time.sleep(0.5)
                identity = self.exchange('M115', 'FIRMWARE_NAME:',900)
                machine = identify(identity)
                with self.lock:
                    self.state.update(connected=True, error=None, sensor_diagnostic=None)
                self.updates.connect(machine,port)
                if machine['model']=='XL': self.exchange('M155 S1 C15', timeout=900)
                next_temperature = 0
                next_position = 0
                while True:
                    self.updates.check()
                    with self.lock:self.extrusion.expire()
                    try:
                        job = self.commands.get_nowait()
                    except queue.Empty:
                        job = None
                    if job:
                        with self.lock:
                            self.state['command'] = job['command']
                        try:
                            if job.get('firmware'):
                                self.updates.install(self)
                                if not self.serial.is_open:
                                    break
                                continue
                            if 'control' in job:
                                job['response'] = self.execute_control(job['control'])
                                continue
                            validate_command(job['command'], self.snapshot())
                            expected = {'M114': '^X:', 'M105': '^ok T:', 'M27': 'printing', 'M119': 'Reporting endstop',
                                        'M115': 'FIRMWARE_NAME:', 'M503': 'M92', 'G81': 'Mesh|Num X'}.get(job['command'])
                            if job['command']=='G30':expected='^Bed X:'
                            if job['command'].startswith('G1 '):
                                status = self.exchange('M27', 'printing')
                                if 'Not SD printing' not in status:
                                    raise ValueError('Printer is printing')
                            if job['command'] in ('G28 W','M45 Z','G86','G87'):
                                status = self.exchange('M27', 'printing')
                                if 'Not SD printing' not in status:
                                    raise ValueError('Printer is printing')
                                self.exchange('G90')
                                with self.lock:
                                    self.state['homed'] = False
                            job['response'] = self.exchange(job['command'], expected, 900 if job['command'] in ('M45 Z','G80 N7 C3 L0 R0 F0 B0') else 90)
                            if job['command'] == 'G28 W':
                                self.exchange('M400')
                                self.exchange('M114', '^X:')
                                with self.lock:
                                    self.state['homed'] = True
                        except Exception as error:
                            job['error'] = str(error)
                            with self.lock:
                                self.state['homed'] = False
                            raise
                        finally:
                            with self.lock:
                                self.state['command'] = None
                            job['done'].set()
                    trace_active=self.extrusion.scale is not None
                    if time.monotonic()>=next_position:
                        self.exchange('M114', '^X:', timeout=900)
                        next_position=time.monotonic()+(.5 if trace_active else .1)
                    if trace_active:
                        for _ in range(50):
                            if not self.serial.in_waiting:break
                            line=self.serial.readline().decode('utf-8',errors='replace').strip()
                            if line:
                                self.record(line)
                                if line=='start' or 'FIRMWARE_RESTART' in line or line=='RX timeout':
                                    raise RuntimeError('Printer serial session restarted; reconnecting telemetry')
                                if line.startswith('Error:') or any(s in line for s in ('Printer halted','Command not found','Unknown command')):
                                    raise RuntimeError(line)
                    if time.monotonic() >= next_temperature:
                        self.exchange('M105', '^ok T:', timeout=900)
                        next_temperature = time.monotonic() + 3
                    time.sleep(.01 if trace_active else .1)
                # The updater closed the serial handle after writing both images.
                time.sleep(3)
            except Exception as error:
                self.updates.disconnect()
                with self.lock:
                    self.state.update(connected=False, usb_connected=False, homed=False, error=str(error),
                                      port=None if self.port_name=='auto' else self.port_name, lcd_input_sequence=None)
                self.record('USB: ' + str(error))
                if hasattr(self, 'serial') and self.serial.is_open:
                    self.serial.close()
                while not self.commands.empty():
                    job = self.commands.get_nowait()
                    job['error'] = str(error)
                    job['done'].set()
                time.sleep(3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', default='COM4')
    parser.add_argument('--http-port', default=8765, type=int)
    parser.add_argument('--resume-trace', type=Path)
    args = parser.parse_args()
    printer = Printer(args.port)
    slicer = Slicer()
    if args.resume_trace:
        if time.time()-args.resume_trace.stat().st_mtime>300:raise ValueError('Saved extrusion trace is stale')
        printer.extrusion.restore(json.loads(args.resume_trace.read_text(encoding='utf-8')))
    token = secrets.token_urlsafe(32)
    language = viewer_language()
    language_checked = time.monotonic()
    hosts = {f'127.0.0.1:{args.http_port}', f'localhost:{args.http_port}'}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, value):
            data = json.dumps(value, allow_nan=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def valid_host(self):
            if self.headers.get('Host') not in hosts:
                self.reply(403, {'error': 'Invalid host'})
                return False
            return True

        def do_GET(self):
            if not self.valid_host():
                return
            name = urlsplit(self.path).path
            if name.startswith('/api/native/'):
                return self.reply(410, {'error': 'Usa Laminar en el programa VERTEX 3D PRINTERS.'})
            if name.startswith('/api/slicer/'):
                values=parse_qs(urlsplit(self.path).query)
                try:
                    if name=='/api/slicer/catalog':return self.reply(200,slicer.catalog())
                    if name=='/api/slicer/drives':return self.reply(200,removable_drives())
                    identity=values.get('id',[''])[0]
                    if name=='/api/slicer/job':return self.reply(200,slicer.snapshot(identity))
                    if name=='/api/slicer/download':
                        target,filename=slicer.output(identity)
                        self.send_response(200)
                        self.send_header('Content-Type','application/octet-stream')
                        self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
                        self.send_header('Content-Length',str(target.stat().st_size));self.end_headers()
                        with target.open('rb') as stream:
                            while chunk:=stream.read(1024*1024):self.wfile.write(chunk)
                        return
                except (ValueError,OSError) as error:return self.reply(400,{'error':str(error)})
                return self.reply(404,{'error':'Not found'})
            if name == '/api/locale':
                return self.reply(200, {'language': viewer_language()})
            if name == '/api/firmware':
                return self.reply(200,printer.updates.snapshot())
            if name == '/api/state':
                nonlocal language, language_checked
                if time.monotonic()-language_checked>2:
                    language, language_checked = viewer_language(), time.monotonic()
                return self.reply(200, dict(printer.snapshot(),viewer_language=language))
            if name == '/api/extrusion':
                values=parse_qs(urlsplit(self.path).query)
                after=values.get('after',['0'])
                if len(after)!=1 or not re.fullmatch(r'\d{1,12}',after[0]):
                    return self.reply(400,{'error':'Invalid trace cursor'})
                with printer.lock:
                    trace=printer.extrusion.snapshot(int(after[0]))
                return self.reply(200,trace)
            if name in ('/', '/index.html', '/app.js', '/firmware.js', '/locale.js', '/locale_strings.js', '/lcd.js', '/filament.js', '/bed_surface.js', '/mechanisms.js', '/style.css', '/slicer.html', '/slicer.js', '/slicer.css', '/slicer_editor.js', '/slicer_paths.js', '/gcode_parser.js', '/gcode-worker.js', '/slicer-native.html', '/slicer-native.js', '/slicer-native.css', '/slicer-prototype.html'):
                target = ROOT / ('index.html' if name == '/' else name[1:])
            elif name=='/assets/slicer-bed.stl':
                target=ROOT.parent/'perfiles_prusaslicer/assets/vertex_xl_bed.stl'
            elif name in ('/assets/model.json', '/assets/model.bin', '/assets/alignment.json', '/assets/collision-check.json',
                          '/assets/vertex-xl-logo.png', '/assets/vertex-xl-sheet.svg', '/assets/vertex-l-logo.svg', '/assets/vertex-l-sheet.svg', '/assets/vertex-l-wordmark.svg', '/assets/extruder-motor-front.png', '/assets/lcd-font.json', '/assets/lcd-font-NOTICE.txt', '/assets/MK404-LICENSE.txt'):
                target = ROOT / name[1:]
            elif name.startswith('/vendor/three/'):
                library = (ROOT / 'node_modules/three').resolve()
                target = (library / name.removeprefix('/vendor/three/')).resolve()
                if not target.is_relative_to(library):
                    return self.reply(403, {'error': 'Invalid resource'})
            else:
                return self.reply(404, {'error': 'Not found'})
            if not target.is_file():
                return self.reply(404, {'error': 'Resource is not ready'})
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(target.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(target.stat().st_size))
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()
            with target.open('rb') as file:
                while chunk := file.read(1024 * 1024):
                    self.wfile.write(chunk)

        def do_POST(self):
            if not self.valid_host():
                return
            origin = self.headers.get('Origin')
            if origin and origin not in {'http://' + h for h in hosts}:
                return self.reply(403, {'error': 'Invalid origin'})
            if urlsplit(self.path).path.startswith('/api/native/'):
                return self.reply(410, {'error': 'Usa Laminar en el programa VERTEX 3D PRINTERS.'})
            if urlsplit(self.path).path in ('/api/slicer/slice','/api/slicer/export'):
                if origin not in {'http://'+h for h in hosts} or self.headers.get('X-Vertex-Control')!='1':
                    return self.reply(403,{'error':'Usa el laminador desde la web local'})
                try:
                    length=int(self.headers.get('Content-Length','0'))
                    if not 0<length<=MAX_UPLOAD:raise ValueError('El archivo debe ocupar entre 1 byte y 80 MB.')
                    if urlsplit(self.path).path=='/api/slicer/slice':
                        options={k:v[0] for k,v in parse_qs(urlsplit(self.path).query).items()}
                        return self.reply(202,slicer.start(options,self.rfile.read(length)))
                    if length>2048:raise ValueError('Solicitud de exportación inválida.')
                    body=json.loads(self.rfile.read(length))
                    if not isinstance(body,dict):raise ValueError('Solicitud inválida.')
                    return self.reply(200,slicer.export(body.get('id'),body.get('drive')))
                except (ValueError,TypeError,OSError) as error:return self.reply(400,{'error':str(error)})
            if self.path in ('/api/firmware/check','/api/firmware/install'):
                if (origin != 'http://'+self.headers.get('Host','') or self.headers.get('X-Vertex-Control')!='1'
                    or self.headers.get('Content-Type')!='application/json'):
                    return self.reply(403,{'error':'Solo desde el visor local.'})
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<n<=512:raise ValueError('Solicitud inválida.')
                    request=json.loads(self.rfile.read(n))
                    if self.path.endswith('/check'):printer.updates.check(True)
                    else:printer.updates.confirm(printer,request)
                    return self.reply(202,printer.updates.snapshot())
                except (ValueError,TypeError,OSError) as exc:
                    return self.reply(400,{'error':str(exc)})
            if self.path == '/api/control':
                if origin not in {'http://' + h for h in hosts} or self.headers.get('X-Vertex-Control') != '1' or self.headers.get('Content-Type') != 'application/json':
                    return self.reply(403, {'error': 'Usa los controles desde la web local'})
                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if not 0 < length <= 256:
                        raise ValueError('Petición no válida')
                    body = json.loads(self.rfile.read(length))
                    return self.reply(200, {'response': printer.submit_control(body)})
                except (ValueError, TypeError, RuntimeError, TimeoutError, serial.SerialException) as error:
                    return self.reply(400, {'error': str(error)})
            if not secrets.compare_digest(self.headers.get('X-Printer-Key', ''), token):
                return self.reply(403, {'error': 'Private command key required'})
            if self.path not in ('/api/command', '/api/lcd-input'):
                return self.reply(404, {'error': 'Not found'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 1024:
                    raise ValueError('Invalid body size')
                body = json.loads(self.rfile.read(length))
                if self.path == '/api/lcd-input':
                    if not isinstance(body, dict):
                        raise ValueError('LCD input body must be an object')
                    return self.reply(200, printer.lcd_input(body.get('action'), body.get('signature')))
                if not isinstance(body, dict) or not isinstance(body.get('command'), str):
                    raise ValueError('Command must be text')
                response = printer.submit(body['command'])
                self.reply(200, {'response': response})
            except (ValueError, RuntimeError, TimeoutError, serial.SerialException) as error:
                self.reply(400, {'error': str(error)})

    # Reserve the loopback listener before claiming any device or publishing the key.
    httpd = ThreadingHTTPServer(('127.0.0.1', args.http_port), Handler)
    private_dir = RUNTIME_STATE if os.environ.get('VERTEX_VIEWER_STATE') else ROOT
    (private_dir / '.private.json').write_text(json.dumps({'token': token, 'port': args.http_port, 'pid': os.getpid()}), encoding='utf-8')
    threading.Thread(target=printer.run, daemon=True).start()
    print(f'Viewer: http://127.0.0.1:{args.http_port}', flush=True)
    httpd.serve_forever()


if __name__ == '__main__':
    main()
