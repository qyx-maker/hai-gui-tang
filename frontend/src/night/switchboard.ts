import * as T from 'three'
import {surface,sign,ink} from '../lib/ward/surfaces'
import {seamstress} from './seamstress'
import type {Shift} from './types'

export function boardHint(key:string,s:Shift['state']){
  if(key==='board'){
    if(s.stage===9)return '1　接原线　　2　交叉接空号'
    if(s.stage===0)return s.collected?'E　放下搪瓷杯':'E　查看交接'
    if(s.stage===6)return '3　换人重做回拨实验'
    if(s.stage===8)return '转身查看测试器'
    if(s.stage===1)return 'E　核对双联 · 摘下听筒'
    return 'E　取听筒　　1　回拨 307-02　　2　延时八秒'
  }
  if(key==='window2'&&!s.card)return 'E　抽出陪护证'
  if(key===s.cup&&s.card&&!s.collected)return 'E　拿起搪瓷杯'
  if(key==='window2'&&s.collected&&!s.placed)return 'E　签代班栏'
  if(key==='end'&&s.stage===7)return s.warned?'1　接听　 2　敲三下　 C 蹲下后 E 挑缝':'E　检查门边的电话'
  if(key==='meter'&&s.stage===8)return '1　摘机　　2　重接　　3　远端终止'
  if(s.stage===5&&s.carrier)return 'R　在东尽头放下听筒'
  return ''
}

