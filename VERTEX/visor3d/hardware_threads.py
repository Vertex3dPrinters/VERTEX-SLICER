"""Display mesh for right-hand, 60-degree metric threads (millimetres)."""
import math
PITCH={2:.4,3:.5,4:.7,5:.8,12:1.75}
def thread_mesh(diameter,length,internal=False):
 pitch=PITCH[diameter];turns=length/pitch;rows=max(8,math.ceil(turns*8));sides=32
 positions=[];indices=[];low=0 if internal else -length
 major=diameter/2+(.03*pitch if internal else 0)
 minor=diameter/2-(.541266 if internal else .61343)*pitch
 for i in range(rows+1):
  z=low+i/rows*length
  for j in range(sides+1):
   angle=j/sides*math.tau;phase=(z/pitch-j/sides)%1;distance=min(phase,1-phase)
   height=max(0,min(1,(5/12-distance)/(5/12-1/16)))
   radius=minor+(major-minor)*height
   if internal:
    blend=min(1,min(z,length-z)/(.4*pitch));radius=major+(radius-major)*max(0,blend)
   else:radius=minor+(radius-minor)*min(1,(z-low)/(.5*pitch))
   positions.extend([radius*math.cos(angle),radius*math.sin(angle),z])
   if i<rows and j<sides:
    a=i*(sides+1)+j;b=a+1;c=a+sides+1;triangles=[a,b,c,b,c+1,c]
    if internal:
     for k in range(0,6,3):triangles[k+1],triangles[k+2]=triangles[k+2],triangles[k+1]
    indices.extend(triangles)
 if not internal:
  for row,reverse in [(0,True),(rows,False)]:
   centre=len(positions)//3;positions.extend([0,0,low+row/rows*length])
   for j in range(sides):
    a=row*(sides+1)+j;b=a+1;indices.extend([centre,b,a] if reverse else [centre,a,b])
 return positions,indices
