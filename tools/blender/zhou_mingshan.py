"""blender -b --factory-startup -P tools/blender/zhou_mingshan.py"""
from pathlib import Path
from math import sin, cos, pi
import bpy
import sys

role = sys.argv[-1] if '--' in sys.argv else 'family'
asset, jacket, edge, width = {
    'family': ('zhou_mingshan','523e32','382421',1),
    'doctor': ('fang_jingyi','d2cbbd','897d70',.85),
    'nurse': ('lin_xiujuan','7a92ad','495976',.84),
    'orderly': ('zheng_fusheng','333e50','202837',1.1),
}[role]

preview = globals().get('preview', False)
if not preview:
    if not bpy.app.background:
        raise RuntimeError('Use background mode or a separate review scene')
    bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.render.fps = 24
out = Path(__file__).resolve().parents[2] / f'frontend/public/night/{asset}.glb'
out.parent.mkdir(parents=True, exist_ok=True)
palette = {}
for name, rgb in dict(hide=jacket, welt=edge, denim='302e32', boots='594a3c',
                      skin='a57961', shadow='874f42', hair='211b19', bone='b7ad99',
                      brass='bf9358', canvas='62523d', iron='323439', glass='fff3d1',
                      blood='881b18').items():
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bs = next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    bs.inputs['Base Color'].default_value = [ (c/255)**2.2 for c in bytes.fromhex(rgb)] + [1]
    m.diffuse_color = bs.inputs['Base Color'].default_value
    metal = name in ('brass','iron')
    bs.inputs['Metallic'].default_value = .72 if metal else 0
    bs.inputs['Roughness'].default_value = .37 if metal else .78
    palette[name] = m

# Author cross sections in centimetres, facing Blender -Y. All bones have
# parallel rest axes so the client can layer additive local X rotations.
joints = {'pelvis':(0,0,91,None),'spine':(0,0,99,'pelvis'),'head':(0,0,153,'spine')}
for side, x in [('L',1),('R',-1)]:
    joints['hip'+side] = (10*x,0,91,'pelvis')
    joints['shin'+side] = (10*x,0,49,'hip'+side)
    joints['foot'+side] = (10*x,0,8,'shin'+side)
    joints['arm'+side] = (21*x,0,143,'spine')
    joints['fore'+side] = (27*x,0,114,'arm'+side)
rig = bpy.data.objects.new('zhou',bpy.data.armatures.new('skeleton'))
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for name,(x,y,z,parent) in joints.items():
    b = rig.data.edit_bones.new(name)
    x *= width
    b.head = (x/100,y/100,z/100)
    b.tail = (x/100,y/100,(z+6)/100)
    if parent:
        b.parent = rig.data.edit_bones[parent]
bpy.ops.object.mode_set(mode='OBJECT')
verts, faces, mats, weights = [], [], [], []

def shell(color, rows, n=14, crease=0):
    # z, centre x, forward, width radius, depth radius, optional joint blend
    start = len(verts)
    for k,(z,x,f,w,d,*blend) in enumerate(rows):
        for i in range(n):
            a = i*2*pi/n
            r = 1+crease*sin(5*a+k*.73)
            verts.append(((x+w*cos(a)*r)/100,(-f+d*sin(a)*r)/100,z/100))
            weights.append(blend[0] if blend else {bone:1})
        if k:
            h = start+(k-1)*n
            for i in range(n):
                j = (i+1)%n
                faces.append((h+i,h+j,h+j+n,h+i+n))
                mats.append(color)
    faces.extend([tuple(range(start+n-1,start-1,-1)),tuple(range(len(verts)-n,len(verts)))])
    mats.extend([color,color])

def oval(c,x,f,z,w,d,h,n=10):
    shell(c,[(z+h*sin(a),x,f,w*cos(a),d*cos(a)) for a in (-1.51,-.89,-.38,.38,.89,1.51)],n)