export function switchboard(scene:T.Scene,camera:T.Camera,reduced:boolean,initial:Shift){
  scene.background=new T.Color(0x071419)
  scene.fog=new T.FogExp2(0x12202a,.063)
  const she=seamstress(scene)
  const paint=(color:number,map:T.Texture|null=null)=>new T.MeshStandardMaterial({color,map,roughness:.79})
  const wall=paint(0xafa48c,surface('wall')),tile=paint(0x576263,surface('floor'))
  const green=paint(0x43645e,surface('wall')),iron=paint(0x424441,surface('metal'))
  const wood=paint(0x734a36,surface('wood')),black=paint(0x1a1715),cloth=paint(0x897766,surface('cloth'))
  const enamel=paint(0xebe0bf),brass=paint(0xb28751)
  function box(x:number,y:number,z:number,w:number,h:number,d:number,m:T.Material,parent:T.Object3D=scene){
    const part=new T.Mesh(new T.BoxGeometry(w,h,d),m)
    part.position.set(x,y,z);parent.add(part)
    return part
  }
  function plaque(x:number,y:number,z:number,w:number,h:number,lines:string[]){
    const panel=box(x,y,z,w,h,.03,paint(0xffffff,sign(lines,'#dbceb1','#442d21',w/h)))
    if(z>0)panel.rotation.y=Math.PI
    return panel
  }
  const lamps:T.PointLight[]=[]
  function bulb(x:number,z:number){
    const l=new T.PointLight(x===0?0xffc17e:0x90bcb9,7,7,1.6)
    l.position.set(x,2.56,z);scene.add(l);lamps.push(l)
    box(x,2.91,z,1.45,.075,.21,new T.MeshBasicMaterial({color:x===0?0xffd7a6:0x93b8bf}))
  }
  scene.add(new T.HemisphereLight(0xaac5dc,0x555240,.52))
  const torch=new T.SpotLight(0xffebc6,10,14,.48,.74,1.2)
  torch.target.position.z=-5;camera.add(torch,torch.target)
  box(0,-.1,0,25,.2,6,tile)
  box(0,3.2,0,25,.2,6,wall)
  for(const side of [-1,1]){
    box(12.3*side,1.55,0,.24,3.1,6,green)
    for(let x=-11;x<=11;x+=2){
      box(x,1.55,side*2.96,2,3.1,.2,wall)
      box(x,.59,side*2.83,1.99,1.18,.12,green)
      box(x,1.17,side*2.74,2,.09,.09,wood)
      box(x,.09,side*2.74,2,.18,.1,iron)
      if(side===1&&Math.abs(x)>2){
        box(x,2,2.76,1.76,1.24,.08,iron)
        for(const d of [-.41,.41])box(x+d,2,2.69,.77,1.1,.04,paint(0x345265,surface('rain')))
      }
    }
    box(0,2.86,side*2.44,24,.08,.1,iron)
  }
  for(const x of [-10,-5,0,5,10])bulb(x,0)
  const doors=[-7,7].map(x=>{
    for(const side of [-1,1])box(x,1.55,side*2.72,.34,3.1,.18,wood)
    box(x,2.92,0,.34,.32,5.6,wood)
    return box(x,1.4,0,.18,2.8,5.45,green)
  })
  for(const [id,[x,z,name]] of Object.entries(initial.map.stations)){
    plaque(x,2.3,z,1.65,.32,[name])
    if(id==='board'||id==='meter')continue
    box(x,1.11,-2.71,1.57,2.22,.13,wood)
    box(x,1.66,-2.62,1.26,.72,.08,iron)
    box(x,1.66,-2.56,1.15,.62,.04,paint(0x547177,surface('rain')))
    box(x,1,-2.48,1.7,.08,.45,wood)
    box(x+.45,1.12,-2.4,.24,.16,.23,black)
    box(x+.45,1.24,-2.4,.36,.07,.11,black)
  }
  box(0,.49,-2.5,3,.98,.65,green)
  box(0,1,-2.46,3.1,.09,.8,wood)
  box(0,1.56,-2.6,2.22,1.02,.21,iron)
  const leds:T.MeshBasicMaterial[]=[]
  for(let n=0;n<24;n++){
    const x=(n%8-3.5)*.24,y=1.94-Math.floor(n/8)*.19
    box(x,y,-2.46,.132,.132,.08,brass)
    const m=new T.MeshBasicMaterial()
    const dot=new T.Mesh(new T.SphereGeometry(.052,12,8),m)
    dot.position.set(x,y,-2.4);scene.add(dot);leds.push(m)
  }
  const records=plaque(0,1.25,-2.41,1.87,.32,['02:11   307-02     /     02:11   ——','维修带   02:17   持续呼叫'])
  const blank=plaque(0,1.25,-2.41,1.87,.32,['02:11  ——    /    02:11  ——','请复原空号接线'])
  const steam=plaque(-4,1.65,-2.5,1.46,.46,['她醒了以后','为什么又回去了？'])
  const card=plaque(-4,1.16,-2.38,.69,.25,['周桂兰　陪护一人'])
  const cup=new T.Mesh(new T.CylinderGeometry(.09,.08,.17,20),enamel)
  scene.add(cup);box(0,0,.081,.08,.033,.02,green,cup)
  const receiver=new T.Group();scene.add(receiver)
  box(0,0,0,.36,.05,.08,black,receiver)
  for(const x of [-.15,.15])box(x,-.035,0,.09,.11,.12,black,receiver)
  plaque(0,1.92,2.65,2.1,.45,['11 摘机　14 重接　17 终止'])
  box(0,1.2,2.59,2,.94,.2,iron)
  const pins=[-1,0,1].map(i=>box(i*.56,1.31,2.39,.095,.38,.23,brass))
  const curtains=[8,11.7].map(x=>{
    const g=new T.Group();scene.add(g);g.position.set(x,1.52,-2.75)
    for(let i=0;i<28;i++)box(i%2*.07,0,i*.2,.08,3,.23,cloth,g)
    return g
  })
  const print=new T.Mesh(new T.PlaneGeometry(.44,.88),new T.MeshBasicMaterial({map:ink(256,512,c=>{
    c.fillStyle='#701811'
    for(const x of [63,192]){
      const d=x<128?1:-1
      function spot(a:number,b:number,w:number,h:number){
        c.beginPath();c.ellipse(a,b,w,h,d*.15,0,Math.PI*2);c.fill()
      }
      spot(x,327,29,56);spot(x,207,38,64);spot(x-14*d,258,18,50)
      for(let i=0;i<5;i++)spot(x+d*(28-i*15),117+i*6,11-i,16-i)
    }
  }),transparent:true}))
  print.rotation.x=-Math.PI/2;scene.add(print)
  const echo=new T.PointLight(0xff4832,0,2.6)
  scene.add(echo)
  let serial=-1,at=0
  function tick(t:number,dt:number,s:Shift['state'],on:boolean){
    torch.visible=on
    doors[0].visible=s.door==='east'||s.door==='closed'
    doors[1].visible=s.door==='west'||s.door==='closed'
    cup.visible=!s.collected||s.placed
    cup.position.set(s.placed?-.85:initial.map.stations[s.cup][0],1.14,-2.31)
    blank.visible=s.tape==='blank'&&!s.placed
    records.visible=!blank.visible
    steam.visible=!!s.ending
    card.visible=!s.card
    receiver.visible=!s.carrier
    receiver.position.set(s.dropped[0]??.5,s.dropped.length?.1:1.13,s.dropped[1]??-2.2)
    pins.forEach((pin,i)=>pin.rotation.x=i<s.teeth?1.1:0)
    const lit=({'307-02':1,'西分机':16,'空号':23} as Record<string,number>)[s.lamp]
    leds.forEach((m,i)=>m.color.setHex(i===lit?0xff3820:0x201619))
    curtains.forEach(g=>g.scale.z=T.MathUtils.damp(g.scale.z,s.trapped?1:.044,6,dt))
    if(serial!==s.serial){serial=s.serial;at=t}
    if(s.source.length)echo.position.set(s.source[0],s.dropped.length&&s.stage===6?.22:1.35,s.source[1])
    echo.intensity=s.source.length&&t-at<3?1.8+Math.cos((t-at)*19):0
    print.visible=s.stage===5||s.stage===6
    print.position.set(s.dropped[0]??s.source[0]??10,.012,s.dropped[1]??s.source[1]??0)
    lamps.forEach((l,i)=>l.intensity=s.trapped&&t-at>(4-i)*.32?.15:7)
    she(t,dt,{...s,stage:(s.stage===7&&s.warned)||(s.stage===8&&s.lamp==='307-02'&&t-at<2)?5:0},camera,false,reduced)
    return 0
  }
  function dispose(){
    scene.traverse(n=>{
      if(n instanceof T.Mesh){
        n.geometry.dispose()
        for(const m of [n.material].flat()){m.map?.dispose();m.dispose()}
      }
    })
  }
  return {tick,dispose}
}
