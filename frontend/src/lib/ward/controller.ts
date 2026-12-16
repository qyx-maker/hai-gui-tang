import * as T from 'three'
import { wardWorld } from './world'
import { wardAudio } from './sound'
import { investigators } from './peers'
import { aim, walkable, type Pose } from './types'
import type { SceneState } from '../../types/game'

export interface Session {
  me:string
  round:string
  scene:SceneState
  active:boolean
  canPlay:boolean
}

export function explore(canvas:HTMLCanvasElement, session:Session, ui:{
  walking:boolean; torch:boolean; quiet:boolean; hint:string; reading:boolean; focus:number; injury:number
}, send:(payload:Record<string,unknown>)=>boolean, select:(name:string)=>void, fail:()=>void){
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:'high-performance'})
  renderer.shadowMap.enabled=true
  renderer.shadowMap.type=T.PCFShadowMap
  const world=new T.Scene(), camera=new T.PerspectiveCamera(68,1,.038,36)
  world.add(camera)
  const level=wardWorld(world,camera,reduced,session.scene.ward!.pages)
  const peers=investigators(world)
  const layout=()=>session.scene.ward!
  const p:Pose={...(layout().poses[session.me] || layout().start)}
  ui.torch=p.torch
  let audio:ReturnType<typeof wardAudio>|undefined
  const controller=new AbortController()
  const event={signal:controller.signal}
  const keys=new Set<string>()
  let last=performance.now(),lastSent=-1000,prevPose='',steps=0,bob=0,eye=1.61,frame=0
  let holding='',start=0,reading=0,disposed=false
  let actionDue='',actionAt=0,dragging=false,armed=false
  let revision=session.scene.revision
  function resize(){
    const w=canvas.clientWidth,h=canvas.clientHeight
    if(!w || !h)return
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.55,Math.sqrt(2240000/(w*h))))
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()
  }
  const size=new ResizeObserver(resize)
  size.observe(canvas);resize()
  function peersFromState() {
    peers.prune(Object.keys(layout().poses))
    for (const [id,pose] of Object.entries(layout().poses)) if(id!==session.me)peers.update(id,pose)
  }
  peersFromState()
  function receive(e:Event){
    const {round_id,pid,pose,correction}=(e as CustomEvent).detail
    if(round_id!==session.round)return
    if(correction){p.x=correction.x;p.z=correction.z}
    else if(pid!==session.me && pose)peers.update(pid,pose)
  }
  window.addEventListener('ward-pose',receive,event)
  function transmit(now:number,force=false){
    if(!session.canPlay || !session.active)return
    const key=JSON.stringify(p)
    if(force || (now-lastSent>=92 && (key!==prevPose || holding))){
      send({type:'ward_pose',round_id:session.round,...p})
      lastSent=now;prevPose=key
    }
  }
  function sound(){
    if(!ui.quiet && !audio && typeof AudioContext!=='undefined'){
      try{audio=wardAudio()}catch{ui.quiet=true}
    }
    audio?.resume()
  }
  function grab(){
    if(!session.active || !session.canPlay)return
    sound();canvas.focus({preventScroll:true})
    if(document.pointerLockElement===canvas)return
    // Pointer lock is optional. Drag-to-look and arrow keys also work in embedded browsers.
    try{canvas.requestPointerLock?.()?.catch(()=>{})}catch{ /* use drag */ }
  }
  function cancel(){
    keys.clear();holding='';ui.focus=0;actionDue='';dragging=false
    if(document.pointerLockElement===canvas)document.exitPointerLock()
    ui.walking=false
  }
  function look(dx:number,dy:number){
    if(!session.active || reading)return
    p.yaw=T.MathUtils.euclideanModulo(p.yaw-dx*.00225+Math.PI,Math.PI*2)-Math.PI
    p.pitch=T.MathUtils.clamp(p.pitch-dy*.00225,-1.49,1.49)
  }
  document.addEventListener('pointerlockchange',()=>{
    if(document.pointerLockElement!==canvas)cancel()
    else if(!session.active || disposed)document.exitPointerLock()
    else ui.walking=true
  },event)
  canvas.addEventListener('pointerdown',e=>{
    if(e.button===0){ dragging=true;grab() }
  },event)
  window.addEventListener('pointerup',()=>dragging=false,event)
  window.addEventListener('mousemove',e=>{
    if(dragging || document.pointerLockElement===canvas)look(e.movementX,e.movementY)
  },event)
  window.addEventListener('blur',cancel,event)
  canvas.addEventListener('webglcontextlost',()=>{cancel();fail()},event)
  function action(key:string){
    if(actionDue || !session.canPlay)return
    actionDue=key;actionAt=Math.max(performance.now(),lastSent+56)
  }
  const observational=['palm','tube','wrap','sheet','pressure']
  function ready(key:string){
    return key==='pressure' ? !p.torch : p.torch && (key!=='wrap'||p.low)
  }
  function press(e:KeyboardEvent){
    if(!session.active || !session.canPlay || e.altKey || e.metaKey || e.ctrlKey || e.isComposing ||
       (e.target as HTMLElement)?.closest('input,textarea,select,[contenteditable=true]') || document.querySelector('dialog[open]')) return
    const k=e.code
    if(!['KeyW','KeyA','KeyS','KeyD','KeyF','KeyC','KeyR','KeyM','KeyE','ArrowLeft','ArrowRight',
        'ArrowUp','ArrowDown','Escape','ShiftLeft','ShiftRight'].includes(k)) return
    if(k==='Escape'){
      if(reading){reading=0;ui.reading=false;e.preventDefault()}
      cancel();return
    }
    e.preventDefault()
    if(e.repeat)return
    keys.add(k);sound()
    if(k==='KeyM'){
      ui.quiet=!ui.quiet
      if(ui.quiet) {audio?.close(); audio=undefined} else sound()
    }
    if(reading){
      if(k==='KeyE'){reading=0;ui.reading=false}
      if(k==='KeyR' && !actionDue){
        reading=reading===1?2:1
        if(reading===2)action('reverse')
        else audio?.action('reverse')
      }
      return
    }
    if(k==='KeyC')p.low=!p.low
    if(k==='KeyF'){ui.torch=p.torch=!p.torch;audio?.action('torch')}
    if(k==='KeyE'){
      const key=aim(p,layout())
      if(!key)return
      select(layout().targets[key][0])
      if(observational.includes(key)){
        if(ready(key)){ holding=key;start=performance.now() }
      }else action(key)
    }
  }
  window.addEventListener('keydown',press,{...event,capture:true})
  window.addEventListener('keyup',e=>{
    keys.delete(e.code)
    if(e.code==='KeyE'){holding='';ui.focus=0}
  },event)
  function move(dt:number){
    const axis=(a:string,b:string)=>Number(keys.has(a))-Number(keys.has(b))
    look(axis('ArrowRight','ArrowLeft')*dt*760,axis('ArrowDown','ArrowUp')*dt*590)
    const a=axis('KeyD','KeyA'),b=axis('KeyW','KeyS')
    if(!a && !b)return
    const speed=(p.low?1.12:keys.has('ShiftLeft') || keys.has('ShiftRight')?3.12:2.01)*dt/Math.hypot(a,b)
    const dx=(Math.cos(p.yaw)*a-Math.sin(p.yaw)*b)*speed
    const dz=(-Math.sin(p.yaw)*a-Math.cos(p.yaw)*b)*speed
    const oldX=p.x,oldZ=p.z
    if(walkable(p.x+dx,p.z,layout()))p.x+=dx
    if(walkable(p.x,p.z+dz,layout()))p.z+=dz
    const d=Math.hypot(p.x-oldX,p.z-oldZ)
    steps+=d;bob+=d*4.76
    if(steps>.66){steps=0;audio?.step()}
  }
  function hint(key:string){
    if(reading)return 'R　翻面　　 E　放回'
    if(!key)return ''
    const s=session.scene.objects
    if(observational.includes(key)){
      if(key==='pressure')return p.torch?'F　关掉手电':'长按 E　屏息看清'
      if(!p.torch)return 'F　打开手电'
      if(key==='wrap'&&!p.low)return 'C　蹲下'
      return '长按 E　仔细看'
    }
    const label:Record<string,string>={
      door:s.door?'关门':'推门',chart:'拿起值班夹',glass:'转动镜架',
      curtain:['拉开一截','拉到底','合上隔帘'][Number(s.curtain)], lamp:s.lamp?'关灯':'开灯'
    }
    return 'E　'+label[key]
  }
  function sync(){
    if (!layout().poses[session.me]) prevPose=''
    peersFromState()
    if(session.scene.revision!==revision){
      const key=session.scene.last.action ?? ''
      if(key)audio?.action(key)
      if(['glass','lamp','curtain','door'].includes(key)){holding='';ui.focus=0}
      revision=session.scene.revision
    }
  }
  function draw(now:number){
    if(disposed)return
    const dt=Math.min(.06,Math.max(0,(now-last)/1000));last=now
    if(session.active && session.canPlay){
      if(!reading && !actionDue)move(dt)
      const key=aim(p,layout())
      ui.hint=hint(key)
      if(holding){
        if(key!==holding || !ready(holding)){holding='';ui.focus=0}
        else {
          ui.focus=Math.min(1,(now-start)/1200)
          if(ui.focus>=1){action(holding);holding='';ui.focus=0}
        }
      }
      if(actionDue && now>=actionAt){
        const act=actionDue;actionDue=''
        if(key===(act==='reverse'?'chart':act)){
          transmit(now,true)
          send({type:'inspect_scene',action:act,round_id:session.round,revision:session.scene.revision})
          if(act==='chart'){reading=1;ui.reading=true}
        }
      }else if(!actionDue)transmit(now)
    }
    eye=T.MathUtils.damp(eye,p.low?.69:1.61,reduced?200:12,dt)
    camera.position.set(p.x,eye+(reduced?0:.018*Math.sin(2*bob)+.004*Math.sin(now*.00168)),p.z)
    camera.rotation.set(p.pitch,p.yaw,0,'YXZ')
    const view=holding?48:68
    if(Math.abs(camera.fov-view)>.01){
      camera.fov=T.MathUtils.damp(camera.fov,view,reduced?200:9,dt);camera.updateProjectionMatrix()
    }
    const s=session.scene.objects
    const {pain,storm,sway}=level.tick(s,dt,now*.001,p.torch,reading,!!holding)
    ui.injury=(1-pain)*.6
    if(p.z<-.45)armed=true
    if(armed && p.z>1 && Math.cos(p.yaw)<-.4){audio?.action('behind');armed=false}
    peers.tick(dt,p,audio)
    audio?.tick(p,pain,storm,reduced?Math.sin(now*.00168):sway,!!s.door,!session.active || !document.hasFocus())
    renderer.render(world,camera)
    frame=requestAnimationFrame(draw)
  }
  frame=requestAnimationFrame(draw)
  return {sync,grab,cancel,dispose(){
    disposed=true;cancel();controller.abort();size.disconnect()
    cancelAnimationFrame(frame);audio?.close();peers.dispose();level.dispose();renderer.dispose()
  }}
}
