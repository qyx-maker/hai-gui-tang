"""Zhou only. Loaded by zhou_mingshan.py with its rest rig, shell and finish."""
from math import exp, copysign
import bmesh

aliases={'welt':'hair','boots':'canvas','shadow':'hide','iron':'brass'}

aliases['blood']='hide'
for key,rgb in dict(hide='624535',canvas='827057',denim='363537',hair='251e1c',
                    brass='867767',skin='ad795a',bone='d9c6a6').items():
    m=palette[key]
    bs=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    m.diffuse_color=bs.inputs['Base Color'].default_value=[(c/255)**2.2 for c in bytes.fromhex(rgb)]+[1]

def power(x,p):
    return copysign(abs(x)**p,x)

def loft(c,rows,n=18,square=.86,fold=0):
    """Cloth cut on a bias. A varying hem and diagonal compression at each crease."""
    start=len(verts)
    shell(c,rows,n)
    for k,(z,x,f,w,d,*_) in enumerate(rows):
        for j in range(n):
            a=2*pi*j/n
            r=1+fold*(.45*sin(7*a+z*.15)+.5*cos(3*a-z*.48)+.55*sin(5*a+z*.63))
            dz=fold*min(w,11)*(1.4*sin(2*a+k*.28)+cos(a+z*.42))
            verts[start+k*n+j]=((x+w*power(cos(a),square)*r)*.01,
                                (d*power(sin(a),square)*r-f)*.01,(z+dz)*.01)

def bevel(c,x,y,z,w,d,h,r):
    # Rounded leather goods and stamped hardware. Apply the bevel to real edges.
    bm=bmesh.new()
    bmesh.ops.create_cube(bm,size=1)
    for v in bm.verts:
        v.co=((x+v.co.x*w)/100,(-y+v.co.y*d)/100,(z+v.co.z*h)/100)
    bmesh.ops.bevel(bm,geom=list(bm.edges),offset=r/100,segments=2)
    bm.verts.index_update()
    start=len(verts)
    for v in bm.verts:
        verts.append(tuple(v.co));weights.append({bone:1})
    for face in bm.faces:
        faces.append(tuple(start+v.index for v in face.verts));mats.append(c)
    bm.free()

bone='pelvis'
loft('denim',[(82,0,0,13,9),(86,0,0,18,12),(96,0,0,18,12)])
for s,side in [(1,'L'),(-1,'R')]:
    bone='hip'+side
    rows=[]
    for z,w,d,f in [(7,7.4,8,1),(9,8.7,9,0),(11,8.2,9,1),(13,7.1,7.4,-1),
          (15,8.4,9,0),(18,7.3,8,-1),(24,7.8,8.6,-1),(32,8.2,9,-1),(41,7,8,0),
          (44,8,8.5,0),(46,7.6,8,1),(49,8.1,8.9,1),(53,7.4,8.4,1),(56,8,9,0),
          (60,8.6,9,0),(74,9.4,10.7,0),(81,10,11,0),(88,10,12,0),(95,9,11,0)]:
        t=min(1,max(0,(55-z)/12))
        rows.append((z,s*(10.7 if z<51 else 10),f,w,d,{bone:1-t,'shin'+side:t}))
    loft('denim',rows,20,.81,.083)
    bone='foot'+side
    for mat,profile in [('bone',[(0,5,6,13),(1,5,6.3,13.4),(2.4,5,6.4,13.5)]),
                        ('boots',[(2.3,5,6.3,13.5),(4,5,6.4,13.5),(5.8,5,6,12),(8,2,5.8,9),(12,0,5,6)])]:
        loft(mat,[(z,10.7*s,f,w,d) for z,f,w,d in profile],16,.74)
    for j in range(4):
        oval('bone',10.7*s,12-j*1.5,6.5+j*.64,3.8,.37,.31,6)

bone='spine'
loft('welt',[(91,0,0,18,12),(92,0,0,19,13),(98,0,0,19,13)],24)
for z in [92,94,96]:
    shell('hide',[(z,0,0,19.3,13.4),(z+.65,0,0,19.3,13.4)],24)
