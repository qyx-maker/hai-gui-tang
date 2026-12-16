import type { Pose } from './types'

// Only starts after a gesture. All sources are synthesized locally.
export function wardAudio(){
  const ctx=new AudioContext()
  const out=ctx.createGain()
  out.gain.value=.63;out.connect(ctx.destination)
  const noise=ctx.createBuffer(1,ctx.sampleRate*3,ctx.sampleRate)
  const data=noise.getChannelData(0)
  for(let i=0;i<data.length;i++)data[i]=2*Math.random()-1
  function source(x:number,z:number,y=1.2){
    const p=ctx.createPanner()
    p.panningModel='HRTF'; p.refDistance=1.1; p.rolloffFactor=1.25
    p.positionX.value=x;p.positionY.value=y;p.positionZ.value=z;p.connect(out)
    return p
  }
  function tone(freq:number,volume:number,dest:AudioNode,duration=0,delay=0){
    const o=ctx.createOscillator(),g=ctx.createGain()
    const when=ctx.currentTime+delay
    o.frequency.value=freq
    o.connect(g).connect(dest)
    g.gain.value=volume;o.start(when)
    if(duration){
      g.gain.setValueAtTime(volume,when)
      g.gain.exponentialRampToValueAtTime(.0001,when+duration)
      o.stop(when+duration)
    }
    return g.gain
  }
  function air(hz:number,volume:number,dest:AudioNode,duration=0){
    const b=ctx.createBufferSource(),f=ctx.createBiquadFilter(),g=ctx.createGain()
    b.buffer=noise;b.loop=true
    f.type='bandpass'; f.frequency.value=hz; f.Q.value=.78
    g.gain.value=volume;b.connect(f).connect(g).connect(dest)
    b.start(0,Math.random())
    if(duration){
      g.gain.setTargetAtTime(.0001,ctx.currentTime,duration/5)
      b.stop(ctx.currentTime+duration)
    }
    return g.gain
  }
  const bed=source(-1.95,-2.8,.94),hall=source(0,5.6,3),rail=source(0,-1,2.55)
  const wet=air(1750,.09,source(-4,-1))
  const breath=air(427,0,bed)
  tone(100,.035,hall);tone(202,.009,hall)
  const hum=tone(52,.012,out)
  const listen=ctx.listener
  let beat=0,thunder=0
  const sky=source(-4,0,2),spring=source(-1.98,-2.31,.58)
  let exhale=false
  function tick(p:Pose,pain:number,storm:number,sway:number,door:boolean,quiet:boolean){
    const t=ctx.currentTime
    listen.positionX.value=p.x;listen.positionZ.value=p.z;listen.positionY.value=p.low?.69:1.61
    listen.forwardX.value=-Math.sin(p.yaw);listen.forwardZ.value=-Math.cos(p.yaw)
    out.gain.setTargetAtTime(quiet?.13:.63,t,.14)
    const open=p.z<3 || door
    const cycle=(sway+1)*.5
    if(storm>.62 && t>thunder){
      thunder=t+12
      tone(48,.21,sky,3.3,1.34);tone(56,.14,sky,2.8,1.72);tone(33,.12,sky,4,1.88)
    }
    if(cycle>.96 && !exhale && pain>.6 && open){
      exhale=true
      tone(233,.037,spring,.4);tone(201,.023,spring,.5,.09)
    }
    if(cycle<.5)exhale=false
    breath.setTargetAtTime((open?1:.08)*pain*(.01+.49*cycle**2.2),t,.052)
    hum.setTargetAtTime(.013+cycle*.006,t,.1)
    wet.setTargetAtTime(open?.08:.014,t,.2)
    if(pain<.45 && t>beat){
      beat=t+1.21
      tone(64,.10,out,.29);tone(52,.072,out,.34,.19)
    }
  }
  function step(dest:AudioNode=out){
    air(740,.11,dest,.26);tone(95,.043,dest,.14)
  }
  function action(key:string){
    if(key==='door'){air(270,.29,source(0,3),1);tone(76,.15,source(0,3),.4,.45)}
    else if(key==='curtain'){air(1300,.31,rail,.98);for(let i=0;i<6;i++)tone(1180-i*45,.018,rail,.13,i*.056)}
    else if(key==='glass'){tone(327,.072,rail,1.16);tone(524,.022,rail,1.45)}
    else if(key==='chart'||key==='reverse')air(2100,.25,out,.57)
    else if(key==='lamp'||key==='torch')air(2000,.19,out,.112)
    else if(key==='behind'){tone(123,.063,bed,.33);tone(96,.048,bed,.42,.33)}
  }
  return {tick,action,step,source,resume:()=>void ctx.resume(),close:()=>void ctx.close()}
}