def finish(name):
    if role=='family':
        # Reuse base shaders, preserving piping, patina and detail colours per corner.
        for i,color in enumerate(mats):
            mats[i] = aliases.get(color,color)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x*width,y,z) for x,y,z in verts],[],faces)
    mesh.update()
    obj = bpy.data.objects.new(name,mesh)
    scene.collection.objects.link(obj)
    colors = list(dict.fromkeys(mats))
    for color in colors:
        mesh.materials.append(palette[color])
    for p,c in zip(mesh.polygons,mats):
        p.material_index = colors.index(c)
        p.use_smooth = len(p.vertices)==4
    groups = {k:obj.vertex_groups.new(name=k) for k in joints}
    for i,ws in enumerate(weights):
        for k,v in ws.items():
            groups[k].add([i],v,'REPLACE')
    obj.parent = rig
    obj.modifiers.new('deform','ARMATURE').object = rig
    for a in (verts,faces,mats,weights):
        a.clear()

if role=='family':
    # Separate sculpt pass sharing this file's rig, mesh builder and exporter.
    source = Path(__file__).with_name('zhou_sculpt.py')
    exec(compile(source.read_text(), str(source), 'exec'))
else:
    bone = 'pelvis'
    oval('denim',0,0,91,19,13,12,18)
    for s,side in [(1,'L'),(-1,'R')]:
        bone = 'hip'+side
        def leg(z,w,d,f,t):
            return (z,10*s,f,w,d,{bone:1-t,'shin'+side:t})
        shell('denim',[leg(z,w,d,f,t) for z,w,d,f,t in [
            (6,8,8,0,1),(9,8.7,9,0,1),(11,7,8,0,1),(14,8,9,-1,1),(17,7,8,0,1),
            (32,8,9,-1,1),(42,7,8,0,1),(46,8,9,1,.85),(49,8,9,1,.5),(52,8,8,0,.15),
            (55,8,9,1,0),(73,9.5,11,0,0),(87,10,12,0,0),(95,9,11,0,0)]],16,.038)
        bone = 'foot'+side
        shell('boots',[(z,10*s,f,w,d) for z,f,w,d in [(0,5,6,13),(2,5,6.6,13.7),(3,5,6.4,13.5),
                (5,5,6,13),(6,4,6,12),(8,1,5.6,9),(12,0,5,6)]])
        for i in range(3):
            oval('canvas',10*s,10-i*1.6,6.5+i*.7,4,.42,.36,6)
    bone = 'spine'
    shell('welt',[(91,0,0,18,12),(98,0,0,19,13)])
    shell('hide',[(z,0,f,w,d) for z,w,d,f in [(96,18,12,0),(98,20,14,0),(101,21,15,0),
           (105,20,14,0),(108,20,14,1),(114,19,13,0),(131,22,14,1),(139,23,13,0),
           (144,22,11,0),(148,15,9,0),(150,8,7,0)]],24,.027)
    shell('skin',[(144,0,0,7,7),(156,0,1,6,6)])
    shell('bone',[(131,0,15,1,1),(143,0,11,6,2),(147,0,9,5,1)])
    shell('brass',[(96,0,13,.34,.35),(101,0,15,.33,.35),(115,0,14,.34,.35),(131,0,15,.34,.35)])
    for s in (-1,1):
        shell('welt',[(129,s,15,1,.6),(141,7*s,12,3,2),(145,10*s,9,4,2),(151,7*s,4,2,3)])
        shell('welt',[(104,9*s,13,1,1),(117,15*s,9,1,1)])
    if role=='doctor':
        shell('hide',[(70,0,0,23,16),(87,0,0,22,15),(104,0,0,21,15)],20)
        shell('iron',[(134,-11,13,.6,.6),(143,-11,11,.6,.6)])
    if role=='orderly':
        shell('canvas',[(68,0,12,22,5),(91,0,11,21,6),(106,0,10,20,6)],18)
        shell('boots',[(95,-17,15,6,4),(106,-17,15,6,4)])
        shell('iron',[(101,-17,16,1,1),(119,-17,16,1,1)])
    for z in (104,114,124,134):
        oval('brass',0,15,z,.76,.63,.76,8)
    shell('bone',[(133,11,13,4,1),(138,11,13,4,1)],8)
    for z in (92,94,96):
        shell('welt',[(z,0,0,18.9,12.9),(z+.48,0,0,19.3,13.3)],20)
    bone = 'head'
    shell('skin',[(z,0,f,w,d) for z,f,w,d in [(153,6,3,4),(154,4,6,7),(157,2,7.4,9),
           (160,1,7.8,10),(163,1,8.3,10.5),(165,1,8,9.6),(167,1,8.3,10.6),
           (171,0,8.4,10.6),(175,0,7,8),(177,0,3,4)]],24)
    shell('hair',[(z,0,f,w,d) for z,f,w,d in [(158,-7,5,3),(164,-5,8,7),(170,-1,8.9,11.6),
           (173,0,8.8,11.1),(176,0,7,9),(177.6,0,4.6,6),(178,0,2,3)]],20,.027)
    for s in (-1,1):
        oval('skin',8.2*s,0,163,1.4,2,3)
        oval('shadow',8.9*s,.7,163,.8,1,1.8)
        oval('hair',7.9*s,3,167,.76,1.4,3.4)
        oval('shadow',3.4*s,9.5,164.4,2.35,.85,.83)
        oval('bone',3.4*s,9.72,164.5,1.62,.84,.33)
        oval('hair',3.26*s,10.47,164.55,.52,.33,.53)
        shell('hair',[(165.6,2*s,11,.65,.4),(166.4,3.4*s,10.5,2.45,.65),(166.68,4*s,10,1.7,.5)])
    shell('skin',[(160.6,0,11,1,.76),(161.5,0,11,1.78,2.8),(163,0,11,1.2,2),(167,0,11,.8,.56)])
    oval('shadow',0,10.85,158.7,2.85,.44,.49)
    oval('welt',0,11.21,158.8,2.7,.21,.12)
    if role=='nurse':
        oval('hair',0,-10,164,5,5,5)
        shell('bone',[(173,0,0,9.2,11.6),(179,0,0,10.6,10),(181,0,0,9,8)],16)
    elif role=='doctor':
        for side in [-1,1]:
            oval('hair',side*7,-3,163,3.2,7,11)
    elif role=='orderly':
        oval('shadow',0,8,155,5,2.7,1.3)
    for s,side in [(1,'L'),(-1,'R')]:
        bone = 'arm'+side
        shell('hide',[(z,x*s,0,w,w*1.09) for z,x,w in [(111,27,6),(117,27,7),(120,26,6.4),
              (132,24,7.8),(140,22,8),(144,21,7),(147,20,5),(148,19,2)]],16,.042)
        if s == 1:
            finish('body')
        bone = 'fore'+side
        shell('hide',[(z,28*s,0,w,w*1.14) for z,w in [(90,5),(92,6),(95,6.6),(97,5.8),
              (102,6.7),(109,7),(113,7.3),(117,5.8)]],16,.054)
        shell('welt',[(86,28*s,0,4.6,5),(92,28*s,0,5.6,6)])
        oval('skin',28*s,0,82,3,4.8,7)
        for i in range(4):
            oval('skin',28*s,-3+i*2,76 if s<0 else 80,1.3,1.14,4.6,8)
        oval('skin',26*s,4,82,1.6,2,4,8)
        for z in (87,88,89,90,91):
            w = 4.9+(z-87)*.2
            shell('welt',[(z,28*s,0,w,w+1),(z+.4,28*s,0,w+.25,w+1.25)],12)
        if s == 1:
            for i in range(5):
                oval('bone' if role=='family' else 'skin',28,0,81+i*1.3,3.44,5.3,1.5)
            for c,z,r,h in [('iron',68,3,24),('welt',65,4.4,7),('glass',64.5,3.9,.5)]:
                shell(c,[(z,25,0,r,r),(z+h,25,0,r,r)],16)
            for i in range(4):
                oval('bone' if role=='family' else 'skin',23,-3+i*2,81,1.55,1.1,3.5,8)
            for z in (65.5,67,68.5,70,73,74,75,88,89):
                r = 4.65 if z<72 else 3.2
                shell('iron',[(z,25,0,r,r),(z+.52,25,0,r,r)],16)
            finish('grip')
    finish('sleeve')
    oval('blood',-28,0,96,6.86,7.9,4)
    finish('injury')