loft('hide',[(z,0,f,w,d) for z,w,d,f in [
    (96,19,13,0),(98,21,14,0),(100,21.7,14,0),(103,20,13,0),
    (105,21,14,0),(108,19,13,0),(113,19,13,0),(121,20,13,0),(130,22,14,0),
    (138,23,13,0),(142,23,11.5,0),(145,21,10,0),(148,14,8,0),(150,8,6,0)]],32,.85,.052)
shell('skin',[(144,0,0,7,7),(152,0,0,6.2,7),(158,0,1,6,6)])
# Exposed shirt, layered placket and turned-down lapels.
loft('bone',[(113,0,13,1,1),(128,0,14,3.8,1.1),(141,0,12,6.1,1.5),(146,0,9,5.7,1),(148,0,6,4,1)],16)
for s in [-1,1]:
    edge=[(92,.8,13.6),(99,1,14.5),(106,1,14),(115,1,14.1),(129,4,14.8),(141,6,12.6),(148,6,8)]
    loft('welt',[(z,s*x,f,.95,.7) for z,x,f in edge],10,.54)
    loft('brass',[(z,s*(x-.6),f+.65,.22,.18) for z,x,f in edge],6)
    loft('hide',[(134,10*s,14,.35,.45),(141,9*s,13.4,3.7,1.6),
                 (145,9*s,10,4.7,3),(150,7*s,6,2.1,4),(151,6*s,2,1.6,4)],14,.55)
    loft('welt',[(102,s*9,13,1,.72),(116,s*15,9.7,1,.8)],10,.58)
    loft('hide',[(102,s*9.8,13.4,.74,.7),(116,s*15.6,10,.74,.6)],10)
    loft('welt',[(132,12*s,12.6,6,.7),(133,12*s,12.6,6,.7)],10,.5)
    for z in [99,111,122]:
        oval('brass',s*(1.6 if z<120 else 3),14.8,z,.5,.38,.5,6)

# Shoulder sling runs around the torso. The satchel has a flap, piping,
# two closure tabs, brass slides and a paper pass on the forward gusset.
for s in [-1,1]:
    strap=[(92,16,18),(99,14,14),(109,10,13.2),(118,4,15.3),(129,-3,16.6),
           (137,-8,16),(144,-13,13),(148,-15,8),(149,-15,0)]
    if s<0:
        strap=[(92,24,-4),(96,21,2),(99,16,10),(109,10,12.7),(118,4,13.95),
               (129,-3,14.9),(137,-8,13.4),(144,-13,9.4),(148,-15,6),(149,-15,0)]
    for offset,c,w in [(0,'canvas',2.55),(-2,'hide',.14),(2,'hide',.14)]:
        loft(c,[(z,x+offset,s*(y+(.5 if offset else 0)),w,.6 if not offset else .18) for z,x,y in strap],8,.48)
bevel('brass',-6,16.8,133,5.4,.9,3.8,.4)
bevel('canvas',-6,17.3,133,4.3,.45,2.6,.18)
bag_start=len(verts)
bevel('canvas',21,1,84,11,26,24,2)
bevel('hide',26.5,1,84,2,25,21,.96)
bevel('canvas',28,1,89,2.4,26,14,1)
for f in [-6,8]:
    bevel('hide',29.3,f,83,.86,3.3,15,.36)
    bevel('brass',29.7,f,82,.86,4.3,4.5,.32)
    bevel('welt',30,f,82,.4,3,2.6,.16)
bevel('hide',21,14,81,7.6,1,10,.45)
bevel('bone',21,14.65,81,6,.42,8,.18)
for z in [79,81,83]:
    bevel('canvas',21,14.91,z,4,.22,.25,.08)

# Turn the flap towards the viewer and tuck the back edge behind the elbow.
for i in range(bag_start,len(verts)):
    x,y,z=verts[i]
    u=(x-.21)*.75
    v=(y+.01)*.78
    verts[i]=(.195+u*.82+v*.57,-.115-u*.57+v*.82,z-.01+.12*v)

# Continuous facial topology, with orbital recesses, zygomatic arches,
# mouth barrel, chin and nasal bridge sculpted into the same surface.
bone='head'
def gauss(x,z,u,v,w,h):
    return exp(-((x-u)/w)**2-((z-v)/h)**2)
