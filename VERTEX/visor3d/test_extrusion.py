import base64
import math
import struct
import unittest
from unittest.mock import patch
from extrusion import ExtrusionTrace
from server import Printer,validate_command,control_commands


def packet(sequence,x,y,z,e,physical_z=1):
    return 'XLP:'+base64.b64encode(struct.pack('<iifiHi',round(x*100),round(y*100),z,round(e*280),sequence,round(physical_z*400))).decode()


class ExtrusionTests(unittest.TestCase):
    def test_presented_bed_can_return_without_expanding_the_probe_bounds(self):
        state={'homed':True,'position_at':100,'position':{'planned':{'x':150,'y':295,'z':15.2}}}
        with patch('server.time.time',return_value=100):
            self.assertEqual(control_commands({'action':'jog','axis':'Y','distance':-1},state),['G90','G1 Y294 F6000'])
            with self.assertRaises(ValueError):control_commands({'action':'jog','axis':'Y','distance':1},state)
        with self.assertRaises(ValueError):validate_command('G1 Y294 F6000',state)
    def test_live_z_confirmation_must_match_the_new_probe_temperature(self):
        state={'temperature':{'nozzle_target':0,'bed_target':0}}
        with patch('server.Path.exists',return_value=True),patch('server.Path.read_text',return_value='{"result":"operator_reports_perfect_lines","live_z_mm":-0.8}'):
            with self.assertRaises(ValueError):validate_command('G87',state)
        with patch('server.Path.exists',return_value=True),patch('server.Path.read_text',return_value='{"result":"operator_reports_perfect_lines","live_z_mm":-0.65,"probe_temperature_c":150}'):
            self.assertEqual(validate_command('G87',state),'G87')
    def trace(self):
        trace=ExtrusionTrace()
        trace.record('XL_PATH_SCALE:100 100 400 280')
        trace.record('XL_PATH:BEGIN')
        return trace

    def test_completed_extrusion_skips_travel_prime_and_retraction_recovery(self):
        t=self.trace()
        t.record(packet(1,10,10,.2,0))
        t.record(packet(2,20,10,.2,-1))
        t.record(packet(3,30,10,.2,.5))
        self.assertFalse(t.segments)
        t.record(packet(4,40,10,.2,1))
        segment=t.segments[0]
        self.assertAlmostEqual(segment[1],35)
        self.assertEqual(segment[4:7],[40,10,struct.unpack('<f',struct.pack('<f',.2))[0]])
        self.assertGreater(segment[7],0)

    def test_sequence_gap_never_draws_a_bridge_and_handles_rollover(self):
        t=self.trace();t.record(packet(65535,10,10,.2,0))
        t.record(packet(0,20,10,.2,.1));self.assertEqual(len(t.segments),1)
        t.record(packet(2,100,100,.2,.1));self.assertEqual(len(t.segments),1)
        self.assertTrue(t.partial)
        t.record(packet(3,110,100,.2,.1));self.assertEqual(t.segments[-1][1:3],[100,100])

    def test_motor_rotation_keeps_retractions_and_extrusion_only_moves(self):
        t=self.trace();t.record(packet(1,10,10,.2,1));t.record(packet(2,10,10,.2,-.8))
        self.assertAlmostEqual(t.motor_e_mm,.2)
        t.record(packet(3,10,10,.2,.8));self.assertAlmostEqual(t.motor_e_mm,1)
        self.assertFalse(t.motor_e_partial)
        t.record(packet(5,10,10,.2,.1));self.assertTrue(t.motor_e_partial)

    def test_resume_preserves_printed_geometry_but_not_unknown_motor_phase(self):
        t=self.trace();t.record(packet(1,10,10,.2,0));t.record(packet(2,20,10,.2,.1))
        saved=t.snapshot(0);r=ExtrusionTrace();r.restore(saved)
        self.assertEqual(list(r.segments),saved['segments']);self.assertEqual(r.generation,t.generation)
        self.assertEqual(r.number,t.number);self.assertTrue(r.motor_e_partial)
        with self.assertRaises(ValueError):ExtrusionTrace().restore(dict(saved,segments=[[float('nan')]*9]))

    def test_physical_pose_and_logical_height_are_separate(self):
        p=Printer('test');p.state['position']={'planned':dict(x=0,y=0,z=0),'machine':dict(x=0,y=0,z=0)}
        p.record('XL_PATH_SCALE:100 100 400 280');p.record('XL_PATH:BEGIN')
        p.record('XL_REF:1');p.record(packet(1,10,10,.2,0,1.3))
        p.record(packet(2,20,10,.2,.1,1.4))
        self.assertTrue(p.state['homed']);self.assertEqual(p.state['position']['machine']['z'],1.4)
        self.assertAlmostEqual(p.extrusion.segments[0][3],.2,places=6)
        p.record('XL_REF:0');self.assertFalse(p.state['homed'])

    def test_native_byte_reference_is_accepted_without_changing_the_firmware(self):
        p=Printer('test')
        p.record('XL_REF:\x01');self.assertTrue(p.state['homed'])
        p.record('XL_REF:\x00');self.assertFalse(p.state['homed'])

    def test_malformed_packets_reset_continuity_and_missing_scale_is_rejected(self):
        t=ExtrusionTrace();t.record(packet(1,10,10,.2,.1));self.assertIsNone(t.previous)
        t=self.trace();t.record(packet(1,10,10,.2,0));t.record('XLP:invalid')
        t.record(packet(2,20,10,.2,.1));self.assertFalse(t.segments)
        for bad in ('XL_PATH_SCALE:nan 100 400 280','XL_PATH_SCALE:0 100 400 280',packet(3,999,10,.2,1)):
            t.record(bad)
        self.assertTrue(t.partial)

    def test_new_print_clears_geometry_and_preserves_motor_calibration(self):
        t=self.trace();t.record(packet(1,10,10,.2,0));t.record(packet(2,20,10,.2,.1))
        old=t.generation;t.record('XL_PATH:END');self.assertTrue(t.completed)
        t.record('XL_PATH:BEGIN');self.assertNotEqual(t.generation,old)
        self.assertFalse(t.segments);self.assertEqual(t.scale,[100,100,400,280])
        self.assertFalse(t.partial)

    def test_cursor_pages_do_not_discard_history(self):
        t=self.trace()
        for i in range(5002):t.segments.append([i+1,0,0,.2,1,0,.2,.3,.2])
        t.number=5002
        first=t.snapshot(0);self.assertEqual(len(first['segments']),5000)
        self.assertEqual(len(t.snapshot(first['cursor'])['segments']),2)
        self.assertFalse(t.snapshot(0)['partial'])

    def test_full_print_history_survives_until_five_minutes_after_end(self):
        t=self.trace()
        for i in range(100005):t.segments.append([i+1,0,0,.2,1,0,.2,.3,.2])
        t.number=100005
        self.assertEqual(t.snapshot(0)['segments'][0][0],1)
        self.assertEqual(len(t.snapshot(100000)['segments']),5)
        with patch('extrusion.time.time',return_value=1000):t.record('XL_PATH:END')
        generation=t.generation
        with patch('extrusion.time.time',return_value=1299):self.assertEqual(t.snapshot(0)['generation'],generation)
        with patch('extrusion.time.time',return_value=1300):
            self.assertFalse(t.snapshot(0)['segments']);self.assertNotEqual(t.generation,generation)
        self.assertFalse(t.segments.file.closed)

    def test_thick_purge_does_not_set_the_first_layer_height(self):
        t=self.trace();t.record(packet(1,10,10,.4,0))
        t.record(packet(2,20,10,.4,.1));t.record(packet(3,10,20,.2,0))
        t.record(packet(4,20,20,.2,.1))
        self.assertAlmostEqual(t.segments[-1][-1],.2,places=6)

    def test_homing_targets_do_not_mark_printed_geometry_as_lost(self):
        t=self.trace()
        t.record(packet(1,-100,10,-637.5,0,-30),referenced=False)
        t.record(packet(2,10,10,-637.5,0,.2))
        t.record(packet(3,10,10,.2,0,.2))
        t.record(packet(4,20,10,.2,.1,.2))
        self.assertEqual(len(t.segments),1)
        self.assertFalse(t.partial)


if __name__=='__main__':unittest.main()