# Bake local contact shadows into vertex colours. Ignore hidden intersections
# beyond the first hit so the raised arm does not cast a permanent long shadow.
from mathutils import Vector
from mathutils.bvhtree import BVHTree
import random
rng = random.Random(307)
points, polygons = [], []
for obj in rig.children:
    if obj.name != 'injury':
        polygons.extend([[len(points)+i for i in p.vertices] for p in obj.data.polygons])
        points.extend(v.co for v in obj.data.vertices)
tree = BVHTree.FromPolygons(points, polygons)
rays = [Vector((rng.gauss(0,1),rng.gauss(0,1),rng.gauss(0,1))).normalized() for _ in range(64)]
for obj in rig.children:
    mesh = obj.data
    attr = mesh.color_attributes.new(name='patina',type='BYTE_COLOR',domain='POINT')
    for v in mesh.vertices:
        n = v.normal
        origin = v.co+n*.001
        occ = 0
        for ray in rays:
            ray = ray if n.dot(ray)>0 else -ray
            hit = tree.ray_cast(origin,ray,.09)[3]
            if hit is not None:
                occ += 1-hit/.09
        shade = max(.13, 1-occ/40)*(.80+.17*n.z)*rng.uniform(.85,1.0)
        if role=='family' and obj.name=='injury':
            attr.data[v.index].color=(1,.024,.012,1)
        else:
            attr.data[v.index].color = (shade,shade,shade,1)

