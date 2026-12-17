import * as T from 'three'
import {zhouActor,zhouHand} from './zhou'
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
  // The same cross sections carry cloth folds and the sheet's true front/back UVs.
  // Keep separate seam vertices: a triangle must never span the space between views.
  const wide=role==='family'||role==='orderly'
  const cx=f.face[0], offset=wide?1.12:1
  const white=0xd8d6c6
  function dress(parent:T.Object3D, rows:number[][], material:Paint, fold=.018, head=false){
    const geo=new T.BufferGeometry(),pos:number[]=[],uv:number[]=[],idx:number[]=[]
    const n=head?48:24
    for(const back of [false,true]){
      const start=pos.length/3
      for(const [i,row] of rows.entries()){
        const [h,w,d,z0,tx,ty,r]=row
        for(let j=0;j<=n;j++){
          const a=Math.PI*(j/n-.5)+(back?Math.PI:0)
          const k=1+fold*(Math.sin(a*13+h*9)+.46*Math.cos(a*19-h*10))
          const x=w*k*Math.sin(a)
          let z=z0+d*k*Math.cos(a)
          if(head&&!back){
            const hill=(u:number,v:number,sx:number,sy:number)=>Math.exp(-(((x-u)/sx)**2+((h-v)/sy)**2))
            z+=.024*hill(0,.028,.014,.021)+.011*hill(0,.053,.012,.036)+.006*hill(0,-.006,.032,.011)
            for(const side of [-1,1])z+=.007*hill(side*.042,.026,.03,.02)-.008*hill(side*.031,.054,.023,.012)
          }
          pos.push(x,h,z)
          uv.push((back?1224-(tx-cx)-r*Math.sin(a):tx+r*Math.sin(a))/1536,1-ty/1024)
          if(i&&j){
            const v=start+i*(n+1)+j
            idx.push(v-n-2,v-n-1,v,v-n-2,v,v-1)
          }
        }
      }
    }
    geo.setAttribute('position',new T.Float32BufferAttribute(pos,3))
    geo.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
    geo.setIndex(idx);geo.computeVertexNormals()
    return piece(parent,material,0,0,0,1,1,1,geo)
  }
  const base=joint(root,0,.91,0),torso=joint(base,0,0,0)
  const hem=role==='nurse'?-.119:-.047
  const trunk=[
    [hem,.224,.149,0,486],[.048,.209,.148,0,421],[.14,.185,.132,0,380],
    [.23,.176,.127,0,334],[.33,.19,.143,.008,285],[.421,.196,.132,0,243],
    [.499,.215,.108,-.014,204],[.53,.186,.092,-.01,188],[.559,.1,.079,-.003,166],[.58,.057,.058,0,155],
  ]
  dress(torso,trunk.map(([h,w,d,z,y])=>[h,w*offset,d*offset,z,cx,y,Math.min(w*527,wide?122:104)]),fabric)
  dress(torso,[[.503,.079,.075,0],[.56,.065,.058,0],[.64,.05,.057,.007],[.7,.057,.061,0]].map(r=>[...r,0,0,0]),skin,0)
  const head=joint(torso,0,.676,.021)
  const cranial=[[ -.077,.018,.033,.049,154],[-.065,.046,.061,.024,148],[-.044,.063,.079,.008,137],
    [-.021,.072,.09,0,125],[.002,.079,.097,-.004,113],[.022,.086,.102,-.007,102],
    [.032,.09,.103,-.009,96],[.044,.091,.104,-.01,89],[.057,.091,.105,-.01,82],
    [.07,.091,.106,-.01,75],[.09,.091,.104,-.012,65],[.116,.089,.093,-.014,51],
    [.144,.075,.082,-.019,36],[.166,.05,.057,-.022,24],[.176,.002,.003,-.025,20]]
  dress(head,cranial.map(([h,w,d,z,y])=>[h,w,d,z,cx,y+(role==='nurse'?5:0),w*536]),fabric,0,true)
  const hair=role==='orderly'?0x373431:0x221d1b
  piece(head,hair,0,.082,-.062,.093,.099,.072)
  for(const side of [-1,1]){
    piece(head,skin,.088*side,.028,-.007,.014,.032,.02)
    if(role==='doctor')piece(head,hair,.078*side,.044,-.053,.028,.114,.063).rotation.x=-.18
  }
  if(role==='nurse'){
    piece(head,hair,0,.006,-.131,.052,.047,.047)
    dress(head,[[.093,.103,.093,-.042],[.165,.116,.103,-.031],[.189,.087,.071,-.032],[.19,.001,.001,-.032]].map(r=>[...r,0,0,0]),white,0)
    for(let i=0;i<3;i++)piece(torso,0xb69055,.148+i*.012,.02,.115,.006,.041,.005)
  }
  if(role==='family'||role==='orderly'){
    const dir=role==='family'?-1:1
    piece(torso,0x524736,dir*.243,.025,0,.134,.213,.211,box)
    piece(torso,0x927954,dir*.243,.041,.109,.035,.048,.007,box)
  }
  const skirt=role==='doctor'||role==='orderly'
    ?dress(torso,[-.288,-.25,-.09,.056,.113].map(h=>[h,.233-h*.07,.16,.023,cx,454-h*538,113]),fabric,.026):null
  const limbs=[-1,1].map(side=>{
    const leg=joint(base,side*.108,0,0)
    const pant=(p:T.Group,rows:number[][])=>dress(p,rows.map(([h,w,d,y])=>[h,w,d,0,cx+side*64,y,Math.min(40,w*451)]),fabric,.029)
    pant(leg,[[-.465,.084,.085,723],[-.42,.087,.098,702],[-.386,.091,.102,685],
      [-.32,.084,.099,665],[-.21,.091,.103,617],[-.1,.1,.116,578],[.036,.104,.12,554]])
    const knee=joint(leg,0,-.419,0)
    pant(knee,[[-.414,.083,.095,944],[-.395,.093,.098,933],[-.367,.081,.089,924],
      [-.348,.077,.084,914],[-.201,.079,.089,825],[-.101,.087,.095,766],[.01,.084,.092,713]])
    knee.rotation.y=side*.11
    piece(knee,role==='nurse'?white:0x211f20,0,-.424,.047,.081,.048,.151)
    piece(knee,role==='nurse'?white:0x211f20,0,-.395,.014,.066,.052,.09)
    piece(knee,0x221e1b,0,-.463,.047,.082,.029,.154)
    const arm=joint(torso,side*(wide?.226:.201),.484,0)
    const cloth=(p:T.Group,rows:number[][])=>dress(p,rows.map(([h,w,y,x])=>[h,w,w*1.16,0,cx+side*x,y,Math.max(2,w*327)]),fabric,.034)
    cloth(arm,[[-.325,.062,341,134],[-.29,.068,325,132],[-.242,.069,301,126],[-.073,.074,226,105],
      [.011,.068,209,97],[.032,.052,203,91],[.045,.032,198,88],[.049,.001,198,88]])
    const elbow=joint(arm,0,-.299,0)
    cloth(elbow,[[-.27,.047,438,184],[-.24,.051,425,178],[-.214,.048,411,174],[-.12,.058,366,155],
      [-.058,.058,349,149],[-.02,.066,339,139],[.026,.058,326,133]])
    const hand=joint(elbow,0,-.266,0),glove=role==='family'&&side===1?white:skin
    piece(hand,glove,0,-.033,.005,.033,.069,.047)
    for(let i=0;i<4;i++)piece(hand,skin,0,-.096,.035-i*.02,.011,.044-(i===3?.01:0),.011).rotation.z=-side*.12
    piece(hand,glove,-side*.019,-.049,.045,.014,.042,.015).rotation.x=-.48
    return {leg,knee,arm,elbow}
  })
  const wound=piece(limbs[0].elbow,0x751008,0,-.207,0,.061,.073,.072)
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
      arm.rotation.z=(i?1:-1)*(.19+.022*Math.sin(t*1.1))
      arm.rotation.x=i && p.torch?-.48-torso.rotation.x-p.pitch*.6:.113-swing*.62
      elbow.rotation.x=i && p.torch?-1.01-p.pitch*.4:-.12
    })
    lens.visible=p.torch;light.intensity=p.torch?4:0
    light.position.set(.27,1.28-.56*low,.42)
    light.target.position.set(.2,1.28-.56*low+Math.sin(p.pitch)*3,.42+Math.cos(p.pitch)*3)
  }
  const rig={root,tick,dispose}
  return role==='family'?zhouActor(rig):rig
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
  const grip=wrap?zhouHand(root):undefined
  function tick(t:number,walking:boolean,on:boolean,use:number){
    grip?.tick(on)
    root.position.set(.259,-.207+(walking?.009*Math.sin(t*10):0)+use*.06,-.422-use*.13)
    root.rotation.set((on?0:-.42)+use*.31,.23,-.16)
  }
  return {tick,dispose(){grip?.release();dispose()}}
}
