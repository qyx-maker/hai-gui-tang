<script setup lang="ts">
import {computed, nextTick, onBeforeUnmount, onMounted, ref, watch} from 'vue'
import {chatColor} from '../lib/chatColor'
import {roles, type Role, type Shift, type Packet, type Line} from './types'
import type {explore} from './explore'

const props=defineProps<{token:string}>()
const images=import.meta.glob('./art/*.png',{eager:true,import:'default'}) as Record<string,string>
const image=(id:string)=>images['./art/'+id+'.png']
const shift=ref<Shift>()
const second=computed(()=>shift.value?.state.chapter===2)
const posts={doctor:'307 · 核对压印与时间',nurse:'接线板 · 比对灯格与铃声',family:'登记窗 · 认领陪护证与搪瓷杯',orderly:'走廊 · 追查移动的线路'}
const me=computed(()=>shift.value?.members.find(m=>m.id===shift.value?.me))
const reel=ref(-1),heading=ref('')
const track=computed(()=>{
  const n=reel.value
  if([11,12,14].includes(n))return n===14?'—— 咚 ——':'咚。'
  if(n>=16&&n<=18)return '女人贴近话筒。床上的人吸了一口气。'
  if(n<8)return '雨声。玻璃杯里掉进一颗硬东西。'
  if(n>21)return '针脚摩擦粗布。每一下，床板就响一下。'
  return '磁带底噪'
})
const closing=ref(false)
let endingTimer=0
const playing=computed(()=>!!(me.value?.role && shift.value?.live && (!shift.value.state.ending || closing.value)))
const saves=ref<{id:string;time:number;title:string}[]>([])
const status=ref<'gate'|'connecting'|'ready'|'offline'>('gate')
const code=ref(''), error=ref(''), hint=ref(''), note=ref(''), selected=ref<Role>('nurse')
const dossiers={
  doctor:['方静宜','七年前，那张死亡证明是我开的。我记得停笔时，床头的灯又亮了。'],
  nurse:['林秀娟','今晚要撤掉最后两张床。我带了两套干净被褥。谁都别问我为什么。'],
  family:['周明山','我是那对双胞胎的舅舅。昨晚守灵的时候，我姐的工牌还别在胸前。'],
  orderly:['郑福生','我推了半辈子车。空车过这道坎，只会响一下。你们待会儿听。'],
}
const turn=ref(0)
const guiding=ref(false)
const occupant=(role:Role)=>shift.value?.members.find(p=>p.role===role)
const canvas=ref<HTMLCanvasElement>(), input=ref<HTMLInputElement>(), records=ref<HTMLElement>()
type Panel='talk'|'ask'|'journal'|'map'|'pause'
const panel=ref<Panel>()
const drafts=ref({ask:'',talk:''})
const lastChat=ref<Line>(), lastAnswer=ref<Line>()
const color=(role:Role)=>chatColor(Object.keys(roles).indexOf(role))
const muted=ref(false), loading=ref(false)
let ws:WebSocket|undefined, game:ReturnType<typeof explore>|undefined
let chatTimer=0, answerTimer=0, noteTimer=0, errorTimer=0
function tell(text:string){
  note.value=text
  clearTimeout(noteTimer);noteTimer=window.setTimeout(()=>note.value='',Math.min(17000,Math.max(7200,text.length*155)))
}
function warn(text:string){
  error.value=text
  clearTimeout(errorTimer);errorTimer=window.setTimeout(()=>error.value='',6200)
}
function send(msg:Packet){
  if(ws?.readyState!==WebSocket.OPEN)return false
  ws.send(JSON.stringify(msg))
  return true
}
function connect(){
  status.value='connecting';error.value=''
  const socket=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/night')
  ws=socket
  socket.onopen=()=>send({token:props.token,adult:true})
  socket.onclose=e=>{
    if(ws!==socket)return
    clearTimeout(endingTimer)
    closing.value=false
    lastChat.value=undefined;lastAnswer.value=undefined;note.value=''
    status.value='offline';panel.value=undefined;shift.value=undefined
    warn(e.code===4002?'该账号已在另一窗口值班':e.code===4401?'登录已过期，请重新登录':'连接中断，可重新进入班次或从交接记录续玩。')
  }
  socket.onmessage=e=>{
    const m=JSON.parse(e.data)
    if(m.type==='ready'){status.value='ready';saves.value=m.saves}
    if(m.type==='error')warn(m.message)
    if(m.type==='note'){lastAnswer.value=undefined;tell(m.text)}
    if(m.type==='move' && shift.value && m.seam)shift.value.state.seam=m.seam
    if(m.type==='move'||m.type==='correct')game?.receive(m.id,m.pose)
    if(m.type!=='shift')return
    const before=shift.value, next:Shift=m
    if(next.state.ending && !before?.state.ending && playing.value){
      closing.value=true
      panel.value=undefined
      game?.release()
      endingTimer=window.setTimeout(()=>closing.value=false,5400)
    }
    shift.value=next;code.value=next.code
    if(!before)selected.value=(Object.keys(roles) as Role[]).find(r=>!occupant(r))??'nurse'
    const line=next.history.at(-1)
    if(line && before && line.seq!==before.history.at(-1)?.seq){
      if(line.kind==='talk'){
        lastChat.value=line;clearTimeout(chatTimer);chatTimer=window.setTimeout(()=>lastChat.value=undefined,6000)
      }else{
        lastAnswer.value=line;clearTimeout(answerTimer);answerTimer=window.setTimeout(()=>lastAnswer.value=undefined,7200)
      }
      if(records.value && records.value.scrollTop+records.value.clientHeight>=records.value.scrollHeight-40)
        nextTick(()=>records.value?.scrollTo(0,records.value.scrollHeight))
    }
    if(before && before.state.stage!==next.state.stage)guiding.value=false
    if(next.state.chapter===2){
      if(next.state.serial!==before?.state.serial&&next.state.sample)tell(next.state.sample)
      else if(next.live&&(!before?.live||next.state.stage!==before.state.stage))tell(next.intro)
    }
    else if(next.state.ending)tell(next.state.ending!=='repeat'?'电话安静下来。雨还在下。':'听筒已放回去，红灯却一直亮着。')
    else if(before && before.state.catches!==next.state.catches)tell('她循着脚步追回来了。镜面又被缝住。')
    else if(before && next.state.guard==='' && before.state.guard && next.state.stage===before.state.stage)tell('拖布声远了。按 C 蹲下再动。')
    else if(next.live && (!before?.live || next.state.stage!==before.state.stage))
      tell(next.notes.length && before && next.notes.at(-1)!==before.notes.at(-1)
        ?next.notes.at(-1)+'\n'+next.intro:next.intro)
    else if(before && next.state.evidence!==before.state.evidence && next.notes.length===before.notes.length)
      tell('有同伴找到了东西。问问对方刚才看到了什么。')
    else if(next.live && before && !before.state.traced && next.state.traced && next.notes.length===before.notes.length)
      tell('北楼的监护纸走动了。去核对床号，或问问窗边的同伴。')
    else if(next.live && before && !before.state.released && next.state.released && next.notes.length===before.notes.length)
      tell('雨棚下传来一声脆响。转运床滑了半步。')
    game?.sync(next)
  }
}
function open(id?:Panel){
  panel.value=id
  game?.release()
  if(!id)game?.grab()
  nextTick(()=>{input.value?.focus();records.value?.scrollTo(0,id==='journal'?0:records.value.scrollHeight)})
}
function submit(){
  const kind=panel.value
  if(kind!=='talk'&&kind!=='ask')return
  const text=drafts.value[kind].trim()
  if(text && send({type:kind,text})){
    drafts.value[kind]=''
    if(kind==='ask')open()
  }
}
function keys(e:KeyboardEvent){
  if(!playing.value || closing.value || e.isComposing || e.repeat || e.altKey || e.ctrlKey || e.metaKey)return
  if(e.key==='Escape'){
    e.preventDefault()
    if(panel.value)open()
    else open('pause')
    return
  }
  if(e.target instanceof HTMLInputElement)return
  const dest=({KeyT:'talk',Enter:'ask',KeyJ:'journal',Tab:'map'} as Record<string,Panel>)[e.code]
  if(dest){e.preventDefault();open(panel.value===dest?undefined:dest)}
  if(!panel.value && e.code==='KeyH')guiding.value=!guiding.value
  if(!panel.value && e.code==='KeyM'){muted.value=!muted.value;game?.mute(muted.value)}
}
watch(playing,async (yes,_,cleanup)=>{
  if(!yes)return
  let stale=false
  cleanup(()=>{stale=true;game?.dispose();game=undefined;panel.value=undefined})
  loading.value=true
  try{
    await nextTick()
    const engine=await import('./explore')
    if(!stale && canvas.value && shift.value)
      game=engine.explore(canvas.value,shift.value,send,()=>closing.value||!!panel.value,t=>hint.value=t,tell,(second,dir)=>{reel.value=second;heading.value=dir})
  }catch(err){console.error(err);warn('场景无法载入。请启用 WebGL 2 后刷新。')}
  finally{loading.value=false}
})
let ping=0
onMounted(()=>{
  window.addEventListener('keydown',keys)
  ping=window.setInterval(()=>send({type:'ping'}),20000)
})
onBeforeUnmount(()=>{
  window.removeEventListener('keydown',keys)
  for(const t of [endingTimer,ping,chatTimer,answerTimer,noteTimer,errorTimer])window.clearTimeout(t)
  const old=ws;ws=undefined;old?.close()
})
</script>
<template>
<main class="night" :class="{ fieldMode:playing,extension:second }">
  <div class="back" v-if="!playing" :style="{backgroundImage:'url('+image('rain')+')'}"></div>
  <header v-if="!playing"><span>市第二人民医院　 /　 住院部</span><a href="/preview/">离开医院　↗</a></header>
  <section v-if="!shift" class="intro">
    <small>1998　/　11　/　17　　　02 : 17</small>
    <h1>夜班总机</h1>
    <small>第一章　别让她听见　 /　 第二章　空号</small>
    <p class="lead">昨晚，我替她合上了眼。<br>今夜，她来接我的班。</p>
    <template v-if="status==='gate'">
      <div class="warning"><b>18+　强烈内容</b><p>血腥伤痕、丧亲、身体异变与追逐。<br>1–4 人 · 第一人称 · 建议使用耳机</p></div>
      <button class="solid" @click="connect">我已满 18 岁，进入值班室　→</button>
    </template>
    <template v-else-if="status==='ready'">
      <button class="solid" @click="send({type:'create'})">新建班次　 /　单人或组队</button>
      <form class="row" @submit.prevent="send({type:'join',code})">
        <input v-model="code" placeholder="同伴的 8 位班次码" maxlength="8" required><button>加入</button>
      </form>
      <div v-if="saves.length" class="saves">
        <small>从交接记录另开班次 · 原记录保留</small>
        <button v-for="s in saves" :key="s.id" @click="send({type:'create',save:s.id})">{{s.title}}　{{new Date(s.time*1000).toLocaleString()}}　↗</button>
      </div>
    </template>
    <button v-else-if="status==='offline'" class="solid" @click="connect">重新连接</button>
    <p v-else>正在接线…</p>
  </section>
  <template v-else>
    <section v-if="shift.state.ending && !closing" class="intro">
      <small>{{second?'第二章':'第一章'}}　/　交接完毕</small><h2>{{second?'已应答':shift.state.tape==='desk'?'留底':shift.state.ending==='witness'?'第四声':shift.state.ending==='record'?'空白磁带':'明日陪护'}}</h2>
      <p class="lead">{{shift.intro}}</p><p v-if="!second">回值班室重新确认，选这份交接记录进入第二章。</p><a class="solid" href="?game=night">返回值班室</a>
    </section>
    <section v-else-if="!playing" class="roster">
      <div class="spread"><div><small>{{second?'第二章　 /　 空号':'第一章　 /　 别让她听见'}}</small><h2>今晚，谁来值班</h2></div>
        <div class="code">班次码　<strong>{{shift.code}}</strong><p>{{shift.members.map(p=>p.name).join('、')}}　·　{{shift.members.length}} / 4</p></div>
      </div>
      <div class="cast">
        <button v-for="(r,key) in roles" :key="key" @click="selected=key;turn=0" :aria-pressed="selected===key" :class="{chosen:selected===key}">
          <div class="portrait"><img :src="image(key)" alt=""></div>
          <span class="rolelabel"><small>{{r[0]}}</small><b>{{dossiers[key][0]}}</b></span>
          <em v-if="occupant(key)">{{occupant(key)?.name}}</em>
        </button>
      </div>
      <div class="bio">
        <button class="profile" title="切换侧面、背面与正面" @click="turn=(turn+1)%3">
          <img :src="image(selected)" :style="{left:[-45,-184,-316][turn]+'%'}" alt="">
          <span>{{['正面','侧面','背面'][turn]}} ↻</span>
        </button>
        <div><small>{{second?posts[selected]:roles[selected][1]}}　 /　 {{roles[selected][0]}}</small>
        <p>「{{dossiers[selected][1]}}」</p><div v-if="!second" class="skill">{{roles[selected][2]}}</div></div>
        <div class="ready">
          <button :disabled="!!occupant(selected)" @click="send({type:'choose',role:selected})">{{occupant(selected)?.id===me?.id?'已就位':occupant(selected)?'已有同伴':'选择这个身份'}}</button>
          <button class="solid" v-if="shift.host===shift.me" :disabled="!shift.members.every(p=>p.role)" @click="send({type:'start'})">开始值班　→</button>
          <small v-else-if="me?.role">等待领班开始</small>
        </div>
      </div>
      <p class="handover">交班记录　 /　{{shift.intro}}</p>
    </section>
    <template v-else-if="me?.role">
      <canvas ref="canvas" tabindex="0" aria-label="夜班总机 · 雨夜内院"></canvas>
      <div class="shade" :class="{hurt:shift.hurt}"></div>
      <div class="stamp"><small>{{shift.clock}}　 /　{{roles[me.role][0]}}</small><h3>{{shift.title}}</h3>
        <p v-if="second" class="lineStatus">线路　{{shift.state.lamp}}　 /　 {{shift.state.carrier?roles[shift.state.carrier][0]+'持机':shift.state.dropped.length?'听筒落地':'听筒在架'}}{{shift.state.deadline?'　·　延时中':''}}</p>
        <small v-if="second && [1,5,7,9].includes(shift.state.stage)">J　查看本岗回忆</small>
        <p v-if="guiding||second" class="direction">{{shift.objective}}</p></div>
      <button class="menu" v-if="!closing" @click="open('pause')">班次　{{shift.code}}　☰</button>
      <template v-if="!panel">
        <i class="dot"></i>
        <small class="compass">—　{{heading}}　—</small>
        <div v-if="reel>=0" class="tape">
          <small>随车录音　 /　 1991.11.17　　 00:{{String(reel).padStart(2,'0')}}</small>
          <div class="wave"><i v-for="n in 31" :key="n" :class="{now:n-1===reel}" :style="{height:([12,13,15].includes(n)?30:n>=17&&n<=19?22:4+Math.abs(Math.sin(n*2))*8)+'px'}"></i></div>
          {{track}}
        </div>
        <div v-if="!closing && (loading || hint)" class="hint">{{loading?'正在接班…':hint}}</div>
        <div v-if="lastChat" class="toast chat-bubble" :style="color(lastChat.role)">{{lastChat.name}}　{{lastChat.text}}　[T]</div>
        <div class="sub" v-if="lastAnswer || note">{{lastAnswer?'夜班总机　'+lastAnswer.text+'　／　'+lastAnswer.answer:note}}</div>
        <div class="guide" v-if="!closing">WASD 行走　 C 蹲下　 E 操作　 右键凝视　 F 手电　 Tab 院区　 T 聊天　 ↵ 总机　 J 记录　 H 方向　 M {{muted?'开声':'静音'}}</div>
      </template>
      <section v-else class="overlay" :class="{map:panel==='map'}">
        <div class="spread"><h3>{{({talk:'队内通信',ask:'夜班总机',journal:'值班记录',map:'院区示意',pause:'夜班总机'})[panel]}}</h3><button @click="open()">返回　Esc</button></div>
        <template v-if="panel==='pause'">
          <p>{{shift.intro}}</p><p>{{shift.objective}}</p><p>班次码　{{shift.code}}　·　进度自动保存</p>
          <p v-for="p in shift.members" :key="p.id">{{p.name}}　{{p.role?roles[p.role][0]:'正在选角'}}</p>
          <p>Shift 快走，C 蹲下。按住右键或按 Z 凝视，H 查看方向。可拖动或用方向键环顾。F 手电，M 静音。T 发言，回车问总机。Tab 查看院区。</p>
          <a href="?game=night">离开本班</a>
        </template>
        <template v-else-if="panel==='map'">
          <p v-if="second">三楼　西分机 ← 登记窗 ← 护士站（北墙）／测试器（南墙） → 307 → 东尽头。R 放听筒，1 即时回拨，2 预置八秒。</p>
          <template v-else><img :src="image('campus')" alt="市第二人民医院建筑概念图">
          <p>院区方位　北 · 阅片窗　南 · 值班电话　西 · 探视门与公告栏　东 · 转运床与配电箱　中 · 香樟树与救护车</p>
          <p>本班开放露天内院。站在香樟树和雨棚之间，抬头看北楼。{{shift.intro}}</p></template>
        </template>
        <template v-else>
          <div class="logs" ref="records">
            <template v-if="panel==='journal'"><small>{{shift.title}}　 /　{{shift.clock}}</small>
              <p>{{shift.intro}}</p>
              <template v-if="second"><p v-for="(item,j) in shift.state.calls" :key="j">线路复查　{{item}}</p></template>
              <button @click="guiding=!guiding">{{guiding?'收起方向':'需要一点方向'}}</button>
              <p v-if="guiding">{{shift.objective}}</p>
              <small>个人见闻　/　只有你可见</small>
              <p v-for="(line,i) in [...shift.notes].reverse()" :key="i">{{line}}</p><small>全队通信</small></template>
            <p v-for="(line,i) in shift.history.filter(h=>panel==='journal'||h.kind===panel)" :key="i" :style="color(line.role)" class="chat-bubble">
              <b>{{line.name}}　{{roles[line.role][0]}}</b><br>{{line.text}}<br v-if="line.answer"><strong v-if="line.answer">总机　{{line.answer}}</strong>
            </p>
          </div>
          <form class="row" v-if="panel!=='journal'" @submit.prevent="submit">
            <input ref="input" v-model="drafts[panel]" maxlength="240" :placeholder="panel==='talk'?'发给全队，包括失联者':'问一个是非问题，全队可见'">
            <button :disabled="panel==='ask' && shift.busy">{{panel==='talk'?'发送':shift.busy?'占线':'接通'}}</button>
          </form>
        </template>
      </section>
    </template>
  </template>
  <p class="error" v-if="error" role="alert">{{error}}</p>
</main>
</template>
<style scoped src="./night.css"></style>
