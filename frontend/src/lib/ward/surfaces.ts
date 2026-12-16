import * as T from 'three'

type Brush = CanvasRenderingContext2D
export function ink(w:number,h:number,paint:(c:Brush)=>void) {
  const a=document.createElement('canvas')
  a.width=w; a.height=h
  paint(a.getContext('2d')!)
  const t=new T.CanvasTexture(a)
  t.colorSpace=T.SRGBColorSpace
  t.anisotropy=4
  return t
}
let seed=823
export function random() {
  seed=seed*16807%2147483647
  return seed/2147483647
}
function grain(c:Brush, strength:number) {
  const a=c.getImageData(0,0,c.canvas.width,c.canvas.height)
  for(let i=0;i<a.data.length;i+=4) {
    const d=(random()-.5)*strength
    for(let j=0;j<3;j++) a.data[i+j]+=d
  }
  c.putImageData(a,0,0)
}

function blot(c:Brush,x:number,y:number,r:number,color:string) {
  const g=c.createRadialGradient(x,y,0,x,y,r)
  g.addColorStop(0,color);g.addColorStop(1,'transparent')
  c.fillStyle=g;c.fillRect(x-r,y-r,2*r,2*r)
}

export function surface(kind:'wall'|'floor'|'cloth'|'metal'|'ceiling'|'shade'|'wood'|'rain') {
  const map=ink(768,768,c=>{
    if (kind==='shade') {
      blot(c,384,384,380,'#000d')
      return
    }
    c.fillStyle=({wall:'#cbc8ae',floor:'#73776e',cloth:'#d3cdb2',metal:'#a6a694',wood:'#755335',ceiling:'#9b9988',rain:'#203445'})[kind]
    c.fillRect(0,0,768,768)
    if (kind==='wall') {
      c.fillStyle='#567e71'; c.fillRect(0,406,768,362)
      c.fillStyle='#2f574d'; c.fillRect(0,386,768,12)
      c.fillStyle='#283c36'; c.fillRect(0,735,768,33)
      c.fillStyle='#ceb16b';c.fillRect(0,403,768,2)
      for(let i=0;i<350;i++) {
        const x=random()*768,y=random()*768
        for(let j=0;j<18;j++) {
          c.fillStyle=random()>.5?'#332e221a':'#f2e6c221'
          c.fillRect(x+random()*15,y+random()*20,random()*5,random()*5)
        }
      }
      for(let i=0;i<8;i++){
        let x=random()*768, y=random()*500
        c.strokeStyle='#39352670'; c.lineWidth=.9
        c.beginPath();c.moveTo(x,y)
        for(let j=0;j<34;j++) { x+=random()*7-3.5; y+=random()*6; c.lineTo(x,y) }
        c.stroke()
      }
    }
    if(kind==='floor' || kind==='ceiling'){
      const step=kind==='floor'?96:192
      for (let i=0;i<768;i+=step) for(let j=0;j<768;j+=step) {
        c.fillStyle='rgba(18,20,17,'+(.08+random()*.18)+')';c.fillRect(i,j,step,step)
        c.strokeStyle='#121710a6';c.lineWidth=2;c.strokeRect(i,j,step,step)
        c.strokeStyle='#f7ecc239';c.lineWidth=1;c.strokeRect(i+2,j+2,step-4,step-4)
      }
      if(kind==='floor')for(let i=0;i<14000;i++){
        c.fillStyle=random()<.4?'#1417135d':'#e0dbb342'
        c.fillRect(random()*768,random()*768,random()*2,random()*3)
      }
    }
    if(kind==='cloth'){
      for(let j=0;j<768;j+=6){
        c.fillStyle='#625d4930'; c.fillRect(0,j,768,1)
        c.fillStyle='#f9f4dd50'; c.fillRect(j,0,2,768)
      }
    }
    if(kind==='rain'){
      for(let i=0;i<240;i++){
        const x=random()*768,h=random()*360
        c.fillStyle='#101c26'; c.fillRect(x,768-h,65,h)
        for(let j=0;j<h;j+=21){
          c.fillStyle=random()>.88?'#b99969':'#324858'
          c.fillRect(x+7,777-h+j,8,13)
        }
      }
    }
    for(let i=0;i<520;i++){
      const x=random()*768, y=random()*768
      blot(c,x,y,random()*70,random()<.8?'#271e1017':'#eae8cd15')
      if(kind==='metal'){
        const wear=Math.abs(x-384)+Math.abs(y-384)>447
        blot(c,x,y,random()*(wear?19:6),wear?'#76341499':'#523a2243')
        c.fillStyle='#60331032';c.fillRect(x,y,random()*2,random()*49)
      }
      if(kind==='wall'||kind==='rain'||kind==='wood') {
        c.fillStyle=kind==='rain'?'#a6e4ff55':'#3513060d'
        c.fillRect(x,kind==='wall' && i%2===0?0:y,random()*3,random()*150)
      }
    }
    if (kind==='wall'){
      const g=c.createLinearGradient(0,0,0,768)
      g.addColorStop(0,'#080f11b5');g.addColorStop(.17,'#10130b08')
      g.addColorStop(.72,'#18160811');g.addColorStop(1,'#080b09c9')
      c.fillStyle=g;c.fillRect(0,0,768,768)
    }
    grain(c,kind==='floor'?24:36)
  })
  map.wrapS=map.wrapT=T.RepeatWrapping
  return map
}

