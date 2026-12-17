import * as T from 'three'
import {court} from './court'
import {actor,hands} from './cast'
import type {Shift,Packet,Pose} from './types'

function audio(){
  const ctx=new AudioContext(), mix=ctx.createGain(), rain=ctx.createGain()
  mix.connect(ctx.destination);rain.connect(mix)
  const buffer=ctx.createBuffer(1,ctx.sampleRate*4,ctx.sampleRate)
  const data=buffer.getChannelData(0)
  for(let i=0;i<data.length;i++)data[i]=Math.random()*2-1
  function place(x:number,z:number){
    const source=ctx.createPanner()
    source.positionX.value=x;source.positionY.value=1.5;source.positionZ.value=z
    source.panningModel='HRTF';source.refDistance=2
    source.connect(mix);return source
  }
  const bell=place(6,9),door=place(-13,5),wheels=place(12,-3)
  function hiss(freq:number,power:number,out:AudioNode,length=0){
    const src=ctx.createBufferSource(),filter=ctx.createBiquadFilter(),gain=ctx.createGain()
    src.buffer=buffer;src.loop=true;filter.type='bandpass';filter.frequency.value=freq
    src.connect(filter).connect(gain).connect(out)
    gain.gain.value=power;src.start(0,Math.random())
    if(length){gain.gain.setTargetAtTime(.0001,ctx.currentTime,length/4);src.stop(ctx.currentTime+length)}
  }
  function tone(freq:number,power:number,duration:number,out:AudioNode,delay=0){
    const at=ctx.currentTime+delay,g=ctx.createGain(),o=ctx.createOscillator()
    o.frequency.value=freq;g.gain.setValueAtTime(power,at)
    g.gain.exponentialRampToValueAtTime(.0001,at+duration)
    o.connect(g).connect(out);o.start(at);o.stop(at+duration)
  }
  hiss(1920,.064,rain);hiss(350,.066,rain)
  let ring=0,breath=0,thunder=0
  function tick(p:Pose,shift:Shift,other:boolean,muted:boolean,flash:number){
    const now=ctx.currentTime
    const l=ctx.listener
    l.positionX.value=p.x;l.positionY.value=p.low?.92:1.61;l.positionZ.value=p.z
    l.forwardX.value=-Math.sin(p.yaw);l.forwardZ.value=-Math.cos(p.yaw)
    mix.gain.setTargetAtTime(muted?0:document.hasFocus()?.64:.06,now,.06)
    rain.gain.setTargetAtTime(other?0:p.x>2&&p.x<9&&p.z< -1.5&&p.z> -7?.39:1,now,.18)
    if(now>ring&&!other&&!shift.state.ending){
      ring=now+6.4
      if(shift.state.stage===1){tone(272,.092,1,wheels);hiss(590,.26,wheels,1.4)}
      else for(const d of [0,.14,.29,.43,.57]){tone(856,.089,.28,bell,d);tone(1107,.042,.26,bell,d)}
    }
    if(shift.state.ending==='repeat' && now>ring){
      tone(856,.14,.94,bell);ring=now+1.7
    }
    if(shift.hurt&&now>breath){
      hiss(316,.37,mix,1.75);tone(63,.12,.29,mix);tone(52,.078,.31,mix,.19);breath=now+1.37
    }
    if(flash>.47&&now>thunder){
      thunder=now+10;tone(45,.11,3,mix,1.28);tone(57,.07,2.9,mix,1.52)
    }
  }
  return {tick,close:()=>void ctx.close(),step:()=>hiss(520,.155,mix,.36),
    knock:(long:boolean)=>tone(137,.36,long?1.5:.42,door),click:()=>hiss(1430,.19,mix,.21)}
}

