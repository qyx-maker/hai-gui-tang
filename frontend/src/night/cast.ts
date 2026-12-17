import * as T from 'three'
import type {Role,Pose} from './types'

// Reference-sheet UVs and silhouettes. The game controller only needs tick/dispose,
// so a skinned GLB can replace this rig without changing the networked pose.
const forms={
  doctor:{height:1.72,coat:0xebe4d7,cuff:0x7c8992,face:[308,88,55,73],body:[171,462]},
  nurse:{height:1.61,coat:0x98accc,cuff:0xd3d0c8,face:[319,98,51,71],body:[171,508]},
  family:{height:1.78,coat:0x584332,cuff:0x45201a,face:[304,88,58,72],body:[173,465]},
  orderly:{height:1.66,coat:0x354058,cuff:0x987757,face:[305,90,60,75],body:[174,470]},
}
type Paint=number|T.Material
function parts(root:T.Object3D){
  const colors=new Map<number,T.Material>()
  const sphere=new T.SphereGeometry(1,14,10), box=new T.BoxGeometry()
  function piece(parent:T.Object3D,color:Paint,x:number,y:number,z:number,w:number,h:number,d:number,g:T.BufferGeometry=sphere){
    if(typeof color==='number' && !colors.has(color))colors.set(color,new T.MeshPhongMaterial({color,specular:0x181818}))
    const m=new T.Mesh(g,typeof color==='number'?colors.get(color)!:color)
    m.scale.set(w,h,d);m.position.set(x,y,z);parent.add(m)
    return m
  }
  function joint(parent:T.Object3D,x:number,y:number,z:number){
    const pivot=new T.Group();parent.add(pivot);pivot.position.set(x,y,z);return pivot
  }
  function dispose(){
    root.removeFromParent()
    const materials=new Set<T.Material>()
    root.traverse(n=>{if(n instanceof T.Mesh){n.geometry.dispose();materials.add(n.material)}})
    for(const m of materials){
      if(m instanceof T.MeshPhongMaterial)m.map?.dispose()
      m.dispose()
    }
  }
  return {piece,joint,box,dispose}
}