if role=='family':
    import runpy
    atlas=runpy.run_path(str(Path(__file__).with_name('zhou_atlas.py')))
    atlas['apply_atlas'](rig,Path(__file__).resolve().parents[2]/'frontend/src/night/art/family.png')

# Loop in place. X rotation is local to a +Z rest bone, toward the viewer.
for f in range(0,25,3):
    for side,sign in [('L',1),('R',-1)]:
        a = sign*sin(f*pi/12)
        for part,v in [('hip',-.48*a),('shin',.56*max(0,sign*cos(f*pi/12))),
                       ('arm',.29*a),('foot',-.12*a)]:
            b = rig.pose.bones[part+side]
            b.rotation_mode = 'XYZ'
            b.rotation_euler.x = v
            b.keyframe_insert('rotation_euler', frame=f)
rig.animation_data.action.name = 'walk'
scene.frame_start, scene.frame_end = 0,24
scene.frame_set(0)
def export_asset():
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_yup=True,
                              export_image_format='JPEG' if role=='family' else 'AUTO', export_jpeg_quality=96,
                              export_vertex_color='ACTIVE', export_animations=True, export_animation_mode='ACTIVE_ACTIONS',
                              export_force_sampling=True, export_frame_range=True)

    # Blender groups skins beneath the armature. Promote mesh nodes to scene
    # roots (identity bind transform) to satisfy NODE_SKINNED_MESH_NON_ROOT.
    import json, struct
    data = out.read_bytes()
    end = 20+struct.unpack_from('<I', data, 12)[0]
    doc = json.loads(data[20:end])
    parent = next(n for n in doc['nodes'] if n['name']=='zhou')
    assert set(parent)=={'children','name'}
    for i in parent['children'][:]:
        if 'skin' in doc['nodes'][i]:
            parent['children'].remove(i)
            doc['scenes'][0]['nodes'].append(i)
    doc['animations'][0]['name'] = 'walk'
    payload = json.dumps(doc,separators=(',',':')).encode()
    payload += b' '*(-len(payload)%4)
    out.write_bytes(data[:8]+struct.pack('<II',len(data)-end+20+len(payload),len(payload))+b'JSON'+payload+data[end:])


if preview:
    rig.data.pose_position='REST'
    rig.hide_set(True)
    for obj in rig.children:
        obj.select_set(False)
        if obj.name=='injury':
            obj.hide_set(True)
    print('triangles',sum(len(p.vertices)-2 for o in rig.children for p in o.data.polygons))
else:
    export_asset()
