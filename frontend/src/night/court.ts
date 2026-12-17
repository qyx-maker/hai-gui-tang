import * as T from 'three'
import {seamstress} from './seamstress'
import {Reflector} from 'three/addons/objects/Reflector.js'
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js'
import {ink,random,sign,surface} from '../lib/ward/surfaces'
import type {Shift} from './types'

type Paint=number|T.Material
const PI=Math.PI
export function court(scene:T.Scene,camera:T.PerspectiveCamera,reduced:boolean){
  scene.background=new T.Color(0x1c3043)
  scene.fog=new T.FogExp2(0x152637,.032)
  const fixed=new T.Group()
  const car=new T.Group(),trolley=new T.Group()
  scene.add(car,trolley)
  const cube=new T.BoxGeometry(),cyl=new T.CylinderGeometry(.5,.5,1,12)
  const colors=new Map<number,T.Material>()
  function box(m:Paint,x:number,y:number,z:number,w:number,h:number,d:number,group:T.Object3D=fixed,g:T.BufferGeometry=cube){
    if(typeof m==='number'&&!colors.has(m))colors.set(m,new T.MeshPhongMaterial({color:m,shininess:33,specular:0x343333}))
    const obj=new T.Mesh(g,typeof m==='number'?colors.get(m)!:m)
    obj.scale.set(w,h,d);obj.position.set(x,y,z)
    group.add(obj)
    return obj
  }
  const paint=(color:number)=>new T.MeshBasicMaterial({color})
  const dark=0x18201f,rail=0x4a514d, brass=0x76603c,red=0x8d2b19
  const iron=new T.MeshPhongMaterial({map:surface('metal'),specular:0x596366,color:0x849796})
  const wood=new T.MeshPhongMaterial({map:surface('wood'),color:0x93735a})
  const pale=new T.MeshPhongMaterial({map:surface('metal'),color:0xf2ebcc})
  const gold=paint(0xffd48d),scarlet=paint(0xfa4321),ice=paint(0xade0fc)
  const office=[0x142029,0x0e1821,0x1b2a30,0x373731,0x827157,0xffc686,0x6c8588].map(paint)
  const glowMap=ink(128,128,c=>{
    const a=c.createRadialGradient(64,64,0,64,64,64)
    a.addColorStop(0,'white');a.addColorStop(.23,'#fff6');a.addColorStop(1,'#fff0')
    c.fillStyle=a;c.fillRect(0,0,128,128)
  })
  function halo(x:number,y:number,z:number,color:number,w:number,opacity=.56){
    const sprite=new T.Sprite(new T.SpriteMaterial({map:glowMap,color,blending:T.AdditiveBlending,transparent:true,depthWrite:false,opacity}))
    sprite.position.set(x,y,z);sprite.scale.set(w,w,1);scene.add(sprite)
    return sprite
  }
  function light(x:number,y:number,z:number,color:number,power:number,radius:number){
    const bulb=new T.PointLight(color,power,radius,1.75)
    bulb.position.set(x,y,z);scene.add(bulb)
    return bulb
  }
  function mark(txt:string,x:number,y:number,z:number,w:number,h:number,angle=0,lit=false,parent:T.Object3D=fixed){
    const map=sign([txt],lit?'#ebd29f':'#d1c8a6',lit?'#6e2114':'#243835',w/h)
    const m=lit?new T.MeshBasicMaterial({map}):new T.MeshLambertMaterial({map})
    box(m,x,y,z,w,h,1,parent,new T.PlaneGeometry()).rotation.y=angle
  }
  function wire(points:number[][],r=.024,mat:Paint=dark){
    const line=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)))
    box(mat,0,0,0,1,1,1,fixed,new T.TubeGeometry(line,20,r,6))
  }
  const sky=new T.HemisphereLight(0x9ec3ec,0x45505b,.69)
  scene.add(sky)
  const moon=new T.DirectionalLight(0x9fcfff,.67)
  moon.position.set(-5,9,4);scene.add(moon)
  const torch=new T.SpotLight(0xffebc8,9,17,.47,.68,1.2)
  torch.position.set(.15,-.1,-.18);torch.target.position.z=-6
  camera.add(torch,torch.target)
  torch.castShadow=true;torch.shadow.mapSize.set(512,512)
  torch.shadow.bias=-.0007;torch.shadow.normalBias=.018
  // Paving and puddles. Rain-distorted reflections render at half resolution.
  const pavement=surface('floor')
  pavement.repeat.set(6,4)
  const mirror=new Reflector(new T.PlaneGeometry(31,22),{color:0x85878b,textureWidth:640,textureHeight:360,multisample:0,clipBias:.002})
  mirror.rotation.x=-PI/2;scene.add(mirror)
  const wet=ink(512,512,c=>{
    c.fillStyle='#fff';c.fillRect(0,0,512,512)
    for(let i=0;i<164;i++){
      const x=random()*512,y=random()*512
      const g=c.createRadialGradient(x,y,0,x,y,9+random()*29)
      g.addColorStop(0,'#000a');g.addColorStop(1,'#0000')
      c.fillStyle=g;c.fillRect(x-54,y-54,108,108)
    }
  })
  wet.colorSpace=T.NoColorSpace
  wet.wrapS=wet.wrapT=T.RepeatWrapping;wet.repeat.set(3,2)
  const floor=box(new T.MeshPhongMaterial({map:pavement,alphaMap:wet,color:0x888b87,transparent:true,
    shininess:26,specular:0x525d69,bumpMap:pavement,bumpScale:.08}),0,.006,0,31,22,1,scene,new T.PlaneGeometry())
  floor.rotation.x=-PI/2;floor.receiveShadow=true
  const wallTexture=surface('wall')
  wallTexture.repeat.x=8
  const wall=new T.MeshPhongMaterial({map:wallTexture,bumpMap:wallTexture,bumpScale:.09,color:0xbebeb2})
  const plaster=new T.MeshPhongMaterial({map:surface('ceiling'),color:0x898c86})
  const glass=ink(128,256,c=>{
    const roll=c.createLinearGradient(0,0,0,256)
    roll.addColorStop(0,'#635a47');roll.addColorStop(.4,'#fcf6ec');roll.addColorStop(1,'#5a4939')
    c.fillStyle=roll;c.fillRect(0,0,128,256)
    for(let i=0;i<400;i++){
      c.fillStyle=i%2?'#45362119':'#ffffff21'
      c.fillRect(random()*128,random()*256,random()*1.6,random()*45)
    }
  })
  for(const m of office)m.map=glass
  const north=paint(0x9ecad8),south=paint(0xf5bd70)
  north.map=south.map=glass
  for(const s of [-1,1]){
    const z=10.65*s
    for(let row=0;row<3;row++){
      const y=1.65+row*3.3
      box(row?plaster:wall,0,y,z,30,3.3,.5)
      box(iron,0,y+1.6,z-.27*s,30,.13,.33)
      for(let i=-5;i<=5;i++){
        const x=i*2.65, focus=row===2&&i===0
        if(!row && (!i || (i===2 && s===1)||(i===-2&&s===-1)))continue
        const tint=focus?(s===1?south:north):office[Math.floor(random()**2*office.length)]
        box(dark,x,y+.12,z-.29*s,2.02,1.99,.14)
        for(let col=-1;col<=1;col++){
          box(tint,x+col*.63,y+.12,z-.38*s,.59,1.82,.045)
          if(!focus&&random()>.5)box(rail,x+col*.63,y+.72,z-.42*s,.59,.54,.03)
        }
        if(!focus && random()<.62){
          const side=random()>.5?1:-1
          for(let j=0;j<6;j++){
            box(j%2?0x3b403b:0x4e4d42,x+side*(.9-j*.068),y+.11,z-(.46+j%2*.01)*s,.085,1.8,.052)
          }
          for(let j=0;j<3;j++){
            const height=.11+random()*.27
            box(dark,x-side*(.74-j*.154),y-.8+height/2,z-.46*s,.117,height,.11,fixed,cyl)
          }
        }
        box(dark,x,y+.54,z-.416*s,2,.052,.056)
        box(iron,x,y-.87,z-.39*s,2.14,.114,.37)
        if(focus){
          light(x,y,z-1.1*s,s===1?0xffb65c:0x75c8fb,10,6)
          halo(x,y,z-.63*s,s===1?0xff9a34:0x70caff,5,.29)
        }
      }
    }
    for(let i=-5;i<=5;i+=2){
      box(iron,i*2.65+1.28,4.96,z-.47*s,.111,10,.111,fixed,cyl)
      for(let j=0;j<6;j++)box(rail,i*2.65+1.28,j*1.58+.64,z-.47*s,.145,.068,.162)
    }
    // Entry canopy and paired locked doors.
    box(iron,0,3.08,s*9.43,5.4,.21,2.22)
    for(const dx of [-1,1]){
      box(wood,dx*.71,1.35,s*10.21,1.39,2.7,.17)
      box(office[3],dx*.71,1.75,s*10.09,1.16,1.52,.083)
      box(rail,dx*.71,1.93,s*10,1.18,.044,.05)
      box(brass,dx*.13,1.15,s*9.99,.036,.52,.04)
    }
    box(gold,0,2.92,s*9.23,1.24,.056,.27)
    halo(0,2.83,s*9.22,0xffbe73,2.9)
    light(0,2.55,s*9.22,0xffb668,7,6.1)
    mark(s===1?'市 第 二 人 民 医 院　·　住 院 部':'旧 病 案 楼　·　封 存',0,3.16,s*8.28,4.65,.48,s===1?PI:0,true)
    box(plaster,4,10.69,z+.8*s,4.6,1.6,3)
    box(iron,-6,10.78,z+.8*s,2.6,1.66,2.6,fixed,cyl)
    for(let j=0;j<3;j++)box(dark,-6,10.18+j*.6,z+.8*s,2.67,.08,2.67,fixed,cyl)
    wire([[-13,6.5,z],[0,5.86,z-.95*s],[13,5.9,z]])
    wire([[s*13,6,10],[s*9,5,1],[s*12,6,-10]])
    box(wall,14.48*s,1.7,0,.3,3.4,21)
    for(let j=-4;j<=4;j++){
      box(iron,14*s,1.7,j*2.34,.32,3.4,.2)
      box(office[1],14.29*s,1.97,j*2.34+1,.08,1.82,1.85)
      box(rail,14.22*s,2.32,j*2.34+1,.09,.044,1.85)
      box(rail,14.22*s,1.97,j*2.34+1,.09,1.82,.055)
    }
    box(iron,s*14,3.38,0,2.48,.2,21)
    for(let i=-2;i<=2;i++){
      box(gold,s*13,3.21,i*4,.14,.1,.37)
      halo(13*s,3.1,i*4,0xffad52,1.4,.29)
    }
    for(let i=0;i<16;i++){
      const y=3+random()*7
      box(office[0],s*(25+random()*4),y*.5,i*2-16,5,y,3)
    }
  }
  // Distinct exterior stations, all reachable from a single ground plane.
  const pulse=ink(512,256,c=>{
    c.fillStyle='#b8ced0';c.fillRect(0,0,512,256)
    c.strokeStyle='#6f8e9244'
    for(let i=0;i<512;i+=12){c.strokeRect(i,0,1,256);c.strokeRect(0,i,512,1)}
    c.fillStyle=c.strokeStyle='#102527';c.font='bold 36px serif';c.lineWidth=3
    for(const i of [0,1]){
      const y=i*110+68
      c.fillText(String(17+i),17,y+9);c.beginPath()
      for(let j=72;j<500;j++){
        const u=j%85
        c.lineTo(j,y+i*(.9*Math.sin(j*.3)-48*Math.exp(-((u-17)**2)/4)+19*Math.exp(-((u-23)**2)/5)-10*Math.exp(-((u-42)**2)/62)))
      }
      c.stroke()
    }
  })
  box(iron,-6,1.25,-9.27,2.24,2.5,.54)
  box(new T.MeshBasicMaterial({map:pulse}),-6,1.48,-8.987,1.64,.82,1,fixed,new T.PlaneGeometry())
  mark('北 楼　 /　 阅 片 窗',-6,2.18,-8.98,1.6,.28,0,true)
  light(-6,1.88,-8.12,0x8ec4e5,3.4,4)
  box(iron,6,1.33,9.36,1.4,2.67,.62)
  box(wood,6,1.07,8.97,1.57,.097,.41)
  box(dark,6,1.225,8.97,.46,.23,.33)
  box(dark,6,1.398,8.94,.63,.1,.115)
  for(const i of [-1,1])box(dark,6+i*.246,1.36,8.94,.146,.169,.19)
  wire([[6.28,1.37,8.81],[6.42,.63,8.6],[6.19,.4,8.58],[6.16,1.177,8.74]],.012)
  mark('南 楼　 /　 值 班 电 话',6,2.35,9.015,1.34,.27,PI,true)
  const led=paint(0xff2107)
  for(const i of [-1,1]){
    box(i===1?led:ice,6+i*.271,1.99,9,.131,.12,.1)
    mark(i===1?'17':'18',6+i*.271,1.795,9,.19,.115,PI,true)
  }
  light(6,2.56,8.45,0xffad63,4,4.8)
  const gate=new T.Group()
  scene.add(gate);gate.position.set(-13.28,0,3.83)
  for(let i=0;i<9;i++)box(wood,0,1.4,.13+i*.26,.34,2.8,.25,gate)
  for(const y of [.32,1.18,2.46])box(iron,.194,y,1.17,.07,.1,2.4,gate)
  const knocker=box(brass,.28,1.34,1.17,1,1,1,gate,new T.TorusGeometry(.163,.032,10,28))
  knocker.rotation.y=PI/2
  mark('探 视 登 记',.26,2.1,1.17,1.23,.34,PI/2,true,gate)
  const dawn=light(-13.76,1.49,5.6,0xffd3a0,0,7)
  const gap=box(paint(0xffe3b6),-13.74,1.4,5, .04,2.74,2.14,scene)
  box(wood,-13.28,1.53,-5,.32,1.49,2.33)
  for(let i=-1;i<=1;i++)mark(['接 线 表','住 院 部','值 班 须 知'][i+1],-13.07,1.5+i*.35,-5,1.35,.27,PI/2)
  box(iron,12.42,1,5,.94,2,1.39)
  mark('备 用 工 具',11.93,1.55,5,1.12,.27,-PI/2,true)
  box(dark,11.91,.92,5,.12,.34,.065)
  for(const side of [-1,1])light(12.18*side,2.56,4.6,0xffb36c,5.5,6)
  // Painted parking bay, eroded at the edges.
  for(const x of [4.16,7.84])for(let i=0;i<54;i++){
    if(random()>.13)box(0x948363,x,.013,-7.1+i*.113,.063+random()*.065,.006,.115)
  }
  for(const z of [6.85,-7.5])for(let i=-4;i<=4;i++){
    box(0x858476,i*.46,.014,z,.26,.006,.91)
  }
  // Rain shelter. The ambulance faces the centre, with an open service hatch.
  for(const x of [2.4,9.2])for(const z of [-6.8,-1.5])box(iron,x,1.65,z,.14,3.3,.14)
  box(iron,5.8,3.31,-4.15,7.36,.22,5.93)
  for(let i=0;i<14;i++)box(rail,2.23+i*.56,3.147,-4.15,.071,.15,5.9)
  box(gold,5.81,3.038,-2.19,1.31,.079,.204)
  mark('急 诊 转 运',5.81,3.23,-1.155,2.15,.38,0,true)
  light(5.8,2.67,-1.85,0xffc284,7.5,6)
  halo(5.8,2.98,-2,0xffbc62,2)
  car.position.set(6,0,-4.58)
  box(pale,0,.84,0,2.24,1,4.18,car)
  box(pale,0,1.61,-.28,2.186,1.04,3.64,car)
  box(pale,0,2.15,-.28,2.27,.12,3.68,car)
  box(0x14252a,0,1.69,1.76,2.08,.884,.067,car).rotation.x=-.51
  box(rail,0,.42,2.13,2.35,.21,.16,car)
  box(dark,0,.86,2.11,1.23,.331,.077,car)
  box(red,0,1.175,2.1,2.25,.1,.04,car)
  for(const s of [-1,1]){
    for(const z of [-1.39,1.32]){
      box(dark,s*1.071,.39,z,.768,.29,.768,car,cyl).rotation.z=PI/2
      box(iron,s*1.224,.39,z,.4,.058,.4,car,cyl).rotation.z=PI/2
    }
    box(gold,.84*s,.863,2.12,.31,.21,.08,car)
    box(red,1.134*s,1.18,0,.042,.119,4.12,car)
    for(let i=0;i<3;i++)box(0x1c343b,s*1.098,1.67,-1.46+1.18*i,.03,.65,1.04,car)
  }
  box(scarlet,0,2.33,.94,.25,.22,.25,car,cyl)
  mark('随车箱',6,.84,-2.397,.64,.2)
  trolley.position.set(11.96,0,-3)
  for(const x of [-.49,.49])for(const z of [-1,1]){
    box(iron,x,.61,z,.046,1.04,.046,trolley)
    box(dark,x,.106,z,.22,.075,.22,trolley,cyl).rotation.z=PI/2
  }
  box(rail,0,.64,0,1.05,.08,2.14,trolley)
  box(pale,0,.794,0,1.04,.225,2.13,trolley)
  for(const z of [-1,1])box(iron,0,1.15,z,1.05,.056,.056,trolley)
  box(red,-.55,.2,.81,.19,.065,.24,trolley)
  mark('转运床',-.548,.68,0,.76,.19,-PI/2,true,trolley)
  light(11.3,2.55,-3,0x99cbea,4.1,4.9)
  // Camphor tree, layered branch forks and wet leaves.
  const bark=new T.MeshLambertMaterial({map:surface('wood'),color:0x6c594b})
  box(iron,-3,.2,0,2.41,.41,2.41,fixed,cyl)
  box(bark,-3,.42,0,2.31,.05,2.31,fixed,cyl)
  wire([[-3,0,0],[-3.14,2,.13],[-2.91,4,0],[-3,6.3,.4]],.36,bark)
  const leaves=new T.PlaneGeometry()
  const twig=ink(256,256,c=>{
    for(let j=0;j<120;j++){
      const a=random()*Math.PI*2,d=Math.sqrt(random())*108
      c.fillStyle=['#385039','#192d21','#637350','#2e442d'][j%4]
      c.beginPath();c.ellipse(128+Math.cos(a)*d,128+Math.sin(a)*d,7+8*random(),4+random()*3,a+.65,0,Math.PI*2);c.fill()
    }
  })
  const branch=new T.MeshLambertMaterial({map:twig,alphaTest:.45,side:T.DoubleSide})
  for(let i=0;i<38;i++){
    const a=i*2.4,r=1+random()*2.32,x=Math.min(-1.4,-3+Math.cos(a)*r),z=Math.sin(a)*r,y=7.54-r*.68+random()*1.36
    wire([[-3,2.42+random()*2,0],[(x-3)/2,y-.96,z/2],[x,y,z]],.047+random()*.102,bark)
    for(let j=0;j<8;j++){
      box(branch,x+random()-.5,y+random()-.5,z+random()-.5,1.6,1.6,1,fixed,leaves)
        .rotation.set(random()*Math.PI,random()*Math.PI,random())
    }
  }
  box(wood,-3,.74,.65,.646,.72,.47)
  mark('失物招领',-3,.78,.895,.552,.152)
  for(let i=0;i<320;i++){
    const x=random()*25-12.5,z=random()*18-9
    box(i%2?0x635730:0x624225,x,.021,z,.085,.009,.171).rotation.y=random()*PI
  }
  // One draw per static material, even with hundreds of repeated facade details.
  const buckets=new Map<T.Material,T.BufferGeometry[]>()
  for(const item of fixed.children){
    if(!(item instanceof T.Mesh))continue
    item.updateMatrix()
    const geo=item.geometry.clone().applyMatrix4(item.matrix)
    const list=buckets.get(item.material)??[]
    list.push(geo.index?geo.toNonIndexed():geo)
    buckets.set(item.material,list)
  }
  for(const [m,list] of buckets){
    const mesh=new T.Mesh(mergeGeometries(list),m)
    mesh.receiveShadow=true;mesh.castShadow=!(m instanceof T.MeshBasicMaterial)
    scene.add(mesh)
  }
  const woman=seamstress(scene)
  const cloth=new T.MeshPhongMaterial({map:surface('cloth'),color:0x905853,side:T.DoubleSide})
  function curtain(w:number,h:number,x:number,y:number,z:number){
    const g=new T.PlaneGeometry(w,h,60,4)
    const pos=g.attributes.position
    for(let i=0;i<pos.count;i++)pos.setZ(i,.045*Math.sin(pos.getX(i)*32))
    g.computeVertexNormals()
    return box(cloth,x,y,z,1,1,1,scene,g)
  }
  const blind=curtain(1.9,1.82,0,8.365,-9.89)
  const cover=curtain(1.59,.94,11.36,1.03,-3)
  cover.rotation.y=-PI/2
  const lens=box(0x86b2b6,-.52,.87,0,.049,.92,1.56,trolley)
  const wound=box(new T.MeshPhongMaterial({color:0x670600,specular:0xab6d56,shininess:72}),0,.916,0,
    .26,.012,.68,trolley,new T.SphereGeometry(1,22,10))
  const drops=new Float32Array(2600*6)
  for(let i=0;i<drops.length;i+=6){
    drops[i]=random()*28-14;drops[i+1]=random()*12;drops[i+2]=random()*20-10
    drops[i+3]=drops[i]-.022;drops[i+4]=drops[i+1]+.19;drops[i+5]=drops[i+2]
  }
  const rain=new T.LineSegments(new T.BufferGeometry().setAttribute('position',new T.BufferAttribute(drops,3)),
    new T.LineBasicMaterial({color:0xa1c7ea,opacity:.28,transparent:true,depthWrite:false}))
  scene.add(rain)
  const call=halo(6.27,1.99,8.86,0xff3a19,1)
  const figure=new T.Group()
  scene.add(figure)
  const shadow=paint(0x19181a)
  function silhouette(g:T.Group,side:number){
    const shape=new T.Shape()
    shape.moveTo(-.18,0);shape.lineTo(-.21,.36);shape.bezierCurveTo(-.14,.58,-.27,.79,-.23,.98)
    shape.quadraticCurveTo(-.205,1.06,-.058,1.08);shape.lineTo(-.058,1.16)
    shape.lineTo(.08,1.16);shape.lineTo(.084,1.08)
    shape.bezierCurveTo(.32,1.03,.17,.85,.153,.61);shape.lineTo(.203,0)
    box(shadow,0,0,0,1,1,1,g,new T.ShapeGeometry(shape))
    box(shadow,side*.056,1.232,0,.215,.291,.126,g,new T.SphereGeometry(.5)).rotation.z=-side*.35
    box(shadow,-side*.232,.685,0,.101,.715,.091,g,new T.SphereGeometry(.5)).rotation.z=-side*.093
  }
  shadow.side=T.DoubleSide
  silhouette(figure,1)
  const arm=box(shadow,.232,.958,0,.12,.39,.11,figure,new T.SphereGeometry(.5))
  arm.rotation.z=.65
  box(shadow,.343,1.083,0,.085,.435,.095,figure,new T.SphereGeometry(.5)).rotation.z=-.24
  const hand=new T.Group()
  figure.add(hand);hand.position.set(.39,1.27,.099)
  const stain=paint(0x751110)
  box(stain,0,0,0,.203,.245,.058,hand,new T.SphereGeometry(.5))
  for(let i=0;i<5;i++){
    const h=[.132,.186,.213,.192,.103][i]
    box(stain,(i-2)*.052,i?h*.5+.07:.026,0,.041,h/2,.038,hand,new T.CapsuleGeometry(.5,1,5,9)).rotation.z=i?.18-i*.08:.8
  }
  const trails=Array.from({length:7},(_,i)=>box(stain,(i-3)*.028,0,-.02,.013,.11,.01,hand))
  const twin=new T.Group()
  scene.add(twin);twin.position.set(.42,7.54,-10.069)
  silhouette(twin,-1)
  const lip=paint(0x940f08)
  box(lip,0,1.18,.075,.08,.054,.015,twin,new T.SphereGeometry(.5))
  let fall=0
  function tick(t:number,dt:number,s:Shift['state'],on:boolean,other:boolean){
    const pulse=(Math.cos(t*4)+1)/2
    torch.visible=on
    led.color.setScalar(.035).r=s.stage===0||s.stage===5?.1+.87*pulse:.06
    call.material.opacity=led.color.r*.58
    woman(t,dt,s,camera,other,reduced)
    cover.visible=s.stage===4
    lens.visible=s.stage>=3
    lens.rotation.z=s.stage>=5?-.86:0
    wound.visible=s.stage>=1&&(!s.ending||s.ending==='repeat')
    wound.scale.x=.19+.16*pulse
    blind.visible=s.stage>=4
    blind.scale.x=T.MathUtils.damp(blind.scale.x,s.stage===4||s.ending==='repeat'?1:.047,4,dt)
    blind.position.x=.94*(1-blind.scale.x)
    north.color.setHex(other?0x321416:s.stage===3&&s.dark?0x31434b:s.traced?0xfbd4a8:0x9ecad8)
    south.color.setHex(other?0x96c0cf:s.released?0xf4e9cb:0xda9654)
    // Only a player standing west of the centreline sees the raised hand.
    figure.visible=other || (camera.position.x<1 && !s.ending && s.stage<7) || s.ending==='repeat'
    twin.visible=camera.position.x<1 && (s.stage>=5 || (s.stage===3 && camera.position.y<1.06))
    figure.position.set(-.27,7.54,-10.073)
    const cycle=t%5
    hand.rotation.x=reduced?0:(cycle<.21||cycle>.39&&cycle<.59||cycle>.91&&cycle<1.8?-.58:0)
    hand.position.y=1.27-(twin.visible?.068:0)
    const free=s.ending==='witness'
    gate.rotation.y=T.MathUtils.damp(gate.rotation.y,free?1.38:s.stage>=2?.056:0,2,dt)
    gap.visible=free
    dawn.intensity=T.MathUtils.damp(dawn.intensity,free?24:0,1.6,dt)
    knocker.rotation.x=s.stage===7&&!reduced?Math.max(0,Math.sin(t*3))**18*.55:0
    fall=T.MathUtils.damp(fall,(s.stage>=1&&!s.ending) || s.ending==='repeat'?1:0,1.1,dt)
    trails.forEach((trail,i)=>{
      trail.visible=fall>.04
      trail.scale.y=fall*(.55+.38*Math.sin(i*11))
      trail.position.y=-.072-trail.scale.y/2
    })
    if(s.ending)led.color.setHex(s.ending!=='repeat'?0x080606:0xff3613)
    trolley.position.z=T.MathUtils.damp(trolley.position.z,s.released?-2.69:-3,5,dt)
    const flash=reduced||other?0:Math.exp(-((t%25-12)**2)/.19)
    moon.intensity=other?.27:.65+flash*2
    sky.color.setHex(other?0xdca390:s.ending && s.ending!=='repeat'?0xfab776:0x9ec3ec)
    sky.intensity=T.MathUtils.damp(sky.intensity,s.ending?2.4:.69,1.2,dt)
    if(!other && !reduced){
      for(let i=0;i<drops.length;i+=6){
        const roof=drops[i]>2.2&&drops[i]<9.45&&drops[i+2]>-7&&drops[i+2]<-1.2
        drops[i+1]-=dt*(6+i%5)
        if(drops[i+1]<(roof?3.4:0))drops[i+1]=12
        drops[i+4]=drops[i+1]+.19
      }
      rain.geometry.attributes.position.needsUpdate=true
    }
    return flash
  }
  function dispose(){
    mirror.dispose();torch.shadow.dispose()
    const mats=new Set<T.Material>()
    scene.traverse(item=>{
      if(item instanceof T.Mesh || item instanceof T.LineSegments || item instanceof T.Sprite){
        if(!(item instanceof T.Sprite))item.geometry.dispose()
        mats.add(item.material)
      }
    })
    for(const mat of mats){
      for(const tex of Object.values(mat))if(tex instanceof T.Texture)tex.dispose()
      mat.dispose()
    }
  }
  return {tick,dispose}
}
