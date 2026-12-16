import * as T from 'three'
import { dress } from './dress'
import { Reflector } from 'three/addons/objects/Reflector.js'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { ink, sign, chart, dressing, random, stain, surface } from './surfaces'
import type { SceneState } from '../../types/game'

type Paint = T.Material | number
const PI=Math.PI
export function wardWorld(scene:T.Scene, camera:T.PerspectiveCamera, reduced:boolean, pages:string[][]) {
  scene.background=new T.Color(0x070e14)
  scene.fog=new T.FogExp2(0x0a181c,.089)
  const statics=new T.Group()
  scene.add(statics)
  const cube=new T.BoxGeometry(), rod=new T.CylinderGeometry(.5,.5,1,10)
  const colors=new Map<number,T.MeshPhongMaterial>()
  function paint(m:Paint) {
    if(typeof m!=='number') return m
    if(!colors.has(m)) colors.set(m,new T.MeshPhongMaterial({color:m,specular:0x12110d,shininess:18}))
    return colors.get(m)!
  }
  function panel(m:Paint,x:number,y:number,z:number,w:number,h:number,d:number,parent:T.Object3D=statics,geo:T.BufferGeometry=cube) {
    const mesh=new T.Mesh(geo,paint(m))
    mesh.scale.set(w,h,d);mesh.position.set(x,y,z)
    mesh.castShadow=mesh.receiveShadow=true
    parent.add(mesh)
    return mesh
  }
  function pipe(x:number,y:number,z:number,length:number,diam=.034,axis='y',parent:T.Object3D=statics,mat:Paint=iron) {
    const m=panel(mat,x,y,z,diam,length,diam,parent,rod)
    if(axis==='x') m.rotation.z=PI/2
    if(axis==='z') m.rotation.x=PI/2
    return m
  }
  function image(t:T.Texture,x:number,y:number,z:number,w:number,h:number,angle=0,parent:T.Object3D=statics,lit=false) {
    const attr={map:t,transparent:true,depthWrite:false}
    const mat=lit?new T.MeshBasicMaterial(attr):new T.MeshLambertMaterial(attr)
    const m=panel(mat,x,y,z,w,h,1,parent,new T.PlaneGeometry())
    m.castShadow=false;m.rotation.y=angle
    return m
  }
  function point(x:number,y:number,z:number,color:number,power:number,dist:number) {
    const light=new T.PointLight(color,power,dist,1.7)
    light.position.set(x,y,z);scene.add(light)
    return light
  }
  const wall=surface('wall'), floor=surface('floor'), metal=surface('metal'), cloth=surface('cloth')
  const shadow=surface('shade'), ceiling=surface('ceiling'), wood=surface('wood')
  const iron=new T.MeshPhongMaterial({map:metal,color:0xb8bcb4,shininess:52,specular:0x676b61})
  const oak=new T.MeshPhongMaterial({map:wood,color:0xb9afa2})
  const dark=0x26312e, enamel=0x809787
  const doorPaint=new T.MeshPhongMaterial({map:metal,color:0x8fae91,specular:0x1f251d,shininess:17})
  const white=new T.MeshBasicMaterial({color:0xfafff0})
  const amber=new T.MeshBasicMaterial({color:0xffcd82})
  function shade(x:number,y:number,z:number,w:number,d:number) {
    image(shadow,x,y,z,w,d).rotation.x=-PI/2
  }
  function room(x:number,z:number,w:number,d:number) {
    for(const [y,map] of [[0,floor],[3.25,ceiling]] as const){
      const t=map.clone();t.repeat.set(w/3.3,d/3.3)
      const m=panel(new T.MeshPhongMaterial({map:t,specular:y?0x11110e:0x434441,shininess:24}),x,y,z,w,d,1,statics,new T.PlaneGeometry())
      m.rotation.x=y?PI/2:-PI/2;m.castShadow=false
    }
    for(const dx of [-1,1]){
      const t=wall.clone();t.repeat.x=d/3.3
      const side=image(t,x+w/2*dx,1.625,z,d,3.25,-dx*PI/2)
      side.material.transparent=false;side.material.depthWrite=true
      panel(dark,x+dx*(w/2-.046),.94,z,.09,.125,d)
      panel(iron,x+dx*(w/2-.08),1.01,z,.045,.029,d)
      shade(x+dx*w/2,.006,z,1.25,d*2.3)
    }
  }
  room(0,7.25,3.3,8.5)
  room(0,-.5,9,7)
  function end(x:number,z:number,w:number,angle=0) {
    const t=wall.clone();t.repeat.x=w/3.3
    const m=image(t,x,1.625,z,w,3.25,angle)
    m.material.transparent=false;m.material.depthWrite=true
  }
  end(0,-4,9);end(0,11.5,3.3,PI)
  for(const side of [-1,1]){
    end(side*2.725,2.98,3.55,PI)
    end(side*1.3,3.02,.7)
    panel(iron,side*.957,1.23,3,.08,2.46,.19)
    for(const n of [0,1]) pipe(side*(1.35+n*.15),3.06,7.3,8.38,.065,'z')
    for(let i=0;i<6;i++)panel(dark,side*1.43,3.05,3.56+i*1.44,.38,.12,.042)
  }
  panel(0x788076,0,2.85,3,1.96,.8,.16)
  panel(dark,0,2.47,3,2.18,.13,.26)
  image(sign(['307   双人病室'],'#113f3e','#e9d7ac',6),0,2.73,3.09,1.48,.255,0,statics,true)
  const door=new T.Group();scene.add(door)
  panel(doorPaint,0,1.21,0,1.88,2.42,.102,door)
  for(const side of [1,-1]){
    panel(iron,0,.22,side*.057,1.81,.29,.02,door)
    panel(dark,0,1.78,side*.057,1.19,.53,.028,door)
    panel(0x244041,0,1.78,side*.078,1.08,.42,.015,door)
    for(let i=-5;i<=5;i++)panel(iron,i*.092,1.78,side*.088,.008,.42,.011,door)
    for(const x of [-.88,.88])panel(iron,x,1.207,side*.061,.026,2.37,.01,door)
    pipe(-.24,1.23,side*.122,.38,.046,'y',door)
    for(const y of [1.07,1.39])pipe(-.24,y,side*.095,.1,.026,'z',door)
  }
  image(sign(['轻  推'],'#d2c9ad','#333629'),.19,1.275,.057,.38,.128,0,door)
  // Corridor alcoves, worn bench, plumbing and the night cart.
  for(const s of [-1,1]) for(const z of s===-1?[5.4,10.25]:[8.95]){
    panel(dark,1.62*s,1.23,z,.07,2.46,1.48)
    panel(doorPaint,1.57*s,1.19,z,.056,2.38,1.34)
    panel(0x17201f,1.53*s,1.73,z,.04,.53,.6)
    panel(iron,1.49*s,1.03,z+.39,.1,.06,.27)
    image(sign([String(301+Math.round(z/2)+(s===1?1:0))],'#cac6a9','#254542',2),1.527*s,1.26,z,.28,.14,-s*PI/2)
  }
  for(let i=0;i<5;i++){
    panel(oak,-1.53+i*.102,.52,8.15,.092,.061,2)
    panel(oak,-1.55,.61+i*.093,8.15,.057,.082,2)
  }
  for(const z of [7.28,8.99])for(const x of [-1.51,-1.12])pipe(x,.25,z,.5,.055)
  shade(-1.3,.01,8.15,1.8,3.9)
  image(sign(['探视时间','15:00 — 17:00','请 保 持 安 静'],'#d2c998','#303c33',.9),-1.64,1.78,8.12,.79,.89,PI/2)
  image(sign(['内科病区','夜 间 禁 止 喧 哗'],'#21524b','#eee9ce',2.1),1.63,1.79,6,1.14,.54,-PI/2)
  image(sign(['←  安全出口'],'#11452e','#abffcf',4),0,2.5,11.46,.85,.22,PI,statics,true)
  for(const x of [.91,1.45])for(const z of [5.48,6.52]){
    pipe(x,.59,z,1,.034)
    pipe(x,.09,z,.054,.145,'x',statics,dark)
  }
  for(const y of [.3,.99]){
    panel(iron,1.18,y,6,.65,.044,1.19)
    for(const z of [5.42,6.58])panel(iron,1.18,y+.05,z,.66,.083,.02)
  }
  for(let i=0;i<5;i++){
    const z=5.7+.145*i
    pipe(1.14,.415,z,.21,.114,'y',statics,i%2?0x622e16:0xb3a581)
    pipe(1.14,.55,z,.07,.05)
  }
  shade(1.18,.009,6,1.76,2.56)
  const paper=chart(pages[0],false), notes=chart(pages[1],true)
  const clip=new T.Group();scene.add(clip)
  panel(oak,1.15,1.035,6,.42,.035,.56,clip)
  image(paper,1.15,1.057,6,.37,.51,0,clip).rotation.x=-PI/2
  panel(iron,1.15,1.062,5.77,.23,.034,.072,clip)
  const held=new T.Group()
  camera.add(held)
  panel(oak,0,0,0,.44,.603,.018,held)
  image(paper,0,0,.011,.419,.57,0,held,true)
  image(notes,0,0,-.011,.419,.57,PI,held,true)
  panel(iron,0,.269,0,.14,.048,.034,held)
  held.position.set(0,.005,-.67);held.visible=false
  const flicker=new T.MeshBasicMaterial({color:0xdeefda})
  function fluorescent(x:number,z:number,mat:T.Material){
    panel(dark,x,3.13,z,.4,.12,1.62)
    for(const offset of [-.094,.094])pipe(x+offset,3.054,z,1.53,.062,'z',statics,mat)
    for(const offset of [-.74,.74])panel(iron,x,3.04,z+offset,.4,.085,.078)
  }
  fluorescent(0,5.65,flicker);fluorescent(0,9.41,iron)
  fluorescent(0,1.72,white);fluorescent(-2.4,-2.12,iron)
  const overhead=point(0,2.78,5.65,0x91ffe1,4.25,5.37)
  point(.18,2.82,1.66,0xbbede3,3.6,5.8)
  point(0,2.56,10.98,0x87eebe,1.37,4)
  point(-1.01,2.32,3.67,0xff310b,2.55,3.38)
  const bloom=ink(128,128,c=>{
    const v=c.createRadialGradient(64,64,0,64,64,64)
    v.addColorStop(0,'white');v.addColorStop(.3,'#ffffff55');v.addColorStop(1,'#ffffff00')
    c.fillStyle=v;c.fillRect(0,0,128,128)
  })
  function halo(x:number,y:number,z:number,size:number,color:number,opacity:number){
    const glow=new T.Sprite(new T.SpriteMaterial({map:bloom,color,opacity,blending:T.AdditiveBlending,depthWrite:false}))
    glow.scale.set(size,size,1);glow.position.set(x,y,z);scene.add(glow)
    return glow
  }
  const bulb=panel(new T.MeshBasicMaterial({color:0xf55525}),-1.21,2.31,3.13,.24,.112,.138)
  bulb.castShadow=false
  halo(-1.21,2.31,3.24,.9,0xff4014,.46)
  halo(0,3.01,5.89,2.41,0xc3ffe7,.25)
  const warm=halo(3.04,1.32,-3.16,1.62,0xff9735,.57)
  scene.add(new T.HemisphereLight(0x88b5cb,0x283838,.27))
  // Rain runs down the outside of wired windows.
  const rain=surface('rain')
  const windows:T.PointLight[]=[]
  const shafts:T.Mesh[]=[]
  const shaftMap=ink(256,256,c=>{
    for(let i=0;i<256;i++){
      const a=Math.sin(Math.PI*i/256)**2
      const grad=c.createLinearGradient(0,0,0,256)
      grad.addColorStop(0,'#b9dbff');grad.addColorStop(1,'#648dc500')
      c.globalAlpha=a*(.72+random()*.28)
      c.fillStyle=grad;c.fillRect(i,0,1,256)
    }
  })
  const haze=new T.MeshBasicMaterial({map:shaftMap,transparent:true,opacity:.082,depthWrite:false,
    side:T.DoubleSide,blending:T.AdditiveBlending})
  for(const s of [-1,1]){
    const x=s*4.43
    for(let i=0;i<6;i++){
      const ray=panel(haze,s*2.46,1.47,-2.84+.65*i,.71,4.73,1,scene,new T.PlaneGeometry())
      ray.rotation.order='YXZ';ray.rotation.set(.95,s*PI/2,0)
      ray.castShadow=false;shafts.push(ray)
    }
    image(rain,x,1.95,-1.21,3.9,2.17,-PI/2*s,statics,true)
    for(let i=0;i<=6;i++)panel(dark,x-s*.04,1.95,-3.16+i*.65,.14,2.25,.046)
    for(const y of [.87,2.41,3.04])panel(dark,x-s*.05,y,-1.21,.15,.065,3.95)
    panel(enamel,x-s*.1,.86,-1.21,.35,.08,4.04)
    windows.push(point(x-s*.38,2.22,-1.29,0x69affd,s<0?7:4,6.1))
    for(let i=0;i<21;i++) panel(iron,x-s*.1,.4,-2.42+i*.075,.16,.72,.05)
    for(const y of [.13,.68])pipe(x-s*.1,y,-1.37,2.85,.064,'z')
  }
  const drips=new Float32Array(360*3)
  for(let i=0;i<drips.length;i+=3){
    drips[i]=i%2?4.41:-4.41;drips[i+1]=1+random()*2;drips[i+2]=-3.14+random()*3.8
  }
  const rainGeo=new T.BufferGeometry()
  rainGeo.setAttribute('position',new T.BufferAttribute(drips,3))
  scene.add(new T.Points(rainGeo,new T.PointsMaterial({size:.017,color:0x9bd6da,transparent:true,opacity:.43})))
  // Beds have sagged fabric and articulated rails, separate from the spreading stain.
  const green=new T.MeshPhongMaterial({map:cloth,color:0x63908b,side:T.DoubleSide,specular:0x0b1d18})
  const linen=new T.MeshPhongMaterial({map:cloth,side:T.DoubleSide,color:0xe4e6db})
  for(const s of [-1,1]){
    const x=1.95*s
    shade(x,.012,-2.33,2.78,4.28)
    panel(dark,x,.55,-2.33,1.12,.1,2.33)
    panel(linen,x,.683,-2.33,1.08,.22,2.24)
    const sheet=new T.PlaneGeometry(1.35,2.32,40,60)
    const pos=sheet.attributes.position
    for(let i=0;i<pos.count;i++){
      const a=pos.getX(i), b=pos.getY(i)
      pos.setXYZ(i,Math.min(.566,Math.max(-.566,a)),b,
        -.029*Math.cos(a*6)*Math.cos(b*1.72)+.013*Math.sin(a*34+b*12)+.009*Math.cos(a*24-b*15)
        +.011*random()-Math.max(0,Math.abs(a)-.535)*2.3)
    }
    sheet.computeVertexNormals()
    panel(linen,x,.814,-2.33,1,1,1,statics,sheet).rotation.x=-PI/2
    panel(linen,x,.893,-3.05,.97,.236,.58,statics,new T.SphereGeometry(.5,24,16))
    for (const z of [-3.49,-1.17]){
      const h=z< -2?1.27:1.02
      for(const sx of [-.53,.53]) {
        pipe(x+sx,h/2+.06,z,h-.12,.046)
        pipe(x+sx,.087,z,.055,.164,'x',statics,dark)
      }
      for (const dy of [0,-.15]) pipe(x,h+dy,z,1.1,.044,'x')
      for(let i=0;i<7;i++)pipe(x-.45+i*.15,(h+.56)/2,z,h-.56,.016)
    }
    image(sign([s<0?'17':'18'],'#ddd6b6','#162f26',1.5),x,.945,-1.117,.215,.15)
    const bx=3.03*s
    panel(enamel,bx,.46,-3.49,.64,.77,.61)
    panel(iron,bx,.873,-3.49,.705,.063,.68)
    for(let i=0;i<3;i++){
      panel(dark,bx,.22+i*.23,-3.172,.59,.214,.018)
      panel(enamel,bx,.22+i*.23,-3.155,.565,.195,.026)
      pipe(bx,.234+i*.23,-3.125,.18,.028,'x')
    }
    image(sign([s<0?'17   保 留':'18   留 观'],'#193e3d','#ede6c3',3.6),x,2.1,-3.979,.76,.211)
    pipe(x,1.876,-3.948,.46,.039,'x')
    for(const off of [-.16,.16])pipe(x+off,1.876,-3.88,.13,.066,'z')
  }
  const palm=image(stain(true),-2.39,1.45,-3.976,.44,.55,0,scene)
  const blood=image(stain(),-1.95,.87,-2.26,1.12,1.68,0,scene)
  blood.rotation.x=-PI/2
  const wraps=new T.Group();scene.add(wraps)
  const gauze=new T.MeshPhongMaterial({map:dressing(),shininess:5,specular:0x15120d})
  pipe(2.02,.099,-1.4,.152,.192,'x',wraps,gauze)
  for(const side of [-1,1]){
    for(let i=0;i<6;i++) pipe(2.02+side*(.077+.0008*i),.099,-1.4,.002,.185-i*.027,
      'x',wraps,i===5?dark:i%2?linen:0xad9371)
  }
  // The loose end has twisted onto its printed side.
  const tail=new T.PlaneGeometry(.15,.415,14,40)
  const winding=tail.attributes.position
  for(let i=0;i<winding.count;i++){
    const x=winding.getX(i),y=winding.getY(i)
    winding.setXYZ(i,x+.09*Math.cos(y*10),y,.016+.009*Math.sin(x*47+y*21)+.077*Math.max(0,y*5)**5)
  }
  tail.computeVertexNormals()
  panel(gauze,2.055,.015,-1.22,1,1,1,wraps,tail).rotation.x=-PI/2
  shade(2.025,.016,-1.34,.59,.61)
  // Bedside infusion stand and a loose tube.
  pipe(-1.08,1.02,-2.93,2.02)
  pipe(-1.08,.07,-2.93,.081,.33)
  pipe(-1.14,2.026,-2.93,.37,.025,'x')
  pipe(-1.08,1.62,-2.85,.29,.123,'y',statics,0x591508)
  pipe(-1.08,1.786,-2.85,.05,.087)
  pipe(-1.08,1.485,-2.85,.045,.136)
  pipe(-1.08,1.675,-2.85,.008,.13,'y',statics,0xf8c168)
  const tube=new T.CatmullRomCurve3([[-1.08,1.5,-2.85],[-1.17,.52,-2.76],[-1.26,.36,-2.33],[-1.385,.56,-1.86]].map(a=>new T.Vector3(...a)))
  panel(0xb58461,0,0,0,1,1,1,statics,new T.TubeGeometry(tube,32,.009,6,false))
  pipe(3.04,1.1,-3.48,.45,.055)
  pipe(3.04,.936,-3.48,.05,.32)
  panel(amber,3.04,1.314,-3.48,1,1,1,statics,new T.CylinderGeometry(.128,.238,.287,24))
  const lamp=point(3.04,1.21,-3.46,0xff9d4d,3.16,3.6)
  // A row of hooked cloths, a washbowl and scattered receipts catch the sidelight.
  for(let i=0;i<3;i++){
    const x=-3.66+i*.235
    pipe(x,1.97,-3.88,.2,.028,'z')
    const towel=new T.PlaneGeometry(.28,.69,18,14)
    const pos=towel.attributes.position
    for(let j=0;j<pos.count;j++){
      const a=pos.getX(j),b=pos.getY(j)
      pos.setXYZ(j,a*(.76-b),b,.022*Math.cos(a*68)+.035*b)
    }
    towel.computeVertexNormals()
    const t=panel(i===1?green:linen,x,1.66,-3.801,1,1,1,statics,towel)
    t.rotation.z=.08*i-.12
  }
  pipe(-3.03,.953,-3.48,.109,.414,'y',statics,linen)
  pipe(-3.03,1.012,-3.48,.014,.42,'y',statics,dark)
  for(let i=0;i<4;i++){
    panel(0xada58c,-.99+random()*.4,.012+i*.002,4.6+random()*1.27,.221,.002,.29).rotation.y=random()*2
  }
  // Storage cupboards and sink.
  for (const z of [1.55,2.25]){
    panel(0x32463f,-4.15,1.06,z,.61,2.12,.69)
    panel(enamel,-3.83,1.06,z,.034,2.01,.655)
    for(let i=0;i<6;i++)panel(dark,-3.808,1.64+i*.039,z,.017,.015,.4)
    pipe(-3.77,.98,z-.19,.245)
  }
  panel(enamel,4.1,.51,1.86,.7,1,1.55)
  panel(iron,4.1,1.03,1.86,.74,.052,1.58)
  pipe(4.05,1.052,1.97,.044,.55,'y',statics,dark)
  pipe(4.33,1.19,1.95,.35,.036)
  pipe(4.22,1.361,1.95,.24,.036,'x')
  dress(panel,pipe,image,iron,oak,linen)
  // Curtain pleats contract along the rail. Half open still hides both pillows.
  pipe(0,2.91,-2.06,3.8,.049,'z')
  panel(iron,0,.115,-2.01,.081,.23,3.84)
  const curtain=new T.Group()
  scene.add(curtain);curtain.position.z=-3.94
  const fabric=new T.PlaneGeometry(1,2.49,182,80)
  for(let i=0;i<fabric.attributes.position.count;i++){
    const a=fabric.attributes.position.getX(i)+.5,b=fabric.attributes.position.getY(i)
    fabric.attributes.position.setXYZ(i,.05*Math.sin(a*PI*26)+.016*Math.cos(b*2+a*7),b+.014*Math.sin(a*49),a)
  }
  fabric.computeVertexNormals()
  // A pressure mark follows the pleats. The cloth bows toward bed 18 with each breath.
  const pressure=stain(true,true)
  const mask=ink(128,128,c=>{
    c.filter='blur(3px)'
    c.drawImage(pressure.image as HTMLCanvasElement,0,0,128,128)
  })
  const pixels=(mask.image as HTMLCanvasElement).getContext('2d')!.getImageData(0,0,128,128).data
  mask.dispose()
  green.map=cloth.clone()
  green.map.repeat.set(2,1)
  const base=fabric.attributes.position.array.slice()
  const fabricMesh=panel(green,0,1.54,0,1,1,1,curtain,fabric)
  const printGeo=fabric.clone()
  const print=panel(new T.MeshBasicMaterial({map:pressure,side:T.BackSide,transparent:true,color:0x0d130f,depthWrite:false}),
    .003,1.54,0,1,1,1,curtain,printGeo)
  const weights:number[]=[]
  const uv=printGeo.attributes.uv
  for(let i=0;i<uv.count;i++){
    const u=uv.getX(i),v=uv.getY(i)
    uv.setXY(i,(.39-u)*6.9+.5,(v-.49)*4.08+.5)
    const mx=Math.floor(uv.getX(i)*128),my=Math.floor((1-uv.getY(i))*128)
    const finger=mx>=0 && mx<128 && my>=0 && my<128 ? pixels[(my*128+mx)*4+3]/255 : 0
    weights.push(.66*Math.exp(-((u-.39)**2*153+(v-.49)**2*51))+.48*finger)
  }
  fabricMesh.receiveShadow=true
  for(let i=0;i<=13;i++)pipe(0,2.846,i/13,.14,.019,'y',curtain)
  pipe(0,1.55,1,2.47,.04,'y',curtain)
  // A double-sided glass panel on a real swivel. The reflective face looks toward the beds.
  const swivel=new T.Group()
  scene.add(swivel);swivel.position.set(0,1.34,.07)
  for(const x of [-.758,.758]){
    pipe(x*.95,1.34,.07,.13,.067,'x')
    pipe(x,.854,.07,1.71,.047)
    pipe(x,.071,.07,.53,.052,'z')
  }
  const mirror=new Reflector(new T.PlaneGeometry(1.31,.95),{
    color:0xa2aaa3,textureWidth:512,textureHeight:384,multisample:0,clipBias:.001,
  })
  swivel.add(mirror)
  panel(0x333a32,0,0,-.048,1.416,1.067,.074,swivel)
  for(const side of [-1,1]){
    panel(iron,0,side*.497,0,1.4,.048,.062,swivel)
    panel(iron,side*.678,0,0,.048,.992,.062,swivel)
  }
  image(sign(['检查用镜'],'#876d47','#211d13',4),0,0,-.09,.5,.122,PI,swivel)
  const backlight=point(.53,1.57,-2.61,0xc2deaa,0,1.38)
  const beam=new T.SpotLight(0xffebca,6.8,11.6,.475,.69,.96)
  beam.position.set(.064,-.074,-.14)
  beam.target.position.set(0,0,-4)
  camera.add(beam,beam.target)
  beam.castShadow=true;beam.shadow.mapSize.set(512,512)
  beam.shadow.camera.near=.1;beam.shadow.normalBias=.018;beam.shadow.bias=-.0006
  const particles=new Float32Array(1650)
  for(let i=0;i<particles.length;i+=3) {
    particles[i]=random()*6-3;particles[i+1]=random()*3;particles[i+2]=random()*14-3
  }
  const specks=new T.Points(new T.BufferGeometry().setAttribute('position',new T.BufferAttribute(particles,3)),
    new T.PointsMaterial({color:0xa6a999,transparent:true,opacity:.27,size:.009}))
  scene.add(specks)

  // Batch the static surfaces by material to avoid a draw call per rail, tile or pipe.
  const batches=new Map<T.Material,T.BufferGeometry[]>()
  const originals=new Set<T.BufferGeometry>()
  for(const node of [...statics.children]){
    if (!(node instanceof T.Mesh) || node.material.transparent) continue
    const list=batches.get(node.material) ?? []
    node.updateMatrix()
    list.push(node.geometry.clone().applyMatrix4(node.matrix))
    originals.add(node.geometry)
    batches.set(node.material,list)
    statics.remove(node)
  }
  for (const [mat,list] of batches){
    const mesh=new T.Mesh(mergeGeometries(list),mat)
    mesh.castShadow=!(mat instanceof T.MeshBasicMaterial);mesh.receiveShadow=true
    statics.add(mesh)
    for(const geo of list)geo.dispose()
  }
  for(const geo of originals) if (geo!==cube && geo!==rod) geo.dispose()
  wall.dispose();floor.dispose();ceiling.dispose()

  let pain=1, initialized=false,storm=0
  function tick(s:SceneState['objects'],dt:number,t:number,torch:boolean,read:number,focus:boolean){
    const ease=(from:number,to:number,speed=5)=> !initialized || reduced ? to : T.MathUtils.damp(from,to,speed,dt)
    door.position.set(ease(door.position.x,s.door?-1.95:0),0,3)
    curtain.scale.z=ease(curtain.scale.z,[3.45,2.28,.38][Number(s.curtain)])
    swivel.rotation.y=PI
    swivel.rotation.x=ease(swivel.rotation.x,s.glass?0:-.57)
    mirror.visible=!!s.glass || swivel.rotation.x>-.56
    const sway=reduced?0:Math.sin(t*1.68)
    pain=ease(pain,s.glass || s.curtain===2 ? 0 : 1,1.4)
    const pulse=pain*(.72+.28*sway)
    const force=pulse*(s.curtain===0?1:.4)
    backlight.intensity=force*(s.lamp?.45:0)
    backlight.position.z=-3.94+.39*curtain.scale.z
    print.material.opacity=force*(s.lamp ? (torch?.24:.72) : .095)
    print.visible=force>.01
    if(!initialized || Math.abs(fabric.userData.force-force)>.009){
      for(let i=0;i<weights.length;i++){
        const strength=force*weights[i]
        const x=base[3*i]*(1-Math.min(.91,strength*1.87))+.116*strength
        fabric.attributes.position.setX(i,x);printGeo.attributes.position.setX(i,x)
      }
      fabric.userData.force=force
      fabric.attributes.position.needsUpdate=printGeo.attributes.position.needsUpdate=true
      fabric.computeVertexNormals()
    }
    // One soft sweep of distant lightning, with thunder delayed by the listener.
    const phase=t%29
    storm=reduced?0:Math.exp(-((phase-8)**2)/.38)
    windows.forEach((light,i)=>light.intensity=(i?4:7)*(1+storm*3.6))
    haze.opacity=.087+storm*.143
    for(const ray of shafts)ray.visible=Math.abs(camera.position.x)<4.23
    palm.rotation.z=.22*(1-pain)
    palm.position.y=1.36+.11*pain
    palm.scale.y=.7-.15*pain
    palm.material.opacity=.32+.68*pain
    blood.material.opacity=.19+.81*pain
    blood.scale.set(.71+pain*.4+sway*.023,1+pain*.65+sway*.035,1)
    warm.visible=!!s.lamp
    lamp.intensity=s.lamp?3.5:0
    amber.color.setHex(s.lamp?0xffcd82:0x382c1b)
    const fluctuation=reduced?1:1-.32*Math.pow(Math.max(0,Math.cos(t*.84)),32)*Math.abs(Math.sin(t*11))
    overhead.intensity=4.25*fluctuation
    flicker.color.setScalar(fluctuation)
    beam.visible=torch && !read
    // Do not overexpose close evidence when leaning in.
    beam.intensity=ease(beam.intensity,focus?2.1:4.68,10)
    held.visible=!!read;clip.visible=!read
    held.rotation.y=ease(held.rotation.y,read===2?PI:0,12)
    held.position.y=.005+.003*sway
    if(!reduced) {
      specks.position.x=Math.sin(.27*t)*.25
      for(let i=1;i<drips.length;i+=3)drips[i]=drips[i]<.92?3:drips[i]-dt*(.25+i%7*.12)
      rainGeo.attributes.position.needsUpdate=true
    }
    initialized=true
    return {pain,storm,sway}
  }
  return {tick,dispose() {
    mirror.dispose();beam.shadow.dispose()
    const materials=new Set<T.Material>()
    scene.traverse(item=>{
      if(item instanceof T.Mesh || item instanceof T.Points || item instanceof T.Sprite) {
        if(!(item instanceof T.Sprite))item.geometry.dispose()
        materials.add(item.material)
      }
    })
    for(const m of materials){
      if('map' in m && m.map instanceof T.Texture) m.map.dispose()
      m.dispose()
    }
  }}
}
