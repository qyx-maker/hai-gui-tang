import * as T from 'three'
import {GLTFLoader} from 'three/examples/jsm/loaders/GLTFLoader.js'
import type {Pose,Role} from './types'

// Keep each skeleton private. The asset has no images or external decoder.
const assets={family:'zhou_mingshan',doctor:'fang_jingyi',nurse:'lin_xiujuan',orderly:'zheng_fusheng'}
const heights={family:1,doctor:1.72/1.78,nurse:1.61/1.81,orderly:1.66/1.78}
function loadRole(role:Role,attach:(model:T.Group,clip:T.AnimationClip)=>void){
  let closed=false, model:T.Group|undefined
  function release(){
    closed=true
    model?.removeFromParent()
    const materials=new Set<T.Material>(), skeletons=new Set<T.Skeleton>()
    model?.traverse(n=>{
      if(n instanceof T.SkinnedMesh)skeletons.add(n.skeleton)
      if(n instanceof T.Mesh){
        n.geometry.dispose()
        for(const m of [n.material].flat())materials.add(m)
      }
    })
    skeletons.forEach(s=>s.dispose())
    materials.forEach(m=>m.dispose())
    model=undefined
  }
  new GLTFLoader().loadAsync(import.meta.env.BASE_URL+'night/'+assets[role]+'.glb').then(({scene,animations})=>{
    model=scene
    if(closed)return release()
    const required=['head','pelvis','spine',
      ...['L','R'].flatMap(s=>['arm','fore','hip','shin','foot'].map(p=>p+s))]
    const parts=['body','grip','injury','sleeve']
    if(!animations[0]?.duration||required.some(k=>!(scene.getObjectByName(k) instanceof T.Bone))||
      parts.some(k=>!scene.getObjectByName(k)))throw Error('角色骨架不完整')
    attach(scene,animations[0])
  }).catch(e=>{release();console.warn('岗位模型未加载，使用备用角色',e)})
  return release
}

function lamp(model:T.Group){
  const glass=new T.Color(0xffeac2)
  let lens:T.MeshStandardMaterial|undefined
  model.traverse(n=>{
    if(n instanceof T.Mesh&&n.material.name==='glass')lens=n.material
  })
  return (on:boolean)=>{if(lens)lens.emissive.copy(glass).multiplyScalar(on?1.6:0)}
}

type Rig={root:T.Group;tick:(p:Pose,dt:number,hurt:number,t:number)=>void;dispose:()=>void}
export function zhouActor(fallback:Rig,role:Role='family'):Rig{
  const root=new T.Group()
  root.add(fallback.root)
  let animate:Rig['tick']|undefined,stop:(()=>void)|undefined
  const release=loadRole(role,(model,clip)=>{
    const mixer=new T.AnimationMixer(model),walk=mixer.clipAction(clip).play()
    const bones:Record<string,T.Bone>={}
    model.traverse(n=>{if(n instanceof T.Bone)bones[n.name]=n})
    const injury=model.getObjectByName('injury')!, glow=lamp(model)
    const light=new T.SpotLight(0xffeacc,0,6,.42,.72)
    const torchSide=role==='family'?'R':'L'
    const offset=torchSide==='R'?.02:-.02
    light.position.set(offset,-.51,0)
    light.target.position.set(offset,-3,0)
    bones['fore'+torchSide].add(light,light.target)
    let low=0,raise=0,wince=0,shock=0,previous=0
    root.position.copy(fallback.root.position)
    root.rotation.copy(fallback.root.rotation)
    model.scale.setScalar(heights[role])
    root.add(model)
    fallback.dispose()
    stop=()=>{mixer.stopAllAction();mixer.uncacheRoot(model)}
    animate=(p,dt,hurt,t)=>{
      const damp=(a:number,b:number)=>T.MathUtils.damp(a,b,13,dt)
      const x=damp(root.position.x,p.x),z=damp(root.position.z,p.z)
      const distance=Math.hypot(x-root.position.x,z-root.position.z)
      root.position.set(x,0,z)
      const angle=p.yaw+Math.PI-root.rotation.y
      root.rotation.y+=Math.atan2(Math.sin(angle),Math.cos(angle))*(1-Math.exp(-dt*16))
      low=damp(low,+p.low)
      raise=damp(raise,+p.torch)
      if(hurt>previous)shock=1
      previous=hurt
      shock*=Math.exp(-3*dt)
      wince=damp(wince,hurt===2?1:hurt*.24)
      // Reset the sampled pose before layering pitch, stagger and crouch.
      for(const b of Object.values(bones))b.quaternion.identity()
      walk.weight=Math.min(1,distance/Math.max(dt,1e-5))*(1-.52*low)
      mixer.update(distance/(1.55-.74*low))
      const lean=.05+.45*low+.38*wince+.35*shock+.012*Math.sin(t*2)
      bones.pelvis.position.y=.91-.83*(1-Math.cos(1.08*low))
      bones.spine.rotation.set(lean,0,.17*wince)
      bones.head.rotation.set(-lean-.8*p.pitch+.42*wince,0,-.2*shock)
      for(const s of ['L','R']){
        bones['hip'+s].rotation.x-=1.08*low
        bones['shin'+s].rotation.x+=2.16*low
        bones['foot'+s].rotation.x-=1.08*low
        const arm=bones['arm'+s]
        arm.rotation.z=(s==='L'?1:-1)*(.14+.2*shock)
        const lift=s===torchSide?raise:wince
        arm.rotation.x=T.MathUtils.lerp(arm.rotation.x-lean,-lean-.52-p.pitch*.58,lift)
        bones['fore'+s].rotation.x=-.09-lift*(.96+p.pitch*.42)
      }
      injury.visible=!!hurt
      glow(p.torch)
      light.intensity=4*raise
    }
  })
  return {root,tick(...args){(animate??fallback.tick)(...args)},dispose(){
    if(!animate)fallback.dispose()
    stop?.();release();root.removeFromParent()
  }}
}

export function zhouHand(root:T.Group,role:Role='family'){
  const backup=[...root.children]
  let glow:ReturnType<typeof lamp>|undefined
  const release=loadRole(role,model=>{
    for(const k of ['body','sleeve','injury'])model.getObjectByName(k)!.visible=false
    // The grip is a separate skinned mesh. Aim its -Y barrel down camera -Z.
    model.rotation.x=Math.PI/2
    model.position.set(-.25*({family:-1,nurse:.84,doctor:.85,orderly:1.1}[role]),0,-.81)
    glow=lamp(model)
    root.add(model)
    backup.forEach(n=>n.visible=false)
  })
  return {tick:(on:boolean)=>glow?.(on),release}
}