rows=[(153,5,2.6,4),(153.6,4,4.8,6.3),(155,2,6.4,8),(156.5,1,7.2,9),
      (158,1,7.4,9.2),(160,1,7.7,9.6),(163,1,8.1,9.7),(166,1,8.1,9.6),
      (170,0,8.3,10.7),(173,0,7.7,10),(176,0,5.8,7),(177.4,0,2,3)]
profile=[]
for a,b in zip(rows,rows[1:]):
    for j in range(max(1,round((b[0]-a[0])/.54))):
        t=j/max(1,round((b[0]-a[0])/.54))
        z,f,w,d=[u+t*(v-u) for u,v in zip(a,b)]
        profile.append((z,0,f,w,d))
start=len(verts)
loft('skin',profile,52,.84)
for i in range(start,len(verts)):
    x,y,z=[v*100 for v in verts[i]]
    if y>-3:
        continue
    g=lambda *a:gauss(abs(x),z,*a)
    depth=(1.05*g(3.5,166.2,2.8,.87)-1.3*g(3.4,164.6,2.3,1.22)+
           .92*g(5,162.4,2.2,1.35)-.56*g(5.6,159.2,1.5,1.8)+
           1.14*g(0,163,1.23,3)+1.69*g(0,161.2,1.31,1.14)+.92*g(1.34,161, .65,.58)+
           .69*g(0,158.6,3.5,1.1)+1.36*g(0,155.15,3.5,1.32)-.3*g(0,157,2,.42))
    verts[i]=(x*.01,(y-depth)*.01,z*.01)
for s in [-1,1]:
    oval('skin',s*8,.3,163,1.36,1.86,3.25)
    oval('hide',s*8.91,.7,163,.59,1.1,2)
    oval('skin',s*9.05,1,162.2,.52,.65,1)
    oval('bone',s*3.38,8.91,164.35,1.53,.94,.65,14)
    oval('hair',s*3.27,9.68,164.43,.5,.22,.49)
    oval('skin',s*1.19,11.38,161,.72,.72,.57)
    oval('hide',s*1.19,11.96,160.76,.37,.25,.16,8)

def sweep(c, path, n=8):
    # Elliptic sections along X. Local coordinates are (x,forward,z,depth,height).
    a=len(verts)
    shell(c,[(x,z,f,h,d) for x,f,z,d,h in sorted(path)],n)
    for i in range(a,len(verts)):
        x,y,z=verts[i]
        verts[i]=z,y,x
    for j in range(len(faces)-(len(path)-1)*n-2,len(faces)):
        faces[j]=tuple(reversed(faces[j]))

for side in [-1,1]:
    sweep('hair',[(x*side,f,z,d,h) for x,f,z,d,h in [
        (1.23,11.32,165.94,.14,.1),(2.1,11.43,166.05,.23,.29),
        (3.3,11.08,166.23,.26,.37),(4.57,10.54,166.4,.28,.32),
        (5.33,9.77,166.35,.22,.23),(6.22,8.57,165.95,.11,.06)]])
    for top in [-1,1]:
        line=[]
        for j in range(11):
            t=(j-5)/5
            line.append(((3.4+t*1.76)*side,9.72-.75*t*t-.08*t,
                         164.38+.11*t+top*(.19+.37*(1-t*t)),.41,.26))
        sweep('skin',line)
    sweep('hide',[(x*side,f,z,.15,.073) for x,f,z in
        [(1.9,9.77,163.54),(3.49,9.95,163.33),(4.65,9.51,163.4),(5.4,9.22,163.69)]])
for c,d,h,z in [('hide',.24,.22,158.51),('hair',.1,.061,158.31),('skin',.24,.25,158.06)]:
    sweep(c,[(j*.44,10.97-.015*j*j+(.2 if c=='hair' else 0),
              z-.005*j*j-.035*cos(j*1.1),d,h*(1-.025*j*j)) for j in range(-6,7)])
start=len(verts)
loft('hair',[(157,0,-7,5,3),(163,0,-5,8.5,6.3),(168,0,-2,8.85,10.4),
             (170,0,-.3,8.8,11.2),(173,0,0,8.44,10.9),(176,0,0,7.4,9),
             (177.7,0,0,4,5),(178,0,0,1.6,2)],32,.87,.015)
for i in range(start,len(verts)):
    x,y,z=verts[i]
    if z<1.72 and y<-.045:
        verts[i]=(x,y,z+.015*sin(41*x)**2+.004*cos(120*x)+.002*sin(530*x))
