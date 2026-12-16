import * as T from 'three'
import { clock, damp, ink, random, reflection, register, sign } from './surfaces'

type Paint = T.Material | number
type Panel = (m:Paint,x:number,y:number,z:number,w:number,h:number,d:number,parent?:T.Object3D,geo?:T.BufferGeometry)=>T.Mesh
type Pipe = (x:number,y:number,z:number,len:number,diam?:number,axis?:string,parent?:T.Object3D,m?:Paint)=>T.Mesh
type Decal = (t:T.Texture,x:number,y:number,z:number,w:number,h:number,angle?:number,parent?:T.Object3D,lit?:boolean)=>T.Mesh<T.BufferGeometry,T.Material>

// Stationary props use the same material batches as the architecture.
export function dress(panel:Panel,pipe:Pipe,image:Decal,iron:Paint,oak:Paint,linen:Paint){
  const half=Math.PI/2, dark=0x25312f, brick=0x752b1a, cream=0xd8cca4
  const leak=damp(), moon=reflection(true), gleam=reflection(false)
  function wire(points:number[][],width=.013,mat:Paint=dark){
    const curve=new T.CatmullRomCurve3(points.map(p=>new T.Vector3(...p)))
    panel(mat,0,0,0,1,1,1,undefined,new T.TubeGeometry(curve,28,width,6,false))
  }
  for(const s of [-1,1]){
    image(leak,s*1.644,2.35,s<0?6.15:4.63,3.15,1.82,-s*half)
    image(leak,s*3.12,2.24,-3.988,2.72,2.05)
    const patch=image(moon,s*2.43,.019,-1.18,3.94,4.55,-s*half,undefined,true)
    patch.rotation.order='YXZ';patch.rotation.x=-half
    ;(patch.material as T.MeshBasicMaterial).color.setHex(0x74bff2)
    patch.material.opacity=.41;patch.material.blending=T.AdditiveBlending
    for(let i=0;i<3;i++){
      const x=s*(1.28+i*.055)
      wire([[x,3.09,8.1],[x*.91,2.86-i*.092,6.28],[x*.95,2.83-i*.072,5.49],[x,3.11,4.47]],.011)
    }
    for(let i=0;i<4;i++){
      panel(iron,s*1.58,.88,3.54+i*1.18,.12,.134,.058)
      panel(dark,s*1.55,.81,3.54+i*1.18,.12,.06,.058)
    }
  }
  const wet=image(gleam,0,.009,6.86,1.91,5.42,0,undefined,true)
  wet.rotation.x=-half;wet.material.opacity=.38;wet.material.blending=T.AdditiveBlending
  // Discoloured wheel marks and wet scuffs break up the floor between lights.
  const tracks=ink(384,1024,c=>{
    for(let i=0;i<1024;i++){
      c.fillStyle='rgba(9,12,8,'+random()*.52+')'
      for(const x of [68,314])c.fillRect(x+Math.sin(i*.005)*31,i,random()*15,1)
    }
    for(let i=0;i<210;i++){
      c.fillStyle='#100e0c41';c.fillRect(random()*384,random()*1024,random()*2,random()*40)
    }
  })
  image(tracks,.56,.006,7.85,.95,6).rotation.x=-half
  // A battered clock and a board of overlapping notices above the waiting bench.
  pipe(-1.55,2.34,4.1,.145,.53,'x',undefined,dark)
  image(clock(),-1.472,2.34,4.1,.5,.5,half)
  panel(oak,1.61,1.74,7.32,.053,1.19,1.26)
  const form=register()
  image(form,1.574,1.76,7.51,.66,.92,-half).rotateZ(.038)
  for(let i=0;i<5;i++){
    const z=6.95+random()*.24,y=1.48+random()*.57
    image(i%2?form:sign(['通 知','周日停诊'],'#ddd0a2','#7a342a',.78),1.565-i*.004,y,z,.28,.37,-half).rotateZ(random()*.32-.16)
    pipe(1.53,y+.15,z,.037,.022,'x',undefined,brick)
  }
  // Last round of tea, folded newsprint, abandoned medicine tray.
  function flask(x:number,y:number,z:number){
    pipe(x,y+.178,z,.35,.174,'y',undefined,brick)
    for(const k of [.022,.27,.32,.356])pipe(x,y+k,z,.018,.18)
    pipe(x,y+.39,z,.072,.107)
    wire([[x,y+.29,z],[x+.13,y+.28,z],[x+.13,y+.124,z],[x,y+.12,z]],.015,iron)
  }
  flask(-1.33,.55,7.54)
  flask(-3.29,.91,-3.65)
  for(let i=0;i<3;i++){
    const m=image(form,-1.31,.559+i*.003,8.15,.31,.46)
    m.rotation.x=-half;m.rotateZ(-.24+i*.13)
  }
  for(let i=0;i<3;i++){
    const x=.992+i*.135
    pipe(x,1.13,5.55,.222,.11,'y',undefined,i?brick:cream)
    pipe(x,1.14,5.55,.08,.114,'y',undefined,linen)
    pipe(x,1.26,5.55,.054,.066)
  }
  // Different histories at each bed. Only one has fresh belongings.
  image(register(true),2.92,2.05,-3.976,.59,.79).rotateZ(-.064)
  panel(oak,2.92,2.456,-3.963,.65,.036,.042)
  for(const x of [-1.95,1.95]){
    panel(iron,x,1.88,-3.97,1.12,.195,.05)
    for(const dx of [-.42,.42]){
      panel(cream,x+dx,1.88,-3.933,.132,.154,.045)
      pipe(x+dx,1.88,-3.90,.033,.069,'z',undefined,dx>0?brick:dark)
    }
    wire([[x+.42,1.88,-3.9],[x+.49,1.13,-3.69],[x+.6,.83,-3.48],[x+.52,.76,-3.05]],.011,cream)
    for(const y of [.94,1.14,1.2])pipe(x,y,-3.48,1.04,.014,'x')
  }
  // Crumpled blanket, slippers and a mug on the lit side.
  const blanket=new T.PlaneGeometry(1.43,.94,54,32)
  const pos=blanket.attributes.position
  for(let i=0;i<pos.count;i++){
    const x=pos.getX(i),y=pos.getY(i)
    pos.setXYZ(i,T.MathUtils.clamp(x,-.58,.58),y+.09*Math.sin(4*x)+.045*Math.sin(x*14+y*8),
      .045*Math.sin(x*13+y*11)+.025*Math.cos(x*21-y*16)+.018*Math.cos(y*43+x*9)-Math.max(0,Math.abs(x)-.55)*2.6)
  }
  blanket.computeVertexNormals()
  const stripe=ink(384,384,c=>{
    c.fillStyle='#756247';c.fillRect(0,0,384,384)
    for(let i=0;i<384;i+=24){
      c.fillStyle=i%96?'#322a2457':'#dab77793'
      c.fillRect(i,0,8,384);c.fillRect(0,i,384,8)
    }
  })
  panel(new T.MeshLambertMaterial({map:stripe,side:T.DoubleSide}),1.95,.935,-1.91,1,1,1,undefined,blanket).rotation.x=-half
  for(const i of [0,1]){
    const x=2.84+i*.235,z=-2+i*.22
    panel(dark,x,.033,z,.144,.04,.312).rotation.y=.24
    panel(oak,x-.015,.081,z-.07,.148,.07,.115).rotation.y=.24
  }
  pipe(3.22,.991,-3.27,.167,.129,'y',undefined,linen)
  pipe(3.22,1.076,-3.27,.008,.124,'y',undefined,dark)
  wire([[3.27,1.04,-3.27],[3.332,1.02,-3.27],[3.33,.958,-3.27],[3.27,.952,-3.27]],.01,cream)
  // Dried stems in the old wash bowl.
  for(let i=0;i<9;i++){
    const x=-3.03+random()*.45-.225,y=1.26+random()*.22
    wire([[-3.03,.99,-3.48],[x,1.22,-3.49],[x,y,-3.5],[x+.046,y-.039,-3.52]],.004,0x583e1e)
    for(let j=0;j<5;j++)panel(i%2?brick:0x906b35,x+random()*.051,y-.054,-3.54+random()*.041,.026,.077,.019).rotation.z=random()*1.9-.85
  }
  wire([[-1.12,2.03,-2.93],[-1.16,1.95,-2.85],[-1.08,1.797,-2.85],[-1.01,1.95,-2.85],[-1.02,2.03,-2.93]],.006,iron)
  pipe(-1.08,1.581,-2.85,.117,.127,'y',undefined,linen)
  image(sign(['23:40','11 / 16'],'#d1c896','#302a22',1),-1.08,1.58,-2.783,.097,.097)
}