export function actor(role:Role, pose:Pose){
  const root=new T.Group(), {piece,joint,box,dispose}=parts(root)
  const f=forms[role],skin=0xb7896f
  const sheets=import.meta.glob('./art/*.png',{eager:true,import:'default'}) as Record<string,string>
  const sheet=new T.TextureLoader().load(sheets['./art/'+role+'.png'])
  sheet.colorSpace=T.SRGBColorSpace
  const fabric=new T.MeshPhongMaterial({map:sheet,specular:0x101010})
  const white=0xe6dfcd,shoes=role==='nurse'?white:0x211f20
  // Front and rear have separate regions on the same unmodified three-view sheet.
  function shell(face:boolean){
    const g=new T.SphereGeometry(1,36,24),pos=g.attributes.position,uv=g.attributes.uv
    for(let i=0;i<pos.count;i++){
      const x=pos.getX(i),y=pos.getY(i),z=pos.getZ(i)
      const [cx,cy,rx,ry]=f.face
      const tx=face?cx+x*rx:cx+x*109
      const ty=face?cy-y*ry:f.body[0]+(1-y)*.5*(f.body[1]-f.body[0])
      uv.setXY(i,(z>0?tx:1224-(tx-cx))/1536,1-ty/1024)
      if(face)pos.setXYZ(i,x*(1+Math.min(y,0)*.22),y,z+(z>.88?.13*Math.exp(-x*x*95-y*y*50):0))
      else{
        const k=Math.pow(Math.max(.02,1-y*y),-.34)
        pos.setXYZ(i,x*k*(1+.11*y),y,z*k)
      }
    }
    g.computeVertexNormals()
    return g
  }
  // Flatten the knee, ankle and sleeve ends. Keep broader shoulders than wrists.
  function cloth(top:number,bottom:number){
    const g=new T.SphereGeometry(1,18,18),pos=g.attributes.position
    for(let i=0;i<pos.count;i++){
      const y=pos.getY(i),k=Math.pow(Math.max(.001,1-y*y),-.427)*(bottom+(top-bottom)*(y+1)/2)
      pos.setXYZ(i,pos.getX(i)*k,y,pos.getZ(i)*k)
    }
    g.computeVertexNormals()
    return g
  }
  function garment(g:T.BufferGeometry,x0:number,y0:number,x1:number,y1:number,r:number){
    const pos=g.attributes.position,uv=g.attributes.uv
    for(let i=0;i<pos.count;i++){
      const a=(1-pos.getY(i))*.5
      uv.setXY(i,(x0+(x1-x0)*a+pos.getX(i)*r)/1536,1-(y0+(y1-y0)*a)/1024)
    }
    return g
  }
  const thigh=cloth(1.14,.86),calf=cloth(1.14,.97),sleeve=cloth(1.09,.86),cuff=cloth(1,.8)
  garment(thigh,f.face[0]-56,557,f.face[0]-63,723,32)
  garment(calf,f.face[0]-63,723,f.face[0]-68,929,27)
  garment(sleeve,214,212,183,role==='nurse'?300:327,20)
  garment(cuff,role==='family'?166:170,339,129,437,14)
  const base=joint(root,0,.91,0), torso=joint(base,0,0,0)
  piece(torso,fabric,0,.264,0,role==='family'||role==='orderly'?.235:.203,.328,.138,shell(false))
  piece(torso,skin,0,.614,0,.058,.109,.054)
  const head=joint(torso,0,.713,.014)
  piece(head,fabric,0,.045,0,.099,.137,.112,shell(true))
  piece(head,0x211e1c,0,.14,-.02,.104,.058,.108)
  if(role==='doctor')piece(head,0x23201f,0,.031,-.055,.112,.145,.092)
  if(role==='nurse'){
    piece(head,white,0,.161,-.042,.209,.07,.153,box).rotation.x=-.35
    piece(head,0x211d1c,0,.01,-.136,.052,.048,.048)
    for(let i=0;i<3;i++)piece(torso,0xc19851,.17,.065,.094,.008,.048,.008)
    piece(torso,0x98accc,0,-.046,0,.211,.119,.144,cloth(.94,1.09))
  }
  if(role==='family')piece(torso,0x61513b,-.24,.03,0,.143,.215,.226,box)
  if(role==='orderly')piece(torso,0x504539,.23,.015,0,.12,.204,.136,box)
  for(const side of [-1,1]){
    piece(head,skin,.094*side,.032,.001,.015,.027,.016)
    piece(torso,f.coat,side*.132,.482,-.021,.098,.075,.086)
  }
  const skirt=role==='doctor'||role==='orderly'
    ?piece(torso,role==='doctor'?f.coat:0x655941,0,-.068,.039,.229,.25,.147,shell(false)):null

  const limbs=[-1,1].map(side=>{
    const leg=joint(base,side*.106,0,0)
    piece(leg,fabric,0,-.211,0,.097,.273,.106,thigh)
    const knee=joint(leg,0,-.419,0)
    piece(knee,fabric,0,-.193,0,.084,.253,.088,calf)
    piece(knee,shoes,0,-.426,.046,.079,.063,.15)
    const arm=joint(torso,side*.201,.494,0)
    arm.rotation.z=side*.136
    piece(arm,fabric,0,-.133,0,.074,.2,.083,sleeve)
    const elbow=joint(arm,0,-.3,0)
    piece(elbow,fabric,0,-.11,0,.061,.18,.065,cuff)
    piece(elbow,role==='family'&&side===1?white:skin,0,-.3,.005,.043,.09,.036)
    return {leg,knee,arm,elbow}
  })
  const wound=piece(limbs[0].elbow,0x751008,0,-.207,0,.061,.073,.063)
  piece(limbs[1].elbow,0x373b3c,0,-.31,.027,.043,.043,.144)
  const lens=piece(limbs[1].elbow,new T.MeshBasicMaterial({color:0xffe9c4}),0,-.31,.16,.035,.035,.018)
  const light=new T.SpotLight(0xffeacc,3,6,.42,.72)
  root.add(light,light.target)
  root.scale.setScalar(f.height/1.83)
  root.position.set(pose.x,0,pose.z)
  let stride=0,low=0
  function tick(p:Pose,dt:number,hurt:number,t:number){
    const damp=(x:number,y:number)=>T.MathUtils.damp(x,y,13,dt)
    const d=Math.hypot(p.x-root.position.x,p.z-root.position.z)
    root.position.x=damp(root.position.x,p.x);root.position.z=damp(root.position.z,p.z)
    root.rotation.y+=Math.atan2(Math.sin(p.yaw+Math.PI-root.rotation.y),Math.cos(p.yaw+Math.PI-root.rotation.y))*(1-Math.exp(-dt*16))
    low=damp(low,+p.low)
    stride+=Math.min(.25,d)*dt*52
    const step=Math.sin(stride)*Math.min(.48,d*3)
    base.position.y=.91-.46*low+Math.abs(step)*.052
    torso.rotation.x=.46*low+.07+Math.sin(t*1.7)*.012
    head.rotation.x=-p.pitch*.8-torso.rotation.x
    if(skirt)skirt.rotation.x=-1.35*low
    wound.visible=!!hurt
    limbs.forEach(({leg,knee,arm,elbow},i)=>{
      const swing=i?step:-step
      leg.rotation.x=-1.06*low+swing
      knee.rotation.x=2.12*low+Math.max(0,-swing)*.55
      arm.rotation.x=i && p.torch?-.57-torso.rotation.x-p.pitch*.6:-swing*.62
      elbow.rotation.x=i && p.torch?-1.01-p.pitch*.4:-.12
    })
    lens.visible=p.torch;light.intensity=p.torch?4:0
    light.position.set(.27,1.28-.56*low,.42)
    light.target.position.set(.2,1.28-.56*low+Math.sin(p.pitch)*3,.42+Math.cos(p.pitch)*3)
  }
  return {root,tick,dispose}
}

