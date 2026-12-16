// 舞台固定为 800 × 400。每一格都按当时的物件位置重绘，声源以刻线标出。
import { drawEtching } from "./etching";

const soot = "#0b1115", ink = "#101c23", shade = "#23343b", ash = "#49606a";
const mist = "#8fa39c", paper = "#d8c9a3", bone = "#f1e2bb", red = "#bb4333", rust = "#662621";

export function drawFrame(canvas: HTMLCanvasElement, id: string, frame: number, width = 960) {
  canvas.width = width;
  canvas.height = width / 2;
  const g = canvas.getContext("2d", { willReadFrequently: true });
  if (!g) return;
  g.scale(width / 800, width / 800);
  const c = g;
  let seed = 47;
  const rnd = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
  type Paint = string | CanvasGradient;
  function box(x: number, y: number, w: number, h: number, fill: Paint) {
    c.fillStyle = fill; c.fillRect(x, y, w, h);
  }
  function path(d: string, fill: Paint) {
    c.fillStyle = fill; c.fill(new Path2D(d));
  }
  function line(d: string, paint: Paint, weight = 1) {
    c.strokeStyle = paint; c.lineWidth = weight; c.stroke(new Path2D(d));
  }
  function oval(x: number, y: number, rx: number, ry: number, fill: Paint) {
    c.beginPath(); c.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2); c.fillStyle = fill; c.fill();
  }
  function at(x: number, y: number, scale: number, fn: () => void, mirror = false) {
    c.save(); c.translate(x, y); c.scale(mirror ? -scale : scale, scale); fn(); c.restore();
  }
  function light(x: number, y: number, r: number, color: string) {
    const l = c.createRadialGradient(x,y,0,x,y,r);
    l.addColorStop(0, color); l.addColorStop(1, color.slice(0, 7) + "00");
    box(x-r,y-r,2*r,2*r,l);
  }
  function plank(x: number, y: number, w: number, h: number, base: string, edge: string) {
    box(x,y,w,h,base); box(x,y,w*.035,h,edge);
    for (let i=0;i<w*.4;i++) {
      const u = x + rnd()*w, v=y+rnd()*h;
      line(`M${u} ${v}q${rnd()*6-3} -15 0 -${Math.min(v-y,rnd()*130)}`, rnd()>.55?"#00000040":"#dace991b",.4+rnd()*2);
    }
  }
  function lattice(x: number, w: number) {
    box(x,0,w,275,shade); light(x+w*.42,125,w*.8,"#c6ceae9c");
    for(let i=0;i<10;i++) {
      box(x+w*i/9,0,5,275,ink);
      if (i%3===0) box(x+w*i/9,0,9,275,soot);
    }
    for (const y of [24,33,95,175,235,245,264]) box(x,y,w,5,ink);
    for (let i=0;i<w/2;i++) box(x+rnd()*w,rnd()*245,1,rnd()*30,"#e2edce47");
  }
  function inside() {
    for(let x=0;x<800;x+=52) plank(x,0,51,285,shade,ink);
    box(0,274,800,24,soot); box(0,298,800,102,shade);
    for(let i=-8;i<=8;i++) line(`M${400+50*i} 298l${36*i} 102`,ink,3);
    for(let i=0;i<130;i++) box(rnd()*800,298+rnd()*102,rnd()*120,1,"#83928745");
    lattice(54,207); lattice(559,221);
    light(377,130,255,"#e2ac634a");
  }
  function wild() {
    box(0,0,800,400,ash); light(401,143,361,"#ffd391a0");
    oval(461,105,58,58,paper);
    for(let k=0;k<3;k++){
      let y=110+k*47, d=`M0 400V${y}`;
      for(let x=0;x<=800;x+=5) {
        y+=(rnd()-.48)*14; d+=`L${x} ${y+Math.sin(x*.018+k*1.7)*23}`;
      }
      path(d+"V400Z",[mist,ash,shade][k]);
    }
    for(let j=0;j<125;j++) box(rnd()*800,85+rnd()*210,rnd()*190,rnd()*3,"#ecead62a");
  }
  function branch(x: number, y: number, len: number, a: number, depth: number) {
    const u=x+len*Math.sin(a),v=y-len*Math.cos(a);
    line(`M${x} ${y}L${u} ${v}`,soot, .32+len*.064);
    if (depth>0) for(const s of [-1,1]) branch(u,v,len*(.54+rnd()*.32),a+s*(.1+rnd()*.68),depth-1);
  }
  function candle(x: number, y: number, burning: boolean) {
    box(x-7,y,14,72,rust); box(x-6,y,7,65,red);
    line(`M${x} ${y}l-1 -9`,soot,2);
    if (burning) {
      light(x,y-12,98,"#ff90269e"); light(x,y-10,27,"#ffe07cdf");
      path(`M${x} ${y-3}q-11 -4 3 -30q8 32 -3 30`,bone);
    } else line(`M${x} ${y-10}c-28 -13 33 -30 -9 -62`,mist,1.5);
  }
  function robe(face: boolean) {
    path("M-49 2Q-57 -65 2 -66Q55 -64 49 0L36 35H-36Z",soot);
    path("M-40 15L-88 55L-102 182L-54 175L-70 273L67 279L54 175L105 177L90 54L32 15Z",rust);
    path("M-36 15L-85 56L-87 106L-38 82L-30 122L40 114L61 51L32 18Z",red);
    path("M-35 20L-6 66L-27 106L-16 111L43 25L30 22L0 56L-23 15Z",paper);
    for(let i=0;i<11;i++) line(`M${-68+i*13} 260L${-40+i*8} 129`,soot,1.5);
    box(-48,105,100,21,ink);
    if(face) {
      path("M-40 -21L-26 -40L34 -26L41 -9L32 16L9 31L-14 28L-34 14Z",bone);
      path("M10 -33L34 -26L41 -9L32 16L9 31L17 7Z","#bba786");
      for(const i of [-1,1]) { oval(i*26,6,8,6,red); line(`M${i*26} -20l${-i*14} -2`,soot,2.3); }
      path("M-9 15L1 13L10 14L4 18L-4 18Z",rust);
    }
    for(const i of [-1,1]) {
      oval(i*43,-48,17,20,soot); line(`M${i*50} -35l${-i*13} -10`,red,4);
      oval(i*17,-8,6,4.5,face ? (frame === 3 ? paper : soot) : bone);
      if(!face) oval(i*17,-8,3,4,soot);
    }
    for(let i=0;i<11;i++) line(`M${i*7-36} -48q-6 -1 -9 21`,"#76919960");
  }
  function person() {
    path("M-22 -33Q-19 -55 4 -52Q26 -51 22 -29L25 -16L19 -13Q20 0 10 0L11 10L34 23L42 90L31 95L28 144L34 152H-44L-33 91L-39 90L-35 22L-13 10L-12 -1Q-27 -7 -22 -33",soot);
    path("M-30 28L-18 17L4 49L-11 39L-27 80Z",shade);
    line("M3 -51Q23 -52 22 -31L26 -17L19 -16",mist,1.5);
  }
  function hand() {
    path("M-19 1L3 -13L43 -25Q69 -40 73 -34L58 -21Q93 -32 103 -25L79 -17Q100 -20 101 -14L79 -9Q94 -10 94 -4L64 0L75 5Q73 9 57 7L36 1L8 11Z",paper);
    line("M36 -8L80 -22M44 -5L84 -15M49 -2L78 -8",shade,1);
  }
  function mirror() {
    inside();
    path("M226 400L246 47Q394 -30 564 46L598 400Z",soot);
    line("M241 386L257 54Q400 -15 552 54L582 386","#976d3e",5);
    c.save(); c.clip(new Path2D("M254 378L268 62Q401 0 542 62L569 378Z"));
    box(235,0,371,391,ash); light(398,145,165,"#eee3ae9a");
    plank(312,66,180,225,ink,shade);
    plank(320,79,80,207,"#665442",mist); plank(407,79,77,207,"#53473f",ash);
    box(290,62,222,14,soot);
    box(395,77,frame<2?6:frame===2?25:46,211,soot);
    box(393,78,2,208,frame>=2?red:rust);
    oval(384,176,4,6,paper); oval(frame<2?417:frame===2?429:454,176,4,6,paper);
    if(frame===3) at(416,171,.94,()=>{
      hand(); line("M22 -21L27 7",red,5); oval(21,9,5,6,bone); oval(34,10,5,6,bone);
    },true);
    oval(389,345,122,15,ink);
    if(frame===0) at(391,172,1.17,()=>{
      person(); path("M-26 -26Q-9 -75 24 -22L20 58L5 11L-28 71Z",soot);
      for(let i=0;i<8;i++) oval(0,i*10,13-i,10,ink);
    });
    for(const x of [323,443]) {
      box(x,203,13,150,soot); box(x,203,3,145,"#996348");
      oval(x+6,205,10,9,rust);
    }
    for(const y of [215,251,296]) {box(317,y,145,15,soot);box(317,y,142,3,"#885438");}
    for(let i=0;i<35;i++) line(`M${300+rnd()*238} 42l-92 310`,"#c7e4ec0a",rnd()*12);
    c.restore();
    box(0,354,800,46,soot); candle(195,288,true); candle(632,285,false);
    branch(684,367,94,-.1,5);
  }

  box(0,0,800,400,ink);
  switch(id) {
    case "slow_reflection": mirror(); break;
    case "paper_children": {
      inside();
      for (const x of [113,189,592,679]) {
        line(`M${x} 0v215`,soot,2);
        for(let i=0;i<8;i++) path(`M${x-12} ${i*24}l26 6l-3 17l-11 -7l-14 3Z`,i%2?ash:mist);
      }
      light(389,132,186,"#edd79190");
      at(412,108,1.16,()=>{
        robe(frame>0);
        if(frame===3) {
          at(-61,131,.76,hand); at(65,126,.77,hand,true);
        }
      });
      if(frame===2) {
        path("M0 400L0 69Q103 7 191 10C291 -6 334 20 351 69L372 118L356 124Q364 156 347 158L302 164L326 202Q396 207 433 400Z",soot);
        line("M352 72L370 117L357 122M334 90l15 3",ash,3);
        at(516,150,.96,hand,true);
      }
      box(0,342,800,58,soot); candle(248,280,true); candle(579,280,true);
      break;
    }
    case "sealed_well": {
      inside();
      c.save(); c.translate(frame<2?36:-52,0);
      plank(490,118,95,170,ink,ash);
      path("M503 114L575 112L593 229L524 247Z","#407486");
      for(let i=0;i<8;i++) line(`M${508+i*9} 116l18 113`,mist,1.2);
      if(frame<2) box(514,99,102,148,ink);
      for (const x of [239,516]) box(x,247,22,115,soot);
      path("M243 163H520L572 251H198Z","#976c47");box(198,251,374,28,soot);
      for(const [x,y] of [[288,219],[372,181],[402,227]]) {
        path(`M${x-31} ${y}q28 49 62 0Z`,mist); oval(x,y,31,10,bone);
        if(frame>0) for(let i=0;i<40;i++)oval(x-13+rnd()*29,y+rnd()*9-3,1+rnd()*4,rnd()*3,soot);
      }
      if(frame===3) for(let i=0;i<5;i++) oval(476+i*6,195-Math.sin(i*.89)*6,2.6,5,rust);
      c.restore();
      c.strokeStyle=soot;c.lineWidth=256;c.beginPath();c.ellipse(401,201,395,306,0,0,Math.PI*2);c.stroke();
      for(let i=0;i<24;i++) {const a=2*Math.PI*i/24;c.beginPath();c.ellipse(401,201,288,199,0,a,a+.246);c.strokeStyle=i%2?shade:ink;c.lineWidth=34;c.stroke();}
      line("M182 0Q251 80 159 353",paper,7); break;
    }
    case "last_bus": {
      wild(); branch(53,325,166,.32,7);
      box(0,270,800,130,ink);
      for(let i=0;i<170;i++)box(rnd()*770,rnd()*116+280,rnd()*81,rnd()*3,ash);
      path("M0 263H800V400H690Q573 170 328 400H0Z",soot);
      box(0,260,800,7,ash);
      for(let i=0;i<22;i++)box(301+i*25,236,6,25,ink);
      box(302,234,498,3,ink);
      for (const x of frame===3?[140,729]:[140]) {
        box(x,98,6,164,soot); oval(x+3,100,28,28,rust); oval(x+3,100,22,22,bone); box(x-11,97,28,6,red);
      }
      if(frame<2)at(203,153,.72,person);
      at([272,408,272,505][frame],152,.92,()=>{
        path("M0 102L2 14Q8 -1 28 0H201Q212 2 214 21L221 100Z",rust);
        box(2,17,213,45,soot);box(0,66,216,5,paper);
        for(let i=0;i<5;i++)box(8+i*41,21,36,35,i===4||(frame===3&&i===0)?paper:ash);
        for(const x of [42,178]) {oval(x,100,20,20,soot);oval(x,100,9,9,ash);}
        box(208,81,13,7,bone); light(227,81,41,"#ffdc91b8");box(0,84,7,8,red);
      });break;
    }
    case "the_third_minute": {
      inside(); box(265,0,275,318,soot); box(281,2,239,298,ash);
      light(382,202,157,"#c1d1cecb"); branch(359,282,91,-.4,5);
      for(let i=0;i<210;i++)box(rnd()*231+282,rnd()*273,1,rnd()*21,"#c4dce783");
      if(frame===0||frame===3)plank(272,0,258,310,rust,red);
      else {
        oval(448,246,43,11,ink); box(406,221,85,24,paper);
        for(let i=0;i<3;i++) at(425+i*22,188,.48,()=>candle(0,0,frame===1));
        plank(274,0,48,309,rust,red);
      }
      box(0,347,800,53,soot); box(199,316,159,48,rust);oval(279,316,80,15,bone);
      for(let i=0;i<3;i++)candle(239+i*40,246,frame!==3);
      line("M198 387Q468 369 509 334T649 340",red,4);break;
    }
    case "night_watch": {
      inside(); box(0,0,800,310,"#0c111b52");
      for(const i of [0,1])at(i?800:0,0,1,()=>{
        light(244,115,136,"#f6dc9655");at(229,160,1.38,person);
        const knock=frame>=2+i;
        const x=knock?364:!i&&frame===1?140:307;
        line(`M217 243L${x} 208`,soot,28);
        line(`M${x-25} 181q-38 -6 -3 36`,paper,6);
        box(x-25,177,51,51,paper); box(x-24,180,50,7,red);oval(x,176,27,6,bone);
      },i===1);
      box(397,0,6,400,mist); if(frame>=2)for(let i=0;i<(frame===3?3:2);i++)oval(398+i*3,193+i*24,8,7,paper);
      box(0,292,800,108,soot);candle(91,235,true);candle(709,235,true);break;
    }
    case "echo_valley": {
      wild();path("M0 0L101 82L196 135L283 302L432 400H0ZM800 0L631 257L572 400H800Z",ink);
      path("M0 200L355 216L414 231L379 255L389 275L308 400H0Z",soot);
      branch(79,236,111,.25,7);branch(762,260,122,-.43,6);
      at(219,155,.41,person); if(frame===0)line("M218 173l61 -26",soot,8);
      if(frame<2)at(301,128,.64,person);
      else {c.save();c.translate(340,204);c.rotate(1.37);c.scale(.65,.65);person();c.restore();}
      at(frame<2?349:238,frame<2?154:214,.8,()=>{
        line("M-49 5L11 -2",mist,4);for(let i=0;i<8;i++)oval(rnd()*34-12,rnd()*26-19,6,6,i%3?red:paper);
      });
      if(frame===0||frame===3) at(frame===0?500:407,frame===0?307:178,1,()=>{
        for(let i=0;i<26;i++){const h=4+Math.abs(Math.sin(i*.31))*34;box(i*4,-h*.5,2,h,bone);}
      });break;
    }
    case "the_fourth_beat": {
      inside(); plank(303,0,195,315,soot,ink);plank(316,0,81,307,rust,red);plank(401,0,81,307,rust,red);
      for(const x of [379,416]){oval(x,157,11,14,paper);oval(x,161,8,12,soot);}
      if (frame===1||frame===2)box(458,39,14,85,bone);
      oval(188,203,83,83,"#987243");oval(188,203,75,75,ink);oval(188,203,70,70,"#bd9863");oval(188,203,33,33,"#795331");
      line("M120 160L184 10L257 160",soot,6);
      for(let i=0;i<[3,2,3,4][frame];i++)line(`M${253+i*20} 139q27 62 0 124`,bone,6);
      line("M518 143q39 55 0 117","#f8674c",7); break;
    }
    case "demo_lamp": {
      inside(); plank(319,8,154,284,soot,shade);
      if(frame>=2) box(457,8,16,283,bone);
      if(frame===3) path("M457 291H473L608 400H517Z",paper);
      line("M389 0V96",soot,4); path("M339 126L366 86H412L441 126Z",rust);
      if(!frame){light(389,142,148,"#ffcb7ba8");oval(389,127,49,7,bone);}
      break;
    }
    default: drawEtching(c,id);
  }

  // 套印时的粗纸纤维。固定随机序列，回拨时不会把游动噪点误当物证。
  seed=311;
  const img = c.getImageData(0,0,width,width/2), src=img.data.slice();
  const stride=width*4;
  for(let y=0;y<width/2;y++) for(let x=0;x<width;x++){
    const idx=(y*width+x)*4;
    const f=(x/width-.5)**2+(.5-y*2/width)**2;
    const dx = Math.round((rnd()-.5)*width/480);
    const shift=idx + (x>2 && x<width-3 ? dx*4:0);
    const noise = (rnd()-.5)*30 + (rnd()<.017?rnd()*45:0);
    const darken=1.1-Math.max(0,f-.075)*1.91;
    for(let k=0;k<3;k++)img.data[idx+k]=src[shift+k]*darken+noise;
    if(y>1 && src[idx+1]-src[idx+1-stride]>65) img.data[idx]+=22;
  }
  c.putImageData(img,0,0);
}