for s in [-1,1]:
    oval('hair',s*7.88,3,167,.76,1.6,3.5)

# Back yoke, folded lower seams and zip pull.
bone='spine'
for level in [138,139]:
    sweep('welt' if level==138 else 'hide',[(x,-13.65+abs(x/20)**2.8*6.05,
          level+.009*x*x,.34,.27) for x in range(-20,21,2)],6)
bevel('brass',0,15.25,113,1.1,.62,3,.27)

for s,side in [(-1,'R'),(1,'L')]:
    bone='arm'+side
    loft('hide',[(z,x*s,0,w,w*1.12) for z,x,w in [(111,27,5.7),(114,27,7),
        (116,27,6.5),(118,26,7.1),(121,26,6.6),(128,25,7.1),(137,23,8),
        (142,22,8),(145,21,6.7),(147,20,4),(148,19,1)]],20,.85,.083)
    if s<0:
        finish('body')
    bone='fore'+side
    loft('hide',[(z,28*s,0,w if s<0 or z>=97 else 3.8,w*1.1 if s<0 or z>=97 else 4.3) for z,w in [(88,4.8),(94,5.3),(97,6.5),
        (99,5.4),(101,6.4),(104,6),(109,6.9),(112,7.1),(115,6.4),(118,4)]],18,.88,.092)
    if s<0:
        loft('welt',[(z,28*s,0,w,w*1.13) for z,w in [(86,4),(87,4.8),(93,5.45),(94,5.3)]])
    for k in range(4 if s<0 else 0):
        loft('hide',[(87+k*1.5+j,28*s,0,4.95+k*.16,5.64+k*.19) for j in [0,.42]],12)
    if s<0:
        loft('skin',[(76,-27.8,.4,1.6,1.8),(78,-27.5,.4,2.7,3.2),
                     (83,-27.4,.5,2.88,3.6),(87,-28,0,2.68,3.1)],14,.76)
        for c,z,r,h in [('iron',67,2.4,24),('welt',65,4.1,7),('glass',64.55,3.67,.48)]:
            shell(c,[(z,-25,0,r,r),(z+h,-25,0,r,r)],20)
        for z in (65,66,67,70,72,74,88,90):
            r=4.3 if z<72 else 2.64
            shell('iron',[(z,-25,0,r,r),(z+.52,-25,0,r,r)],16)
        for i in range(4):
            z=78.5+i*2.01
            loft('skin',[(z-1,-24,1,.7,.68),(z,-24,1.99,3.6,1.73),(z+.81,-24,1.96,3.23,1.42)],12)
        oval('skin',-23,-1.2,83,1.58,2.25,2.9)
        for j in range(4):
            oval('skin',-26.7,3.13,78.5+2*j,2.06,1.02,.98,8)
        finish('grip')
    else:
        oval('skin',28,0,82,3,4.8,7)
        for i in range(4):
            oval('skin',28-i*.21,-3+i*2,76+i*.4,1.11,1.02,4.5,8)
        oval('skin',26,4,82,1.6,2,4,8)
        # Continuous gauze helix with raised selvage and exposed fingertips.
        loft('welt',[(94,28,0,5.85,6.65),(95,28,0,6.22,7),(97,28,0,6.68,7.3)],16)
        for j in range(201):
            phase=j/20
            w=.84+.034*phase+.043*max(0,phase-4)
            a=phase*2*pi
            start=len(verts)
            for r,z in [(3.91,0),(4.29,.23),(4.19,.56),(4.08,2.36)]:
                verts.append(((28+w*r*cos(a))*.01,w*(r+1)*sin(a)*.01,
                              .79+.016*phase+.006*sin(phase*2.5)+z*.01))
                weights.append({bone:1})
            if j:
                for k in range(start,start+3):
                    faces.append((k-4,k,k+1,k-3))
                    mats.append('bone')
        # Clear the bag in rest pose and bend the wrist away from the hip.
        for i,(x,y,z) in enumerate(verts):
            if 'foreL' in weights[i]:
                verts[i]=x+.034*min(1,max(0,(1.13-z)/.22)),y,z
finish('sleeve')
oval('blood',31.4,0,89,6.21,7.3,3.7)
finish('injury')
