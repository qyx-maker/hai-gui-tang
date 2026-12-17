import {switchboard,boardHint} from './switchboard'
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
  const hem=place(-11,4)
  let previous=-1,scrape=0,ring=0,breath=0,thunder=0
  function tick(p:Pose,shift:Shift,other:boolean,muted:boolean,flash:number){
    const now=ctx.currentTime
    const l=ctx.listener
    l.positionX.value=p.x;l.positionY.value=p.low?.92:1.61;l.positionZ.value=p.z
    l.forwardX.value=-Math.sin(p.yaw);l.forwardZ.value=-Math.cos(p.yaw)
    mix.gain.setTargetAtTime(muted?0:document.hasFocus()?.64:.06,now,.06)
    rain.gain.setTargetAtTime(other?0:p.x>2&&p.x<9&&p.z< -1.5&&p.z> -7?.39:1,now,.18)
    const s=shift.state
    if(s.chapter===2){
      rain.gain.setTargetAtTime(.11,now,.06)
      if(previous!==s.serial && s.source.length){
        previous=s.serial
        bell.positionX.value=s.source[0];bell.positionZ.value=s.source[1]
        if(s.lamp==='无灯'&&s.stage===7){
          for(const d of [0,.24,.58])tone(137,.33,d===.58?1:.24,bell,d)
          hiss(340,.43,bell,1.8)
          tone(126,.13,1.3,bell,.32);tone(112,.13,1.3,bell,.63)
          hiss(236,.32,bell,2.4)
        }else{
          hiss(1040,.17,bell,1.8)
          for(const d of [.35,.55,.75,1.3,1.5])tone(s.stage>=8?319:876,.32,.64,bell,d)
        }
      }
      return
    }
    if(previous!==s.stage){
      previous=s.stage
      if(s.stage>=2){hiss(430,.4,hem,1.6);tone(76,.16,2.5,mix)}
      if(s.stage===7)for(const delay of [0,.27,.71,2.3])tone(137,.37,delay===.71?1.3:.45,door,delay)
    }
    if(s.stage>=2 && !s.ending){
      hem.positionX.value=s.seam[0];hem.positionZ.value=s.seam[1]
      if(now>scrape){
        hiss(240,.6,hem,1.6);tone(146,.18,.21,hem);tone(145,.14,.17,hem,.18)
        scrape=now+(s.guard?1.51:1)
      }
    }
    if(now>ring&&!other&&[0,1,5].includes(s.stage)){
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
  function reel(second:number){
    hiss(890,.13,mix,.17)
    if(second>=16&&second<=18){tone(235,.064,.29,mix);tone(320,.045,.31,mix,.08)}
    if([11,12,14].includes(second))tone(131,.22,second===14?.92:.3,mix)
  }
  return {tick,reel,close:()=>void ctx.close(),step:()=>hiss(520,.155,mix,.36),
    knock:(long:boolean)=>tone(137,.36,long?1.5:.42,door),click:()=>hiss(1430,.19,mix,.21)}
}

export function explore(canvas:HTMLCanvasElement,initial:Shift,send:(packet:Packet)=>boolean,
  paused:()=>boolean,hint:(text:string)=>void,tell:(text:string)=>void,display:(second:number,heading:string)=>void){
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
  const second=initial.state.chapter===2
  const level=second?switchboard(scene,camera,reduced,initial):court(scene,camera,reduced),arms=hands(camera,role)
  const peers=new Map<number,{rig:ReturnType<typeof actor>,pose:Pose}>()
  const events=new AbortController(),ev={signal:events.signal}
  const keys=new Set<string>()
  let fx:ReturnType<typeof audio>|undefined
  let muted=false,drag=false,frame=0,last=performance.now(),lastSent=-1e3,lastPose='',steps=0,using=0
  let zoom=false,reel=0,wheelAt=-100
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
    else if(id!==shift.me && peers.has(id))peers.get(id)!.pose=pos
  }
  function clear(x:number,z:number){
    const {bounds,blocks}=shift.map
    if(second && shift.state.trapped===role && x<8)return false
    return Math.abs(x)<bounds[0]&&Math.abs(z)<bounds[1]&&blocks.every(([bx,bz,w,d])=>
      Math.abs(x-bx)>w/2+.3||Math.abs(z-bz)>d/2+.3)
  }
  function target(){
    const d=Math.hypot(p.x,p.z+10)
    if(!second && p.x> -1.4 && p.x<4.5 && p.z>1 && p.z<8 &&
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
    keys.clear();drag=false;zoom=false
    if(document.pointerLockElement===canvas)document.exitPointerLock()
  }
  function look(dx:number,dy:number){
    if(zoom){dx*=.34;dy*=.34}
    p.yaw=T.MathUtils.euclideanModulo(p.yaw-dx*.0023+Math.PI,2*Math.PI)-Math.PI
    p.pitch=T.MathUtils.clamp(p.pitch-dy*.0023,-1.46,1.46)
  }
  function tuning(){
    return shift.state.stage===2 && target()==='van' && !shift.state.evidence.includes('v') && self().injury!==2
  }
  function wind(step:number){
    reel=T.MathUtils.clamp(reel+step,0,30)
    sound();fx?.reel(reel)
  }
  canvas.addEventListener('contextmenu',e=>e.preventDefault(),ev)
  canvas.addEventListener('wheel',e=>{
    if(paused()||!tuning())return
    e.preventDefault()
    if(performance.now()-wheelAt>65){wind(Math.sign(e.deltaY));wheelAt=performance.now()}
  },{passive:false,...ev})
  canvas.addEventListener('pointerdown',e=>{
    if(!paused()){drag=true;zoom=e.button===2;grab()}
  },ev)
  window.addEventListener('pointerup',()=>{drag=false;zoom=false},ev)
  window.addEventListener('mousemove',e=>{if(!paused()&&(drag||document.pointerLockElement===canvas))look(e.movementX,e.movementY)},ev)
  window.addEventListener('blur',release,ev)
  window.addEventListener('keyup',e=>keys.delete(e.code),ev)
  window.addEventListener('keydown',e=>{
    if(paused()||e.repeat||e.isComposing||e.altKey||e.ctrlKey||e.metaKey||e.target instanceof HTMLInputElement)return
    const k=e.code
    if(k==='KeyZ'){zoom=!zoom;return}
    if((k==='KeyQ'||k==='KeyF') && tuning()){e.preventDefault();wind(k==='KeyF'?1:-1);return}
    if(!/^(Key[ASDWECFR]|Digit[123]|Arrow(Up|Down|Left|Right)|Shift(Left|Right))$/.test(k))return
    e.preventDefault();keys.add(k);sound()
    if(k==='KeyC')p.low=!p.low
    if(k==='KeyF'){p.torch=!p.torch;fx?.click()}
    if(!['KeyE','KeyR','Digit1','Digit2','Digit3'].includes(k))return
    const station=second&&k==='KeyR'?'portable':target()
    if(!station){tell('走近并正对设备。按 Tab 查看院区。');return}
    let option:string|number=tuning()?reel:''
    if(station==='family'&&shift.state.stage===7 && k==='KeyE')option='open'
    if(k==='KeyR')option='rescue'
    if(second){
      option=''
      if(k.startsWith('Digit')){
        const options:Record<string,string[]>={
          board:shift.state.stage===9?['plain','cross']:['now','delay','retry'],
          end:['answer','knock'],meter:['lift','plug','stop']}
        option=options[station]?.[Number(k.at(-1))-1]
        if(!option)return
      }
    }else if(k==='Digit3')return
    else if(station==='family'&&shift.state.stage===7&&k==='Digit2')option='archive'
    else if(k.startsWith('Digit')){
      const first=k==='Digit1'
      if(station==='nurse')option=first?'17':'18'
      else if(station==='window' || station==='east')option=first?'17':'18'
      else if(station==='van' && !first)option='ring'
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
    display(tuning()?reel:-1,['北','西北','西','西南','南','东南','东','东北'][(8+Math.round(p.yaw*4/Math.PI))%8])
    const fov=zoom&&!paused()?21:67
    if(Math.abs(camera.fov-fov)>.01){
      camera.fov=reduced?fov:T.MathUtils.damp(camera.fov,fov,14,dt)
      camera.updateProjectionMatrix()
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
    if(tuning())text='滚轮或 Q / F 倒带与快进　 E 留下三声叩门后的人声'
    if(key==='family'&&s.stage===7)text='E　带原带回家　　2　留在总机'
    if(key==='window'&&s.stage===6)text=s.route==='17'?'1　拉拢床帘':'2　扶正镜子'
    if(key==='east' && s.stage===3)text='E　'+(s.dark?'接通':'切断')+'北楼照明'
    if(key==='east' && s.stage===5)text='E　读标记　 1 送铃到 17　 2 送铃到 18'
    if(key==='van' && [4,5].includes(s.stage))text='E　录音机　 2 覆盖原带引开她'
    if(key==='orderly'&&s.stage===4)text='E　掀开镜套'
    if(other)text=key==='tree'?'E　触碰树影':'失联　/　寻找院内香樟树'
    else if(key==='nurse'){
      if(shift.members.some(m=>m.injury===2))text+='　 R 接回同伴'
      if(s.traced&&s.stage===0)text+='　 1 接 17 床　2 接 18 床'
      if(s.stage===5||s.stage===6)text+='　 1 接帘绳　2 接镜绳'
    }else if(key==='family'&&s.released&&[1,4,5].includes(s.stage))text+='　 1 短叩　2 长叩　'+s.beats
    for(const [id,{rig,pose}] of peers){
      const m=shift.members.find(v=>v.id===id)!
      rig.tick(pose,dt,m.injury,t)
      const dx=pose.x-p.x,dz=pose.z-p.z,d=Math.hypot(dx,dz)
      rig.root.visible=d>.52&&other===(m.injury===2)
      if(rig.root.visible&&d<=3.1&&-dx*Math.sin(p.yaw)-dz*Math.cos(p.yaw)>d*.976)
        text=m.name+(m.injury?'　·　袖口在渗血':'')
    }
    if(key==='window'&&p.x>=1)text='E　核对反光'
    if(!other && key && key===s.guard)text='她正守着这里。　'+text
    if(!key && !other && [4,5].includes(s.stage)&&!s.guard){
      const d=Math.hypot(s.seam[0]-p.x,s.seam[1]-p.z)
      text=p.low?'蹲行　·　听不见脚步':d<11?'她听见你了　 /　 C 蹲下':'C　蹲行'
    }
    if(second)text=boardHint(key,s)||text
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
