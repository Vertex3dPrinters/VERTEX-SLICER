import unittest

from server import Printer, parse_lcd, parse_position, validate_command, control_commands
from unittest.mock import patch, Mock, mock_open
from calibrate import fit_transform


class PrinterProtocolTests(unittest.TestCase):
    def test_sensor_error_preserves_diagnostic_history_before_reconnecting(self):
        printer=Printer('test');printer.serial=Mock();printer.record=Mock()
        error='Error:Heaters switched off. SENSOR BED triggered!'
        lines=[error,'XL_SENSOR stage=history bed_raw=16360 bed_dc=0',
               'XL_SENSOR stage=motion axis=Y step=1 total=3 heaters=off',
               'XL_SENSOR stage=result source=1 result=5 heaters=off restart=required']
        printer.serial.readline.side_effect=[(s+'\n').encode() for s in lines]
        with self.assertRaisesRegex(RuntimeError,'SENSOR BED'):printer.exchange('M105')
        self.assertEqual([c.args[0] for c in printer.record.call_args_list],['> M105']+lines)
        self.assertEqual(printer.state['error'],error)
        printer.serial.write.assert_called_once_with(b'M105\n')

    def test_sensor_history_capture_is_bounded_when_diagnostic_does_not_finish(self):
        printer=Printer('test');printer.serial=Mock();printer.record=Mock()
        printer.serial.readline.return_value=b''
        with patch('server.time.monotonic',side_effect=[0,1,51]):printer.capture_sensor_diagnosis()
        self.assertEqual(printer.serial.readline.call_count,1)
        printer.serial.write.assert_not_called()

    def test_restart_invalidates_sensor_samples_and_reopens_the_serial_session(self):
        printer=Printer('test');printer.state.update(homed=True,fans={'hotend_rpm':3720},fans_at=100,probe=1,probe_at=100)
        printer.record('start')
        self.assertFalse(printer.state['homed']);self.assertIsNone(printer.state['fans']);self.assertIsNone(printer.state['probe'])
        for message in [b'start\n',b'RX timeout\n',b'FIRMWARE_RESTART\n']:
            printer.serial=Mock();printer.serial.readline.return_value=message
            with self.assertRaisesRegex(RuntimeError,'reconnecting telemetry'):printer.exchange('M114','^X:')
    def test_probe_bit_is_reported_from_real_telemetry_only(self):
        printer=Printer('test')
        self.assertIsNone(printer.snapshot()['mechanisms']['probe'])
        with patch('server.time.time',return_value=100):printer.record('XL_PROBE:1')
        self.assertEqual(printer.snapshot()['mechanisms']['probe'],1)
        self.assertEqual(printer.snapshot()['mechanisms']['probe_at'],100)
        with patch('server.time.time',return_value=101):printer.record('XL_PROBE:0')
        self.assertEqual(printer.snapshot()['mechanisms']['probe'],0)
        for invalid in ['XL_PROBE:2','XL_PROBE:-1','XL_PROBE:true','XL_PROBE:10']:
            with patch('server.time.time',return_value=102):printer.record(invalid)
        self.assertEqual(printer.snapshot()['mechanisms']['probe'],0)
        self.assertEqual(printer.snapshot()['mechanisms']['probe_at'],101)
    def test_measured_fans_are_available_without_guessing_rpm_from_pwm(self):
        printer=Printer('test');printer.record('E0:3720 RPM PRN1:4380 RPM E0@:255 PRN1@:128')
        telemetry=printer.snapshot()['mechanisms']
        self.assertEqual(telemetry['fans']['hotend_rpm'],3720)
        self.assertEqual(telemetry['fans']['print_rpm'],4380)
        printer.record('E0:0 RPM PRN1:0 RPM E0@:0 PRN1@:0')
        self.assertEqual(printer.snapshot()['mechanisms']['fans']['print_rpm'],0)
    def test_web_lcd_controls_delegate_to_existing_validated_knob_channel(self):
        printer=Printer('test')
        with patch.object(printer,'lcd_input',return_value={'prior_sequence':7}) as knob:
            for action in ('L','R','C'):
                self.assertEqual(printer.submit_control(dict(action='lcd',key=action,signature='a'*64)),{'prior_sequence':7})
                knob.assert_called_with(action,'a'*64)
        self.assertTrue(printer.commands.empty())
    def test_local_controls_have_fixed_actions_and_conservative_limits(self):
        state=dict(homed=True, position_at=100, position={'planned':dict(x=150,y=150,z=20)})
        with patch('server.time.time',return_value=100):
            self.assertEqual(control_commands(dict(action='jog',axis='X',distance=1),state),['G90','G1 X151 F6000'])
            for body in [dict(action='jog',axis='X',distance=100),dict(action='jog',axis='E',distance=1),
                         dict(action='temperature',heater='nozzle',value=261),dict(action='temperature',heater='bed',value=-1),
                         dict(action='temperature',heater='bed',value=True),dict(action='preheat',material='ABS'),
                         dict(action='home',command='M500')]:
                with self.assertRaises(ValueError):control_commands(body,state)
            with self.assertRaises(ValueError):control_commands(dict(action='jog',axis='X',distance=1),dict(state,homed=False))
            with self.assertRaises(ValueError):control_commands(dict(action='jog',axis='X',distance=1),dict(state,position_at=90))
            with self.assertRaises(ValueError):control_commands(dict(action='jog',axis='Z',distance=10),dict(state,position={'planned':dict(z=30)}))
            with self.assertRaises(ValueError):control_commands(dict(action='jog',axis='X',distance=1),dict(state,position={'planned':dict(x=10,z=5)}))
        self.assertEqual(control_commands(dict(action='preheat',material='PLA'),{}),['M140 S60','M104 S215'])
        self.assertEqual(control_commands(dict(action='preheat',material='PETG'),{}),['M140 S85','M104 S230'])
        self.assertEqual(control_commands(dict(action='off'),{}),['M104 S0','M140 S0'])
        self.assertEqual(control_commands(dict(action='home'),{}),['G28 W'])
    def test_lcd_ack_heartbeat_keeps_original_event_time(self):
        printer = Printer('test')
        with patch('server.time.time', return_value=100): printer.record('LCDKEY:00')
        with patch('server.time.time', return_value=102): printer.record('LCDKEY:00')
        self.assertEqual(printer.state['lcd_input_changed_at'], 100)
        self.assertEqual(printer.state['lcd_input_at'], 102)
        with patch('server.time.time', return_value=104): printer.record('LCDKEY:01')
        self.assertEqual(printer.state['lcd_input_changed_at'], 104)
    def test_lcd_input_requires_live_screen_and_acknowledgement(self):
        printer = Printer('test')
        printer.serial = Mock(is_open=True)
        printer.serial.write.return_value = 5
        lcd = parse_lcd('LCD:1 04 00 '+bytes([32]*80).hex()+' '+bytes(64).hex())
        printer.state.update(lcd=lcd, lcd_at=100, lcd_input_at=100, lcd_input_sequence=0)
        with patch('server.time.time', return_value=100), patch('server.time.monotonic', return_value=100), patch('server.Path.open', mock_open()):
            result = printer.lcd_input('R', lcd['signature'])
            self.assertEqual(result, dict(sent=True, prior_sequence=0))
            printer.serial.write.assert_called_once_with(bytes([27, 88, 82, 173, 10]))
            with self.assertRaises(ValueError): printer.lcd_input('C', lcd['signature'])
        printer.state['lcd_input_sequence'] = 1
        with patch('server.time.time', return_value=100.1), patch('server.time.monotonic', return_value=100.1), patch('server.Path.open', mock_open()):
            self.assertEqual(printer.lcd_input('L',lcd['signature']),dict(sent=True,prior_sequence=1))
            with self.assertRaises(ValueError): printer.lcd_input('R',lcd['signature'])
        with patch('server.time.time', return_value=102), patch('server.time.monotonic', return_value=102):
            for action, signature in [('C','0'*64), ('C','ñ'*64), ('RR',lcd['signature'])]:
                with self.assertRaises(ValueError): printer.lcd_input(action, signature)
        with patch('server.time.time', return_value=110):
            with self.assertRaises(ValueError): printer.lcd_input('C', lcd['signature'])
        self.assertEqual(printer.serial.write.call_count, 2)
    def test_lcd_frame_preserves_cells_and_custom_glyphs(self):
        cells = bytes(range(80))
        glyphs = bytes(range(32))*2
        frame = f'LCD:1 07 54 {cells.hex()} {glyphs.hex()}'
        parsed = parse_lcd(frame)
        self.assertEqual(parsed['cells'], list(cells))
        self.assertEqual(parsed['glyphs'], list(glyphs))
        self.assertEqual(len(parsed['rows']), 4)
        self.assertTrue(all(len(row) == 20 for row in parsed['rows']))
        for invalid in (frame[:-1], frame+'0', frame.replace('LCD:1','LCD:2'),
                        frame.replace('07 54','ff 54'), frame.replace('07 54','07 80'),
                        f'LCD:1 04 ff {cells.hex()} '+bytes([32]*64).hex()):
            self.assertIsNone(parse_lcd(invalid))
        self.assertIsNotNone(parse_lcd(frame.replace('07 54','04 ff')))
    def test_corner_validation_checks_transformed_machine_coordinates(self):
        state=dict(homed=True,motion_hold='Extremes blocked',motion_scope='corner_validation',
            position={'planned':dict(x=150,y=150,z=30)},
            motion_transform=dict(matrix=[[1,.005],[-.006,1]],offset=[-.8,-.6]))
        self.assertEqual(validate_command('G1 X296 Y300 F600',state),'G1 X296 Y300 F600')
        for text in ('G1 X297 Y300 F600','G1 X0 Y-13.4 F600','G1 X296 Y300 F901','G30'):
            with self.assertRaises(ValueError):validate_command(text,state)
        del state['motion_transform']
        with self.assertRaises(ValueError):validate_command('G1 X150 Y150 F600',state)
        self.assertEqual(validate_command('M112',state),'M112')
    def test_pid_trials_are_limited_to_known_ram_settings(self):
        for text in ('M301 P25 I4.8 D32.6','M301 P16.13 I1.1625 D56.23',
                     'M304 P67.37 I1.6 D353.32','M304 P67.37 I3.21 D353.32'):
            self.assertEqual(validate_command(text,{}),text)
        for text in ('M500','M303 E-1 S60 C8','M301 P250 I48 D326','M304 P67.37 I0 D353.32'):
            with self.assertRaises(ValueError):validate_command(text,{})
    def test_builtin_z_calibration_requires_cold_heaters(self):
        state={'motion_hold':'Unverified manual endpoints','temperature':dict(nozzle=22,bed=22,nozzle_target=0,bed_target=0)}
        self.assertEqual(validate_command('M45 Z',state),'M45 Z')
        state['temperature']['nozzle_target']=215
        with self.assertRaises(ValueError):validate_command('M45 Z',state)
        with self.assertRaises(ValueError):validate_command('M45',{})
    def test_busy_keepalive_preserves_usb_during_builtin_belt_test(self):
        clock=[0]
        class Serial:
            def write(self,data):pass
            def readline(self):
                clock[0]+=3
                return next(lines).encode()
        lines=iter(['echo:busy: processing','echo:busy: processing','X:10 Y:10 Z:10 Count X:10 Y:10 Z:10','ok'])
        printer=Printer('test');printer.serial=Serial()
        with patch('server.time.monotonic',side_effect=lambda:clock[0]),patch.object(printer,'record'):
            response=printer.exchange('M114','^X:',5)
        self.assertEqual(response[-1],'ok')
        self.assertEqual(clock[0],12)
    def test_validation_heating_and_probing_are_bounded(self):
        self.assertEqual(validate_command('M104 S215',{}),'M104 S215')
        self.assertEqual(validate_command('M140 S0',{}),'M140 S0')
        self.assertEqual(validate_command('G30',{'homed':True,'position':{'planned':{'x':150,'y':150,'z':10}}}),'G30')
        for command in ('M104 S216','M140 S61','M106 S256','M104 S215\nM500','G30'):
            with self.assertRaises(ValueError):validate_command(command,{})
    def test_memory_backup_cannot_write_or_erase(self):
        self.assertEqual(validate_command('D3 A0 C4096', {}), 'D3 A0 C4096')
        self.assertEqual(validate_command('D5 A253952 C8192', {}), 'D5 A253952 C8192')
        self.assertEqual(validate_command('D6 Ax08000 C4096', {}), 'D6 Ax08000 C4096')
        for command in ('D3 A0 C4097','D5 A0 C8193','D5 A0 C16 E','D3 A0 C16 X00','D6 A262144 C1'):
            with self.assertRaises(ValueError):validate_command(command,{})
    def test_affine_alignment_predicts_an_independent_corner(self):
        records = []
        for x,y in [(30,30),(270,30),(30,270),(270,270)]:
            records.append({'fit':True, 'position': {'planned':{'x':x,'y':y,'z':20},
                'machine':{'x':x+0.005*y-0.9,'y':y-1.6,'z':20.06}}})
        transform=fit_transform(records)
        self.assertAlmostEqual(transform['offset'][0],-0.9)
        self.assertAlmostEqual(transform['z_offset'],0.06)
        records[-1]['position']['machine']['x']+=0.2
        with self.assertRaises(ValueError):
            fit_transform(records)

    def test_motor_counts_are_distinct_from_planned_destination(self):
        position = parse_position('X:300.00 Y:150.00 Z:20.00 E:0 Count X: 43.20 Y:148.38 Z:20.06 E:0')
        self.assertEqual(position['planned']['x'], 300)
        self.assertEqual(position['machine']['x'], 43.2)
        self.assertIsNone(parse_position('echo:busy: processing'))
        self.assertIsNone(parse_position('X:0.0 broken'))

    def test_motion_needs_home_and_clearance(self):
        for command in ('G30','G1 Z20 F600'):
            with self.assertRaises(ValueError):
                validate_command(command, {'homed':True,'motion_hold':'Contact observed'})
        self.assertEqual(validate_command('M104 S0', {'motion_hold':'Contact observed'}),'M104 S0')
        self.assertEqual(validate_command('G28 W', {'motion_hold':'Only unprotected travel is held'}),'G28 W')
        scoped={'motion_hold':'Probe area only','motion_scope':'bed_probe','homed':True,'position':{'planned':{'z':10}}}
        self.assertEqual(validate_command('G1 X266 Y278.6 F1800',scoped),'G1 X266 Y278.6 F1800')
        for text in ('G1 X267','G1 Y279','G1 Z36','G1 X302'):
            with self.assertRaises(ValueError):validate_command(text,scoped)
        with self.assertRaises(ValueError):
            validate_command('G1 X150 F600', {'homed': False})
        with self.assertRaises(ValueError):
            validate_command('G1 X150 F600', {'homed': True, 'position': {'planned': {'z': 5}}})
        self.assertEqual(validate_command('G1 Z20 F600', {'homed': True}), 'G1 Z20 F600')

    def test_motion_stays_inside_bounds_and_cannot_inject_commands(self):
        state = {'homed': True, 'position': {'planned': {'z': 20}}}
        self.assertEqual(validate_command('G1 X260 Y30 F1800', state), 'G1 X260 Y30 F1800')
        for command in ('G1 X303', 'G1 Y312', 'G1 Z426', 'G1 Z0', 'G1 XNaN',
                        'G1 X1 X302', 'G1 X1\nM104 S250', 'M104 S250', 'G1 X1 F90000', 'G1 F600'):
            with self.subTest(command=command), self.assertRaises(ValueError):
                validate_command(command, state)


if __name__ == '__main__':
    unittest.main()
