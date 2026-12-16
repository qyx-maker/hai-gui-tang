import * as T from 'three'
import type { Pose } from './types'
import type { wardAudio } from './sound'

// Cloth coat, separate limbs and a lamp follow each investigator. Pose packets never change the puzzle version.
export function investigators(scene:T.Scene) {
  const geo=new T.CapsuleGeometry(1,1,4,8)
  const coat=new T.MeshLambertMaterial({color:0x516663})
  const boot=new T.MeshLambertMaterial({color:0x242526})
  const lamp=new T.MeshBasicMaterial({color:0xffebbd})
  function make(p:Pose){
    const group=new T.Group()
    group.position.set(p.x,0,p.z);scene.add(group)
    function part(x:number,y:number,z:number,w:number,h:number,m:T.Material){
      const mesh=new T.Mesh(geo,m)
      mesh.scale.set(w,h/3,w);mesh.position.set(x,y,z);mesh.castShadow=true;group.add(mesh)
      return mesh
    }
    const legs=[-1,1].map(s=>part(.117*s,.42,0,.09,.84,boot))
    const arms=[-1,1].map(s=>part(.254*s,1.15,-.056,.079,.57,coat))
    arms[1].rotation.x=1.16;arms[1].position.z=-.21
    const trunk=part(0,1.093,0,.224,.77,coat)
    trunk.scale.z=.166
    part(0,1.59,0,.147,.336,boot)
    const lens=part(.255,1.05,-.49,.04,.094,lamp)
    const light=new T.SpotLight(0xffe6bd,3,6,.42,.66,1.5)
    group.add(light,light.target)
    light.position.copy(lens.position)
    return {group,legs,lens,light,to:p,stride:0,sound:null as PannerNode|null}
  }
  const people=new Map<string,ReturnType<typeof make>>()
  function update(id:string,p:Pose){
    if(!people.has(id))people.set(id,make(p))
    people.get(id)!.to=p
  }
  function prune(ids:string[]){
    for(const [id,a] of people) if(!ids.includes(id)){
      scene.remove(a.group);a.sound?.disconnect();people.delete(id)
    }
  }
  function tick(dt:number,local:Pose,audio?:ReturnType<typeof wardAudio>){
    for(const a of people.values()){
      const p=a.to,g=a.group
      const x=g.position.x,z=g.position.z
      g.visible=Math.hypot(local.x-x,local.z-z)>.59
      g.position.x=T.MathUtils.damp(x,p.x,13,dt)
      g.position.z=T.MathUtils.damp(z,p.z,13,dt)
      g.rotation.y+=Math.atan2(Math.sin(p.yaw-g.rotation.y),Math.cos(p.yaw-g.rotation.y))*(1-Math.exp(-dt*14))
      const dist=Math.hypot(g.position.x-x,g.position.z-z)
      const before=a.stride
      a.stride+=dist*4.7
      g.scale.y=T.MathUtils.damp(g.scale.y,p.low?.58:1,9,dt)
      const swing=dist>.004?Math.sin(a.stride)*.35:0
      a.legs.forEach((leg,i)=>leg.rotation.x=i?swing:-swing)
      a.lens.visible=p.torch;a.light.intensity=p.torch?4:0
      a.light.target.position.set(.25,1+Math.sin(p.pitch)*3,-.49-3*Math.cos(p.pitch))
      if(audio && a.sound && a.sound.context.state==='closed') a.sound=null
      if(audio && Math.floor(before/Math.PI)!==Math.floor(a.stride/Math.PI)){
        a.sound??=audio.source(x,z,.22)
        a.sound.positionX.value=x;a.sound.positionZ.value=z
        audio.step(a.sound)
      }
    }
  }
  return {update,prune,tick,dispose(){prune([]);geo.dispose();coat.dispose();boot.dispose();lamp.dispose()}}
}