export function stain(hand=false,shadow=false) {
  return ink(512,512,c=>{
    c.fillStyle='#520a05'
    if(hand){
      // A continuous contour with flexed knuckles and a shortened little finger.
      const handprint=new Path2D([
        'M 196 379 C 178 325 164 317 147 290 Q 133 257 102 218',
        'C 81 184 95 170 117 184 C 139 198 149 231 172 231',
        'Q 182 217 163 164 L 145 99 C 141 80 160 72 168 89',
        'L 194 155 Q 209 187 212 162 L 201 58 Q 202 33 220 42',
        'C 232 48 232 98 241 124 Q 245 165 254 159',
        'L 267 62 C 272 37 292 45 291 63 L 285 123',
        'C 283 153 280 185 291 178 L 316 124 Q 325 110 339 122',
        'Q 344 130 332 164 C 300 250 344 282 282 375',
        shadow?'L 307 558 L 189 543 Z':'Q 243 404 196 379 Z'
      ].join(' '))
      if(shadow){
        c.filter='blur(10px)'
        c.fillStyle='#100806'
        c.fill(handprint)
        c.filter='none'
        return
      }
      c.fill(handprint)
      for(let i=0;i<11;i++) c.fillRect(random()*81+199,349,1+random()*4,random()*141)
      for(let i=0;i<140;i++) blot(c,random()*208+134,random()*145+193,random()*12,'#630a03ca')
      c.globalCompositeOperation='destination-out'
      c.strokeStyle='#0009';c.lineWidth=6
      c.stroke(new Path2D('M172 215 Q240 232 206 348 M216 246 Q239 213 311 209 M222 268 Q274 244 300 252'))
      for(let i=0;i<4000;i++) c.fillRect(random()*290+78,random()*389+20,random()*10,random()*6)
    } else {
      c.translate(256,256)
      blot(c,0,0,200,'#6f0a03')
      for(let i=0;i<660;i++) {
        const r=random()*212,a=random()*Math.PI*2
        const x=r*Math.cos(a),y=r*Math.sin(a)
        blot(c,x,y,random()*(r>150?9:38),random()>.55?'#390702ec':'#811000c4')
      }
    }
    grain(c,38)
  })
}

export function dressing(){
  return ink(256,704,c=>{
    c.fillStyle='#cbbc94';c.fillRect(0,0,256,704)
    for(let i=0;i<270;i++) {
      const x=random()*320-69
      const y=223+Math.sin(.03*x)*51+random()**2*213
      blot(c,x,y,random()*68,random()>.4?'#691206aa':'#470d09cc')
    }
    c.fillStyle='#2a3033';c.font='bold 41px serif'
    c.fillText('拳 赛  检 录',23,516,210)
    c.fillText('98.11.16',37,576)
    for(let i=0;i<704;i+=4){
      c.fillStyle='#59432854';c.fillRect(0,i,256,1)
      c.fillStyle='#ead9b156';c.fillRect(i,0,1,704)
    }
    grain(c,61)
  })
}

export function sign(lines:string[],bg:string,fg:string,ratio=3) {
  const h=Math.round(768/ratio)
  return ink(768,h,c=>{
    c.fillStyle=bg;c.fillRect(0,0,768,h)
    c.lineWidth=5;c.strokeStyle=fg;c.strokeRect(13,13,742,h-26)
    c.fillStyle=fg;c.textAlign='center';c.textBaseline='middle'
    const line=(h-40)/lines.length
    lines.forEach((s,i)=>{
      c.font='bold '+Math.min(line*.75,660/Math.max(s.length*.8,1))+'px "Songti SC",serif'
      c.fillText(s,384,22+line*(i+.5),685)
    })
    grain(c,26)
  })
}