export function hands(camera:T.Camera,role:Role){
  const root=new T.Group(),{piece,dispose}=parts(root)
  camera.add(root)
  root.scale.setScalar(.81)
  const f=forms[role], wrap=role==='family', skin=wrap?0xd7c19c:0xb38773
  piece(root,f.coat,.068,-.088,.122,.072,.072,.16).rotation.y=.3
  piece(root,f.cuff,.033,-.052,.034,.06,.058,.074)
  piece(root,skin,0,-.02,0,.044,.045,.069)
  const metal=new T.MeshPhongMaterial({color:0x343935,shininess:81,specular:0x9b9d99})
  function ring(z:number,r:number,h:number,paint:Paint){
    piece(root,paint,0,.005,z,1,1,1,new T.CylinderGeometry(r,r,h,20)).rotation.x=Math.PI/2
  }
  ring(-.034,.034,.237,metal);ring(-.131,.049,.075,metal)
  for(let i=0;i<4;i++){
    ring(-.165+i*.012,.05,.005,0x191e1f)
    piece(root,skin,-.012,-.02,.014-i*.021,.037,.024,.012)
  }
  piece(root,wrap?0xd3bc98:skin,.022,.026,-.023,.022,.016,.046)
  function tick(t:number,walking:boolean,on:boolean,use:number){
    root.position.set(.259,-.207+(walking?.009*Math.sin(t*10):0)+use*.06,-.422-use*.13)
    root.rotation.set((on?0:-.42)+use*.31,.23,-.16)
  }
  return {tick,dispose}
}
