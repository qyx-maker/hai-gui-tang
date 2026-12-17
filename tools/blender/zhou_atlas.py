"""Material pass for the 08cfb83 topology. Never edits positions, normals or weights."""
from math import atan2
import bpy
import numpy as np


def materials(source):
    # Use the reference sheet itself as an atlas, keeping the original texel grid.
    photo = bpy.data.images.load(str(source), check_existing=True)
    assert tuple(photo.size) == (1536, 1024)
    # Skin and cloth share a slot. G is roughness, B is metallic (zero).
    orm = bpy.data.images.new("zhou_orm", width=384, height=256, alpha=False)
    orm.colorspace_settings.name = 'Non-Color'
    pixels = np.zeros((256,384,4), dtype=np.float32)
    pixels[:,:,1] = .85
    pixels[:,:,3] = 1
    for l,t,r,b in [(236,10,352,157),(696,10,830,137),(1170,10,1280,128),
                    (468,460,522,565),(716,444,779,569)]:
        pixels[t//4:b//4,l//4:r//4,1] = .67
    orm.pixels.foreach_set(pixels[::-1].ravel())
    orm.pack()
    bpy.data.materials["glass"].name="untextured_lens"
    slots=[]
    for name,rough,metal in [('skin_cloth',.85,0),('leather',.5,0),('metal',.4,.82),('glass',.23,0)]:
        mat=bpy.data.materials.new(name)
        mat.use_nodes=True
        tree=mat.node_tree
        bs=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
        bs.inputs['Roughness'].default_value=rough
        bs.inputs['Metallic'].default_value=metal
        tex=tree.nodes.new('ShaderNodeTexImage')
        tex.location=(-600,250)
        tex.image=photo
        tree.links.new(tex.outputs['Color'],bs.inputs['Base Color'])
        if not slots:
            mask=tree.nodes.new('ShaderNodeTexImage')
            mask.location=(-900,-110)
            mask.image=orm
            channels=tree.nodes.new('ShaderNodeSeparateColor')
            channels.location=(-530,-130)
            tree.links.new(mask.outputs[0],channels.inputs[0])
            tree.links.new(channels.outputs[1],bs.inputs['Roughness'])
        slots.append(mat)
    return slots


def islands(mesh):
    # Disconnected garment panels have stable construction order.
    parent=list(range(len(mesh.vertices)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for e in mesh.edges:
        i,j=map(find,e.vertices)
        parent[max(i,j)]=min(i,j)
    ids={}
    return [ids.setdefault(find(v.index),len(ids)) for v in mesh.vertices]


def clamp(v,lo,hi):
    return min(max(lo,v),hi)


def interp(x,points):
    for (a,b),(c,d) in zip(points,points[1:]):
        if x<=c:
            return b+(d-b)*clamp((x-a)/(c-a),0,1)
    return points[-1][1]


def project(obj,i,normal,centre):
    # Lock projection for the entire polygon, including triangulated end caps.
    nx,ny,nz=normal
    cx,cy,cz=centre
    side=1 if cx>0 else -1
    view='front' if ny<0 else 'back'
    if abs(nx)>abs(ny)*1.28:
        view='side'
    cloth,leather,metal,glass=range(4)
    def crop(slot,region,u,v,sx,sy):
        return slot,region,lambda x,f,z:(u+sx*(x-cx),v-sy*(z-cz)-.18*(f+cy))

    if obj=='injury':
        return crop(cloth,'front',112,479,1.25,2)
    if obj=='body' and 62<=i<=90:
        def face(x,f,z):
            y=interp(z,[(153,146),(155,138),(158.31,125),(161,106),
                        (164.4,82),(166.2,71),(169,55),(173,35),(178,16)])
            return 295+interp(x,[(-9,-40),(-6,-32),(-3.3,-17),(0,0),(3.3,18),(6,32),(9,40)]),y
        if i in (88,89,90):
            if i==88 and cy>1:
                return cloth,'back',lambda x,f,z:(1228+4.6*x,clamp(16+(178-z)*4.6,20,109))
            if i!=88 or abs(cx)>6:
                return cloth,'side',lambda x,f,z:(clamp(783-f*2.7,760,804),clamp(19+(178-z)*3.4,27,69))
            return cloth,'front',lambda x,f,z:(295+x*3.5,clamp(16+(178-z)*3,21,39))
        if i in (63,64,65,70,71,72):
            return cloth,'side',lambda x,f,z:(clamp(781-4.6*f,769,790),clamp(91-5*(z-163),76,107))
        # Align iris with the eyeball instead of repeating the eyelid on it.
        if i in (67,74):
            return cloth,'front',lambda x,f,z:(295+side*17.5+(x-side*3.27)*3.5,82-(z-164.43)*3)
        if i in (66,73):
            return cloth,'front',lambda x,f,z:(295+side*17.5+(x-side*3.38)*5.8,82-(z-164.35)*3.5)
        if i in (77,81):
            return cloth,'front',lambda x,f,z:(295+5*x,70-(z-166.2)*3)
        if i!=62 or -cy>4.6:
            return cloth,'front',face
        if cy>4:
            return cloth,'back',lambda x,f,z:(1228-x*4.8,clamp(18+(178-z)*4.9,22,132))
        return cloth,'side',lambda x,f,z:(clamp(771-5.6*f,735,806),clamp(17+(178-z)*5.1,23,132))
    if obj=='body' and i<=14:
        if i not in (0,1,8):
            if view=='side':
                return leather,view,lambda x,f,z:(clamp(765-f*4,699,827),clamp(992-z*4.1,948,993))
            u=295+side*85 if view=='front' else 1229-side*78
            return leather,view,lambda x,f,z:(u+(x-side*10.7)*(3.7 if view=='front' else -3.7),clamp(993-z*4,952,993))
        def jeans(x,f,z):
            y=clamp(985-z*5.42,478,939)
            sep=(97-z)*.17
            if view=='side':
                return clamp(775-f*4.2,733,812),y
            offset=x*4.65+(side*sep if i else 0)
            return (295+offset if view=='front' else 1228-offset),y
        return cloth,view,jeans
    if obj=='body' and 40<=i<=47:
        if i>=46:
            return crop(metal if i==46 else leather,'front',282,258,3.2,3.1)
        if i<=42:
            return leather,'back',lambda x,f,z:(clamp(1300-(149-z)*3.09+(.73*x-9),1132,1295),clamp(172+(149-z)*4.5,172,428))
        return leather,'front',lambda x,f,z:(clamp(238+(149-z)*2.31+(.7*x+1),240,372),clamp(191+(149-z)*4.05,194,417))
    if obj=='body' and 48<=i<=61:
        if i>=57:
            return crop(leather,'front',405,511,2.4,3.6)
        if i in (52,55):
            return crop(metal,'side',716,464,3,3)
        return leather,'back',lambda x,f,z:(clamp(1126+(x-19)*2.2-(f-11)*2.65,1098,1153),
                                                   clamp(419+(95-z)*4.6,421,526))
    if obj=='body' and i!=94:
        if i==20:
            return cloth,'front',lambda x,f,z:(295+10*atan2(x,f),151+(158-z)*2.4)
        if i==21:
            return cloth,'front',lambda x,f,z:(295+2.12*x,clamp(333+(148-z)*2.95,333,436))
        if i in (91,92):
            view='back'
        if i in (93,23,32,28,29,30,37,38,39):
            return crop(metal,'front',316,352,.85,1.6)
        if i in (22,31):
            return cloth,'front',lambda x,f,z:(295+side*21+1.2*(x-cx),clamp(193+(148-z)*4.7,202,455))
        if i in (24,33):
            return cloth,'front',lambda x,f,z:(295+side*clamp(42+(abs(x)-7)*3.4,38,59),clamp(151+(151-z)*3,157,196))
        if 25<=i<=39:
            view='front'
        def jacket(x,f,z):
            y=clamp(161+(149-z)*5.28,170,468)
            # Keep the folded shoulder cap off the open neckline on the sheet.
            if z>142 and view=='front':
                return 295+side*(56+abs(x)*1.6),y
            if view=='side':
                return clamp(766-f*4.05,719,820),y
            if view=='back':
                return 1228-4.47*x,y
            # The real shirt and sling have separate meshes. Sample the
            # corresponding jacket panel instead of printing a second sling.
            u=295+4.52*x
            strap=229+(y-176)*.572
            if abs(u-strap)<17 and y<419:
                u=strap+(-20 if x<0 else 20)
            if abs(u-295)<21 and y>212:
                u=295+side*22
            return clamp(u,201,389),y
        return cloth,view,jacket

    if obj=='grip' and 7<=i<=17:
        return crop(glass if i==9 else metal,'front',406 if i==9 else 315,514 if i==9 else 366,.47,1.2)
    if (obj=='grip' and (i==6 or i>=18)) or (obj=='sleeve' and 2<=i<=7):
        return cloth,'side',lambda x,f,z:(clamp(748-f*3,731,761),clamp(460+(87-z)*6.3,457,538))
    if obj=='sleeve' and i==9:
        return cloth,'front',lambda x,f,z:(clamp(107+2.05*(x-31),95,119),clamp(441+(96-z)*3.2,443,492))
    if (obj=='sleeve' and i==8) or (obj=='grip' and 1<=i<=5):
        return crop(cloth,'side',767,428,1.4,1.7)
    def sleeve(x,f,z):
        y=clamp(190+(145-z)*4.12,201,407)
        local=abs(x)-interp(z,[(88,29),(113,27),(145,21)])
        if view=='side':
            return clamp(801-3*f,778,821),y
        offset=102+(y-190)*.306+local*3.17
        if view=='back':
            return 1228-side*offset,y
        return 295+side*offset,y
    return cloth,view,sleeve


def apply_atlas(rig,source):
    slots=materials(source)
    for obj in rig.children:
        mesh=obj.data
        ids=islands(mesh)
        assert max(ids)==dict(body=94, grip=26, sleeve=9, injury=0)[obj.name]
        mesh.materials.clear()
        for m in slots:
            mesh.materials.append(m)
        if obj.name!='injury':
            mesh.color_attributes.remove(mesh.color_attributes['patina'])
        layer=mesh.uv_layers.new(name='reference')
        mesh.calc_loop_triangles()
        triangles=[[] for _ in mesh.polygons]
        for tri in mesh.loop_triangles:
            triangles[tri.polygon_index].append(tuple(tri.loops))
        for poly in mesh.polygons:
            slot,region,uv=project(obj.name,ids[poly.vertices[0]],poly.normal,poly.center*100)
            poly.material_index=slot
            bounds=dict(front=(0,530),side=(650,860),back=(990,1470))[region]
            points={j:mesh.vertices[mesh.loops[j].vertex_index].co*100 for j in poly.loop_indices}
            chart={j:uv(v.x,-v.y,v.z) for j,v in points.items()}
            # Grazing faces and folded hems can project onto a single pixel
            # row. Unfold the whole polygon about the same sample on that view.
            for a,b,c in triangles[poly.index]:
                (x,y),(u,v),(r,t)=chart[a],chart[b],chart[c]
                area=abs((x-u)*(y-t)-(x-r)*(y-v))
                scale=(points[a]-points[b]).cross(points[a]-points[c]).length
                if area>=max(.0005,scale*.24):
                    continue
                normal=poly.normal
                right=normal.cross((0,0,1))
                if right.length<.1:
                    right=normal.orthogonal()
                right.normalize()
                up=normal.cross(right)
                center=poly.center*100
                px,py=uv(center.x,-center.y,center.z)
                radius=max((v-center).length for v in points.values())
                density=min(2.5,4/max(.001,radius))
                chart={j:(px+density*(v-center).dot(right),py-density*(v-center).dot(up))
                       for j,v in points.items()}
                break
            for j,(u,y) in chart.items():
                assert bounds[0]<u<bounds[1] and 0<y<1024,(obj.name,poly.index,region,u,y)
                layer.data[j].uv=(u/1536,1-y/1024)