export function chart(rows:string[],back:boolean) {
  return ink(680,940,c=>{
    c.fillStyle='#dfd4ae';c.fillRect(0,0,680,940)
    for(let i=0;i<170;i++) blot(c,random()*680,random()*940,random()*56,'#83492d21')
    c.fillStyle='#262420'; c.textAlign='center'
    c.font='bold 51px "Songti SC",serif'
    c.fillText(back?'入 院 病 史':'住 院 收 费 存 根',340,138)
    c.font='25px serif'; c.fillText('市第二人民医院     ·     内科住院部',340,200)
    c.strokeStyle='#453e32'; c.lineWidth=2; c.strokeRect(52,244,576,565)
    c.textAlign='left'; c.font='33px "STKaiti",serif'
    rows.forEach((s,i)=>{
      c.beginPath(); c.moveTo(52,244+i*94);c.lineTo(628,244+i*94);c.stroke()
      c.fillText(s,76,304+i*94)
    })
    c.translate(500,725);c.rotate(-.32)
    c.strokeStyle=c.fillStyle='#a0291bba';c.lineWidth=6;c.strokeRect(-90,-54,180,108)
    c.font='bold 48px serif'; c.fillText(back?'存 档':'收 讫',-62,17)
    grain(c,32)
  })
}

// Long irregular runs below a leaking pipe. The edge of the damp plaster dries first.
export function damp(){
  return ink(512,512,c=>{
    for(let i=0;i<880;i++){
      const x=random()*512,depth=50+90*Math.sin(x*.023)+50*Math.cos(x*.07)
      c.globalAlpha=Math.min(1,x/95,(512-x)/95)
      const h=random()*Math.max(35,depth)
      blot(c,x,h,random()*51,'#24170933')
      const g=c.createLinearGradient(0,h,0,h+180)
      g.addColorStop(0,'#331a0860');g.addColorStop(1,'#43311900')
      c.fillStyle=g;c.fillRect(x,h,random()*4,random()*223)
    }
    grain(c,39)
  })
}

export function reflection(bars:boolean){
  return ink(512,768,c=>{
    const v=c.createLinearGradient(0,0,0,768)
    v.addColorStop(0,'#ffffff00');v.addColorStop(.27,'#ffffffd4')
    v.addColorStop(1,'#ffffff00')
    c.fillStyle=v
    for(let i=0;i<768;i++){
      const jitter=random()*16+Math.cos(i*.71)*8
      c.globalAlpha=.32+random()*.68
      if(bars){
        if(i>324 && i<342)continue
        for(let j=0;j<6;j++)c.fillRect(10+j*82+i*.021,i,72,1)
      }else{
        for(const a of [-1,1])c.fillRect(233+jitter+a*43+(random()-.5)*40,i,random()*64,1)
      }
    }
    c.globalCompositeOperation='destination-out';c.globalAlpha=1
    for(let i=0;i<760;i++)blot(c,random()*512,random()*768,random()*32,'#000b')
  })
}

export function register(calendar=false){
  return ink(512,672,c=>{
    c.fillStyle='#dcd1aa';c.fillRect(0,0,512,672)
    c.fillStyle='#802914';c.fillRect(0,0,512,99)
    c.textAlign='center';c.font='bold 47px serif';c.fillStyle='#ede2ba'
    c.fillText(calendar?'一九九八  ·  十一月':'住 院 须 知',256,66)
    if(calendar){
      c.font='bold 35px serif'
      for(let i=0;i<30;i++){
        const x=46+i%7*70,y=174+Math.floor(i/7)*100
        c.fillStyle=i%7?'#30332a':'#902114'
        c.fillText(String(i+1),x,y)
        if(i<16){
          c.strokeStyle='#7c2d23';c.lineWidth=4;c.beginPath()
          c.moveTo(x-28,y+10);c.lineTo(x+random()*24+10,y-37);c.stroke()
        }
      }
      c.strokeStyle='#88160b';c.beginPath();c.ellipse(186,363,34,38,.5,0,Math.PI*2);c.stroke()
    }else{
      c.fillStyle='#2e3028';c.font='bold 26px serif'
      const lines=['一　凭住院证办理手续','二　探病请先到护士站登记','三　病区内禁止吸烟','四　切勿擅自调节输液速度','五　晚九点后请保持安静']
      lines.forEach((s,i)=>c.fillText(s,256,166+i*87))
      c.fillText('市第二人民医院　护理部',256,618)
    }
    for(let i=0;i<126;i++)blot(c,random()*512,random()*672,random()*65,'#4f250d29')
    grain(c,35)
  })
}

export function clock(){
  return ink(400,400,c=>{
    c.translate(200,200);c.fillStyle='#cecaac';c.beginPath();c.arc(0,0,198,0,Math.PI*2);c.fill()
    c.fillStyle='#29211b';c.font='bold 40px serif';c.textAlign='center'
    for(let i=0;i<60;i++){
      const a=i*Math.PI/30
      if(i%5===0)c.fillText(String(i/5||12),Math.sin(a)*146,13-Math.cos(a)*146)
      c.save();c.rotate(a);c.fillRect(-2,-184,4,12);c.restore()
    }
    for(const [a,l] of [[1.2,100],[3.48,139]]){
      c.save();c.rotate(a);c.fillRect(-6,-l,12,l+14);c.restore()
    }
    grain(c,32)
  })
}
