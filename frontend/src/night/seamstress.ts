import * as T from 'three'
import {ink,surface,random} from '../lib/ward/surfaces'
import type {Shift} from './types'

// She keeps an empty space at her right shoulder, the height of a child's head.
export function seamstress(scene:T.Scene){
  const root=new T.Group(),spine=new T.Group(),head=new T.Group()
  root.add(spine);spine.add(head);scene.add(root)
  const soot=new T.MeshPhongMaterial({color:0x161014})
  const flesh=new T.MeshLambertMaterial({color:0xa59a82})
  const old=new T.MeshPhongMaterial({map:surface('cloth'),color:0x483337,side:T.DoubleSide})
  const rag=new T.MeshPhongMaterial({side:T.DoubleSide,map:ink(512,512,c=>{
    c.fillStyle='#afa38b';c.fillRect(0,0,512,512)
    for(let i=0;i<170;i++){
      c.fillStyle=i%3?'#40231d24':'#d6be9744'
      c.fillRect(random()*512,0,random()*7,512)
    }
    for(let i=0;i<270;i++){
      const x=random()*512,y=512-235*random()**3
      c.fillStyle='#56070572';c.beginPath();c.ellipse(x,y,1+random()*9,random()*49,0,0,7);c.fill()
    }
  })})
  function mesh(g:T.BufferGeometry,m:T.Material,parent:T.Object3D,x:number,y:number,z:number){
    const obj=new T.Mesh(g,m);obj.position.set(x,y,z);obj.castShadow=true;parent.add(obj);return obj
  }
  function oval(p:T.Object3D,m:T.Material,x:number,y:number,z:number,w:number,h:number,d:number){
    const obj=mesh(new T.SphereGeometry(1,18,16),m,p,x,y,z);obj.scale.set(w,h,d);return obj
  }
  function drape(p:T.Group,m:T.Material,profile:number[][],x:number,z:number){
    const g=new T.LatheGeometry(profile.map(([r,y])=>new T.Vector2(r,y)),72)
    const v=g.attributes.position
    for(let i=0;i<v.count;i++){
      const a=Math.atan2(v.getX(i),v.getZ(i)),b=1+.065*Math.sin(15*a+v.getY(i))
      v.setXYZ(i,v.getX(i)*b,v.getY(i),v.getZ(i)*.82*b)
    }
    g.computeVertexNormals()
    return mesh(g,m,p,x,0,z)
  }
  drape(root,old,[[.36,.09],[.315,.45],[.246,.86],[.188,1.08]],0,0)
  spine.position.y=1;spine.rotation.x=.27
  drape(spine,old,[[.24,-.09],[.17,.08],[.219,.36],[.243,.43],[.105,.51]],0,0)
  head.position.set(0,.57,.13)
  oval(head,flesh,0,0,0,.105,.146,.115)
  oval(head,soot,0,.057,-.047,.121,.133,.119)
  oval(head,soot,0,-.064,.105,.029,.027,.01)
  for(let i=0;i<5;i++)
    mesh(new T.CylinderGeometry(.123,.126,.034,32,1,true),rag,head,0,.022+i*.012,0).rotation.z=.17-i*.065
  for(const side of [-1,1]){
    oval(spine,old,side*.223,.232,.06,.084,.248,.097).rotation.x=-.22
    oval(spine,rag,side*.176,.108,.238,.061,.214,.066).rotation.x=-1.44
    oval(spine,flesh,side*.164,.11,.416,.052,.057,.076)
    for(let i=0;i<4;i++)oval(spine,flesh,side*(.135+i*.019),.055,.474,.01,.067,.013)
    for(let i=0;i<7;i++)
      oval(head,soot,side*(.086+i*.005),-.14-i*.009,-.031+i*.016,.013,.26+i*.025,.014).rotation.x=.17
  }
  const shroud=drape(spine,rag,[[.285,-.94],[.19,-.48],[.222,-.09],[.175,.08],[.138,.12]],0,.38)
  const lamp=new T.PointLight(0xe23d14,1.8,3.4)
  lamp.position.set(0,1.28,.71);root.add(lamp)
  let last=''
  return (t:number,dt:number,s:Shift['state'],camera:T.Camera,other:boolean,reduced:boolean)=>{
    root.visible=s.stage>=2 && (s.stage<7||s.ending==='repeat')
    if(!root.visible){last='';return}
    const [x,z]=s.seam
    // Long jumps happen only on a cut between story beats. Footfalls are continuous.
    const tag=s.stage+'-'+s.guard
    if(!last||last!==tag||reduced||Math.hypot(x-root.position.x,z-root.position.z)>3)
      root.position.set(x,0,z)
    last=tag
    root.position.lerp(new T.Vector3(x,0,z),1-Math.exp(-dt*13))
    const dx=camera.position.x-x,dz=camera.position.z-z
    const yaw=Math.atan2(dx,dz)
    root.rotation.y=yaw
    head.rotation.z=other?1.38:s.guard?.6:-.27
    if(!reduced){
      spine.rotation.x=.26+.025*Math.cos(3*t)
      shroud.rotation.z=Math.sin(t*1.8)*.06
      head.rotation.y=.29*Math.sin(t*1.4)
    }
    lamp.intensity=other?2.4:.57
  }
}
