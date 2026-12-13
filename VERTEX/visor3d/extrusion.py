"""Reconstruct deposition from completed planner blocks, never from LCD percentages."""
from bisect import bisect_right
import tempfile
import time
import base64
import binascii
import struct
import math
import secrets


class SegmentHistory:
    row=struct.Struct('<9d')
    def __init__(self):
        self.file=tempfile.TemporaryFile();self.count=0
    def __len__(self):return self.count
    def append(self,segment):
        self.file.seek(0,2);self.file.write(self.row.pack(*segment));self.count+=1
    def extend(self,segments):
        for segment in segments:self.append(segment)
    def __getitem__(self,index):
        if index<0:index+=self.count
        if not 0<=index<self.count:raise IndexError(index)
        self.file.seek(index*self.row.size);return list(self.row.unpack(self.file.read(self.row.size)))
    def __iter__(self):
        for index in range(self.count):yield self[index]
    def page(self,after):
        start=bisect_right(self,after,key=lambda row:row[0])
        self.file.seek(start*self.row.size)
        return [list(row) for row in self.row.iter_unpack(self.file.read(5000*self.row.size))]
    def close(self):self.file.close()


class ExtrusionTrace:
    def __init__(self):
        self.generation = secrets.token_hex(8)
        self.segments = SegmentHistory()
        self.previous = None
        self.sequence = None
        self.retracted = 0
        self.height = .2
        self.print_z = None
        self.partial = True
        self.completed = False
        self.completed_at = None
        self.number = 0
        self.scale = None
        self.motor_e_mm = 0.0
        self.motor_e_partial = True

    def record(self, line, referenced=True):
        if line == 'XL_PATH:BEGIN':
            scale=self.scale
            self.segments.close()
            self.__init__()
            self.scale=scale
            self.partial = False
            self.motor_e_partial = False
            return
        if line == 'XL_PATH:END':
            self.completed = True
            if self.completed_at is None:self.completed_at=time.time()
            return
        if line.startswith('XL_PATH_SCALE:'):
            try:
                scale=list(map(float,line.split(':',1)[1].split()))
                if len(scale)!=4 or not all(math.isfinite(v) and .1<v<10000 for v in scale): raise ValueError()
                if self.previous is not None:self.partial=True
                self.previous=None
                self.sequence=None
                self.retracted=0
                self.scale=scale
            except ValueError:
                self.scale=None
                self.previous=None
                self.partial=True
            return
        try:
            if not self.scale or not line.startswith('XLP:'): raise ValueError('Trace calibration unavailable')
            packet=base64.b64decode(line[4:],validate=True)
            x,y,z,e,sequence,physical_z=struct.unpack('<iifiHi',packet)
            x/=self.scale[0];y/=self.scale[1];e/=self.scale[3];physical_z/=self.scale[2]
            if not referenced:
                self.previous=None
                self.sequence=None
                return
            if not (0<=sequence<65536 and all(math.isfinite(v) for v in (x,y,z,e,physical_z))
                    and -50<x<350 and -50<y<350 and -10000<z<10000 and (e<=0 or -5<z<450)
                    and -10<physical_z<450 and abs(e)<10000):
                raise ValueError('Invalid trace coordinates')
        except (ValueError,struct.error,binascii.Error):
            self.previous = None
            self.partial = True
            return
        previous = self.previous
        self.previous = (x,y,z)
        gap = self.sequence is not None and (sequence-self.sequence)%65536 != 1
        self.motor_e_mm += e
        if gap: self.motor_e_partial = True
        self.sequence = sequence
        position=(x,y,physical_z)
        if gap:
            self.partial = True
            self.retracted = 0
            return position
        if e<0:
            self.retracted -= e
            return position
        recovered = min(e,self.retracted)
        self.retracted -= recovered
        material = e-recovered
        if not previous or material<=0: return position
        distance = math.dist(previous,(x,y,z))
        if distance<.01: return position
        if self.print_z is None:
            if .05<=z<=.8: self.height=z
        elif z<self.print_z and .05<=z<=.8:
            self.height=z
        elif .02<z-self.print_z<=.8:
            self.height=z-self.print_z
        self.print_z=z
        start = [a+(b-a)*(recovered/e) for a,b in zip(previous,(x,y,z))]
        length = distance*(material/e)
        area = material*math.pi*1.75**2/4/length
        width = min(2.5,max(.1,area/self.height+self.height*(1-math.pi/4)))
        self.number += 1
        self.segments.append([self.number,*start,x,y,z,width,self.height])
        return position

    def expire(self):
        if self.completed_at is not None and time.time()-self.completed_at>=300 and self.segments:
            self.segments.close();self.segments=SegmentHistory()
            self.generation=secrets.token_hex(8);self.number=0

    def snapshot(self, after):
        self.expire()
        oldest = self.segments[0][0] if self.segments else self.number+1
        selected = self.segments.page(after)
        return dict(generation=self.generation,segments=selected,
                    cursor=selected[-1][0] if selected else self.number,
                    partial=self.partial or after<oldest-1,completed=self.completed,completed_at=self.completed_at)

    def restore(self, snapshot):
        segments=snapshot['segments']
        if not isinstance(segments,list) or any(
            not isinstance(s,list) or len(s)!=9 or any(type(v) not in (int,float) or not math.isfinite(v) for v in s) for s in segments):
            raise ValueError('Invalid saved extrusion trace')
        if any(b[0]<=a[0] for a,b in zip(segments,segments[1:])):raise ValueError('Saved trace is not ordered')
        generation=snapshot['generation']
        if not isinstance(generation,str) or len(generation)!=16 or any(c not in '0123456789abcdef' for c in generation):raise ValueError('Invalid trace generation')
        self.segments.extend(segments);self.generation=generation
        self.number=int(segments[-1][0]) if segments else 0
        self.partial=True;self.completed=bool(snapshot.get('completed'))
        self.completed_at=snapshot.get('completed_at')
        if self.completed and self.completed_at is None:self.completed_at=time.time()