export function explore(canvas:HTMLCanvasElement,initial:Shift,send:(packet:Packet)=>boolean,
  paused:()=>boolean,hint:(text:string)=>void,tell:(text:string)=>void){
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:'high-performance'})
  renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFShadowMap
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(67,1,.035,75)
  scene.add(camera)
  let shift=initial
  const self=()=>shift.members.find(m=>m.id===shift.me)!
  const role=self().role
  if(!role)throw Error('no role')
  const p={...self().pose}
  const level=court(scene,camera,reduced),arms=hands(camera,role)
  const peers=new Map<number,{rig:ReturnType<typeof actor>,pose:Pose}>()
  const events=new AbortController(),ev={signal:events.signal}
  const keys=new Set<string>()
  let fx:ReturnType<typeof audio>|undefined
  let muted=false,drag=false,frame=0,last=performance.now(),lastSent=-1e3,lastPose='',steps=0,using=0
  let scale=1,slowFrames=0
  const resize=()=>{
    const w=canvas.clientWidth,h=canvas.clientHeight
    renderer.setPixelRatio(scale*Math.min(1.4,devicePixelRatio,Math.sqrt(1900000/(w*h))))
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()
  }
  resize();window.addEventListener('resize',resize,ev)
  function sync(next:Shift){
    shift=next
    for(const [id,a] of peers)if(!next.members.some(m=>m.id===id)){
      a.rig.dispose();peers.delete(id)
    }
    for(const m of next.members)if(m.id!==shift.me&&m.role){
      const other=peers.get(m.id)
      if(other)other.pose=m.pose
      else{
        const rig=actor(m.role,m.pose)
        scene.add(rig.root);peers.set(m.id,{rig,pose:m.pose})
      }
    }
  }
  sync(initial)
  function receive(id:number,pos:Pose){
    if(id==null){p.x=pos.x;p.z=pos.z;lastPose=''}
    else if(peers.has(id))peers.get(id)!.pose=pos
  }
  function clear(x:number,z:number){
    const {bounds,blocks}=shift.map
    return Math.abs(x)<bounds[0]&&Math.abs(z)<bounds[1]&&blocks.every(([bx,bz,w,d])=>
      Math.abs(x-bx)>w/2+.3||Math.abs(z-bz)>d/2+.3)
  }
  function target(){
    const d=Math.hypot(p.x,p.z+10)
    if(p.x> -1.4 && p.x<4.5 && p.z>1 && p.z<8 &&
      (p.x*Math.sin(p.yaw)+(p.z+10)*Math.cos(p.yaw))>d*.992 &&
      Math.abs(p.pitch-Math.atan2(8.3-(p.low?.88:1.61),d))<.135)return 'window'
    if(Math.abs(p.pitch)>1.22)return ''
    for(const [key,[x,z]] of Object.entries(shift.map.stations)){
      const dx=x-p.x,dz=z-p.z,d=Math.hypot(dx,dz)
      if(d<=2.55&&-dx*Math.sin(p.yaw)-dz*Math.cos(p.yaw)>d*.72)return key
    }
    return ''
  }
  function sound(){
    if(!fx&&!muted&&typeof AudioContext!=='undefined')try{fx=audio()}catch{muted=true}
  }
  function grab(){
    sound();canvas.focus()
    if(document.pointerLockElement!==canvas)try{canvas.requestPointerLock?.()?.catch(()=>{})}catch{/*drag to look*/}
  }
  function release(){
    keys.clear();drag=false
    if(document.pointerLockElement===canvas)document.exitPointerLock()
  }
  function look(dx:number,dy:number){
    p.yaw=T.MathUtils.euclideanModulo(p.yaw-dx*.0023+Math.PI,2*Math.PI)-Math.PI
    p.pitch=T.MathUtils.clamp(p.pitch-dy*.0023,-1.46,1.46)
  }
  canvas.addEventListener('pointerdown',()=>{if(!paused()){drag=true;grab()}},ev)
  window.addEventListener('pointerup',()=>drag=false,ev)
  window.addEventListener('mousemove',e=>{if(!paused()&&(drag||document.pointerLockElement===canvas))look(e.movementX,e.movementY)},ev)
  window.addEventListener('blur',release,ev)
  window.addEventListener('keyup',e=>keys.delete(e.code),ev)
  window.addEventListener('keydown',e=>{
    if(paused()||e.repeat||e.isComposing||e.altKey||e.ctrlKey||e.metaKey||e.target instanceof HTMLInputElement)return
    const k=e.code
    if(!/^(Key[ASDWECFR]|Digit[12]|Arrow(Up|Down|Left|Right)|Shift(Left|Right))$/.test(k))return
    e.preventDefault();keys.add(k);sound()
    if(k==='KeyC')p.low=!p.low
    if(k==='KeyF'){p.torch=!p.torch;fx?.click()}
    if(!['KeyE','KeyR','Digit1','Digit2'].includes(k))return
    const station=target()
    if(!station){tell('走近并正对设备。按 Tab 查看院区。');return}
    let option=''
    if(k==='KeyR')option='rescue'
    if(k.startsWith('Digit')){
      const first=k==='Digit1'
      if(station==='nurse')option=first?'17':'18'
      else if(station==='family'){option=first?'short':'long';fx?.knock(!first)}
      else return
    }
    // Flush a last turn before an action, even between normal move packets.
    if(JSON.stringify(p)!==lastPose)send({type:'move',...p})
    using=1;fx?.click()
    send({type:'act',station,option,revision:shift.state.revision})
  },ev)
  const axis=(a:string,b:string)=>Number(keys.has(a))-Number(keys.has(b))
  function draw(now:number){
    const dt=Math.min(.08,(now-last)/1000),t=now/1000;last=now
    if(!document.hidden && !paused() && scale>.69){
      slowFrames=dt>.046?slowFrames+1:Math.max(0,slowFrames-2)
      if(slowFrames>=36){
        scale*=.82;slowFrames=0;resize()
      }
    }
    const other=self().injury===2
    let walking=false
    if(!paused()){
      look(axis('ArrowRight','ArrowLeft')*dt*760,axis('ArrowDown','ArrowUp')*dt*580)
      const a=axis('KeyD','KeyA'),b=axis('KeyW','KeyS')
      if(a||b){
        const v=(p.low?1.26:keys.has('ShiftLeft')||keys.has('ShiftRight')?4.02:2.43)*dt/Math.hypot(a,b)
        const x=p.x+(a*Math.cos(p.yaw)-b*Math.sin(p.yaw))*v,z=p.z-(b*Math.cos(p.yaw)+a*Math.sin(p.yaw))*v
        const x0=p.x,z0=p.z
        if(clear(x,p.z))p.x=x
        if(clear(p.x,z))p.z=z
        const d=Math.hypot(p.x-x0,p.z-z0)
        walking=d>.002;steps+=d
        if(steps>.73){steps=0;fx?.step()}
      }
      const repr=JSON.stringify(p)
      if(now-lastSent>=95&&repr!==lastPose){
        send({type:'move',...p});lastSent=now;lastPose=repr
      }
    }
    const h=p.low?.88:1.61
    camera.position.set(p.x,T.MathUtils.damp(camera.position.y,h,14,dt),p.z)
    camera.rotation.set(p.pitch,p.yaw,0,'YXZ')
    using=Math.max(0,using-dt*2)
    arms.tick(t,!reduced&&walking,p.torch,Math.sin(using*Math.PI))
    const flash=level.tick(t,dt,shift.state,p.torch,other)
    fx?.tick(p,shift,other,muted,flash)
    const key=target(),s=shift.state
    let text=key==='window'?'E　辨认北楼三层的窗影':key?'E　'+shift.map.stations[key][2]:''
    if(other)text=key==='tree'?'E　触碰树影':'失联　/　寻找院内香樟树'
    else if(key==='nurse'){
      if(shift.members.some(m=>m.injury===2))text+='　 R 接回同伴'
      if((s.traced&&s.stage===0)||s.stage===2)text+='　 1 接 17 床　2 接 18 床'
    }else if(key==='family'&&s.released&&s.stage===1)text+='　 1 短叩　2 长叩　'+s.beats
    for(const [id,{rig,pose}] of peers){
      const m=shift.members.find(v=>v.id===id)!
      rig.tick(pose,dt,m.injury,t)
      const dx=pose.x-p.x,dz=pose.z-p.z,d=Math.hypot(dx,dz)
      rig.root.visible=d>.52&&other===(m.injury===2)
      if(rig.root.visible&&d<=3.1&&-dx*Math.sin(p.yaw)-dz*Math.cos(p.yaw)>d*.976)
        text=m.name+(m.injury?'　·　袖口在渗血':'')
    }
    hint(s.ending?'':text)
    renderer.render(scene,camera)
    frame=requestAnimationFrame(draw)
  }
  camera.position.y=1.61
  frame=requestAnimationFrame(draw)
  return {sync,receive,grab,release,mute(value:boolean){muted=value;if(!value)sound()},dispose(){
    cancelAnimationFrame(frame);release();events.abort();fx?.close();arms.dispose()
    for(const peer of peers.values())peer.rig.dispose()
    level.dispose();renderer.dispose()
  }}
}
