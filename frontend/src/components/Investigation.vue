<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { send } from "../store";
import { sceneAudio } from "../lib/sceneAudio";
import mirror from "../assets/mirror.png";
import well from "../assets/well.png";
import gong from "../assets/gong.png";
import type { SceneState } from "../types/game";

const props = defineProps<{ scene: SceneState; id: string; round: string; canPlay: boolean }>();
const emit = defineEmits<{ select: [name: string] }>();
const mirrorRoom = computed(() => props.id === "slow_reflection");
const courtyard = computed(() => props.id === "the_fourth_beat");
const view = computed(() => mirrorRoom.value ? mirror : courtyard.value ? gong : well);
const obj = computed(() => props.scene.objects);
const close = ref(false), inside = ref(false), sound = ref(false), show = ref(false);
const supported = typeof AudioContext !== "undefined";
let fx: ReturnType<typeof sceneAudio> | undefined;
function toggleSound() {
  if (fx) { fx.close(); fx = undefined; }
  else { fx = sceneAudio(); fx.play("on"); }
  sound.value = !!fx;
}
onBeforeUnmount(() => fx?.close());
watch(() => props.scene.revision, () => {
  const a = props.scene.last.action;
  if (a) fx?.play(a === "tie" && obj.value.offered ? "bells" : a);
});
function act(action: string, label: string) {
  emit("select", label);
  if (props.canPlay) send({type: "inspect_scene", action, round_id: props.round, revision: props.scene.revision});
}
function zoom(label: string) {
  close.value = !close.value;
  emit("select", label);
}
function switchView() {
  inside.value = !inside.value;
  close.value = false;
  emit("select", inside.value ? "堂屋的饭桌" : "井底");
  if (!inside.value && obj.value.pulled && obj.value.pile && props.canPlay && !obj.value.traced)
    act("observe", "井里的第四席");
}
// 同一组碎土的分布固定，便于从两个视角认出同一处痕迹。
function scatter(count: number, spread: number) {
  let seed = 831;
  const rand = () => ((seed = Math.imul(seed, 16807) >>> 0) / 4294967296);
  return Array.from({length: count}, (_, i) => {
    const angle = i * 2.4, r = Math.pow(rand(), .75) * spread;
    return (Math.cos(angle)*r).toFixed(2)+"vw "+(Math.sin(angle)*r*.58).toFixed(2)+"vw 1px "+
      (rand()*.13).toFixed(2)+"vw "+["#1d150e","#302317","#543a1f","#815335"][i%4];
  }).join(",");
}
const crumbs = scatter(86, 2.3);
const mound = scatter(530, 5.8);
const hits = computed(() => Number(obj.value.hits) || 0);
const total = computed(() => hits.value + Number(!!obj.value.reply));
const location = computed(() => mirrorRoom.value ? "卧室 · 昨夜 23:0" + obj.value.minute :
  courtyard.value ? (obj.value.home ? "自家门前 · 一道刻痕" : "陈家门前 · 两道刻痕") :
  inside.value ? "堂屋 · 桌边" : "院子 · 井口");
const drag = ref(0);
let origin = 0, handled = false;
function start(e: PointerEvent) {
  if (!props.canPlay || e.button !== 0) return;
  origin = e.clientY; handled = false;
  (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
}
function move(e: PointerEvent) {
  if (!(e.currentTarget as HTMLElement).hasPointerCapture(e.pointerId)) return;
  drag.value = Math.max(0, Math.min(1, (e.clientY-origin) * (obj.value.pulled ? -1 : 1) / 90));
}
function drop() {
  handled = drag.value > .42;
  if (handled) act("table","饭桌");
  drag.value = 0;
}
const shift = computed(() => (obj.value.pulled ? 1-drag.value : drag.value)*14);
const focus = computed(() => mirrorRoom.value ? "50% 48%" : courtyard.value ? "52% 48%" : "50% 32%");
</script>

<template>
  <section class="lab" :class="{ show }" aria-label="现场实验">
    <div class="stage-image" :class="{ close }" :style="{ '--image': 'url('+view+')', transformOrigin: focus }">
      <template v-if="mirrorRoom">
        <div v-if="!obj.lit" class="dark" />
        <div v-if="obj.minute" class="gap" :class="{wide:obj.minute===2}" />
        <svg v-if="obj.minute===2" viewBox="0 0 1672 941" preserveAspectRatio="none" aria-hidden="true">
          <defs><linearGradient id="skin"><stop stop-color="#191513"/><stop offset=".52" stop-color="#877560"/><stop offset="1" stop-color="#342b22"/></linearGradient></defs>
          <g class="wrist">
            <path fill="url(#skin)" d="M833 434 Q822 464 820 487 L816 505 L809 522 Q806 536 810 535 L817 518 L821 517 L817 542 Q819 549 822 541 L827 521 L828 547 Q831 552 833 546 L834 521 L838 544 Q843 549 842 539 L841 515 Q845 534 849 531 L846 502 L838 490 L846 436Z" />
            <path d="M819 488 Q832 496 840 490" stroke="#6f321f" fill="none" stroke-width="4" />
            <circle cx="823" cy="493" r="4" fill="#d9ae66"/><circle cx="833" cy="495" r="4" fill="#f7d996"/>
          </g>
        </svg>
        <div v-if="obj.seated" class="outline"></div>
        <div v-if="obj.offered" class="empty"></div>
        <button class="spot" style="left:50%;top:31%" @click="zoom('镜中的衣柜')">{{ close ? '退后' : '贴近镜面' }}</button>
        <button class="spot" style="left:50%;top:65%" :disabled="!canPlay" @click="act('position','镜里的椅子')">{{ obj.seated ? '撤下轮廓' : '比照往常坐姿' }}</button>
        <button v-if="!close" class="spot left" style="left:92%;top:52%" :disabled="!canPlay" @click="act('lamp','台灯')">{{ obj.lit ? '关灯' : '开灯' }}</button>
        <button v-if="!close" class="spot left" style="left:89%;top:77%" :disabled="!canPlay" @click="act('tie','发圈')">{{ obj.offered ? '收回发圈' : '向身后递发圈' }}</button>
      </template>
      <template v-else-if="courtyard">
        <div v-if="obj.home" class="alley"></div>
        <div v-if="obj.reply && total!==4" class="crack" :class="{ open:total>4 }"></div>
        <div v-if="obj.reply && total!==4" class="bolt" :class="{ lifted:total>4 }"></div>
        <div class="grooves" :class="{ two:!obj.home }"></div>
        <div v-if="hits" :key="scene.revision" :class="{ pulse:scene.last.action==='strike', knock:scene.last.action==='listen' }"></div>
        <button v-if="!close" class="spot left" style="left:85%;top:63%" :disabled="!canPlay || hits===4" @click="act('strike','铜锣')">敲一下</button>
        <button class="spot" style="left:52%;top:49%" :disabled="!canPlay || !hits || !!obj.reply" @click="act('listen','门里的应声')">停锣听门</button>
        <button class="spot" style="left:48%;top:65%" @click="zoom('门闩')">{{ close ? '退回巷子' : '近看门闩' }}</button>
      </template>
      <template v-else>
        <div class="room-floor"></div>
        <div class="dinner" :class="{ dragging:drag>0 }" :style="{transform:'translateY('+shift+'%)'}">
          <template v-if="obj.dust">
            <i v-for="point in [[32,47],[67,46],[49,73]]" :key="point[0]" class="soil" :style="{boxShadow:crumbs,left:point[0]+'%',top:point[1]+'%'}"></i>
          </template>
          <div v-if="obj.pile" class="pile">
            <span class="soil" :style="{boxShadow:mound}"></span>
            <i v-for="n in 5" :key="n" :style="{left:(19+n*10)+'%',transform:'rotate('+(3-n)*8+'deg)'}"><b v-if="!inside && obj.pulled"></b></i>
          </div>
        </div>
        <div v-if="!inside" class="rim"></div>
        <button class="spot" style="left:50%;top:51%" @click="zoom('三只饭碗')">{{ close ? '退后' : '细看桌面' }}</button>
        <button v-if="!inside" class="spot" style="left:38%;top:64%" :disabled="!canPlay || !!obj.dust" @click="act('pour','井口的土')">{{ obj.dust ? '土已落下' : '往井里撒土' }}</button>
        <button v-if="inside" class="spot grip" :style="{left:'40%',top:(59+shift)+'%'}" :disabled="!canPlay"
          @pointerdown="start" @pointermove="move" @pointerup="drop" @pointercancel="drag=0"
          @click="if (!handled || !$event.detail) act('table','饭桌'); handled=false">{{ obj.pulled ? '向上推回' : '向下拉桌' }}</button>
        <button v-if="inside" class="spot" style="left:50%" :style="{top:(24+shift)+'%'}" :disabled="!canPlay" @click="act('place','第四席')">在空位堆土</button>
      </template>
    </div>
    <div class="controls">
      <button v-if="!inside && !courtyard && !mirrorRoom && obj.pile && obj.pulled && !obj.traced" :disabled="!canPlay" @click="act('observe','井里的第四席')">看清指痕</button>
      <em>{{ location }}</em>
      <div v-if="mirrorRoom" class="time" aria-label="重看昨夜">
        <button v-for="n in [0,1,2]" :key="n" :disabled="!canPlay" :aria-pressed="obj.minute===n" @click="act('m'+n,'镜子里的时间')">23:0{{n}}</button>
      </div>
      <template v-else-if="courtyard">
        <span class="counts">锣 {{ hits }}　门 {{ obj.reply ? 1 : 0 }}</span>
        <button :disabled="!canPlay" @click="close=false; act('walk','锣背的刻痕')">{{ obj.home ? '去陈家' : '回自家' }}</button>
        <button :disabled="!canPlay" @click="act('again','更声')">重新试敲</button>
      </template>
      <button v-else @click="switchView">{{ inside ? '回到井口' : '进堂屋' }}</button>
      <button :aria-pressed="show" @click="show=!show">{{ show ? '隐藏标记' : '显示操作' }}</button>
      <button v-if="supported" :aria-pressed="sound" @click="toggleSound">{{ sound ? '关闭声音' : '听现场' }}</button>
      <button v-if="close" @click="close=false">退出近看</button>
    </div>
  </section>
</template>

<style scoped>
.lab { position:absolute; inset:0; overflow:hidden; background:#050606; color:#f0e5cf; }
.stage-image { position:absolute; inset:0; margin:auto; width:min(100vw,192vh); height:min(100vh,61vw); background:var(--image) center/100% 100%; transition:transform 1s cubic-bezier(.16,.8,.3,1); }
.stage-image.close { transform:scale(1.62); }
.stage-image>div,svg { position:absolute; pointer-events:none; }
svg,.dark,.alley,.room-floor,.rim,.dinner { width:100%; height:100%; inset:0; }
.spot { position:absolute; padding:15px; transform:translate(-21px,-50%); font-size:13px; opacity:.66; color:transparent; border-radius:2px; white-space:nowrap; }
.spot.left { transform:translate(calc(-100% + 21px),-50%); direction:rtl; }
.spot::before { content:""; display:inline-block; vertical-align:middle; width:9px; height:9px; border:1px solid #faeace; border-radius:50%; box-shadow:0 0 0 5px #160e0766,0 0 16px #ffe0b5; background:#edd4a966; }
.spot:not(.left)::before { margin-right:10px }
.spot.left::before { margin-left:10px }
.spot:disabled { opacity:.17; }
.show .spot,.spot:hover,.spot:focus-visible { opacity:1; color:#fff2d9; background:linear-gradient(90deg,#100e0bd9,#100e0b85); }
.show .spot:disabled { opacity:.55; }
.grip { cursor:grab; touch-action:none; }
.grip:active { cursor:grabbing; }
.controls { position:absolute; top:11%; left:3.6%; display:flex; align-items:start; flex-direction:column; gap:6px; font-size:13px; }
.controls em,.counts { padding:8px 12px; font-style:normal; letter-spacing:.15em; font-family:var(--font-display); text-shadow:0 2px 5px #000; }
.controls button { background:#0b0d0ea8; padding:8px 12px; color:#d5cab8; border-left:1px solid #99806066; }
.controls button:hover,.controls button[aria-pressed=true] { color:#ffe3aa; background:#392b1ddb; border-color:#d8ac73; }
.controls button:disabled { opacity:.4; }
.dark { background:#000613d9; clip-path:polygon(0 0,100% 0,100% 100%,0 100%,0 0,35% 0,35% 96%,67% 96%,67% 2%,35% 2%,35% 0); }
.gap { left:50.25%; top:23%; width:.7%; height:34%; background:#070708; box-shadow:1px 0 #ad8851; animation:creep 1.5s both; transform-origin:left; }
.gap.wide { width:1.4%; left:49.6%; }
.wrist { transform-origin:50% 46%; animation:wrist 5s ease-in-out infinite; }
.outline { left:45%; top:32%; height:37%; width:11%; background:linear-gradient(90deg,#0a0908f5,#12100efa); clip-path:polygon(14% 12%,25% 4%,44% 0,65% 2%,85% 11%,88% 40%,80% 55%,71% 62%,73% 68%,100% 76%,100% 100%,0 100%,0 76%,30% 67%,28% 61%,12% 40%); }
.empty { left:87%; top:75%; height:4%; width:4.6%; background:#40210f; filter:blur(4px); }
.alley { background:linear-gradient(90deg,#061419 0 26%,#070e1599 30%,transparent 50%); }
.crack { left:52.1%; top:14%; height:68%; width:.15%; background:linear-gradient(#0000 2%,#ffcc79 30%,transparent 46% 59%,#ffbd63 85%,#0000); animation:shake .3s 4; }
.crack.open { width:.48%; box-shadow:0 0 25px #fcb055ab; animation:creep 2s both; }
.bolt {inset:0; background:var(--image) center/100% 100%; clip-path:polygon(47% 44%,58% 44%,58% 54%,47% 54%); animation:shake .28s 4;}
.bolt.lifted {animation:lift 2s forwards;}
@keyframes lift { to {transform:translateY(-1.75%);} }
.grooves { top:53%; left:85%; height:4%; width:2px; background:#3c2918; box-shadow:1px 0 #f0c688; transform:rotate(28deg); }
.grooves.two { box-shadow:1px 0 #f0c688, 8px 0 #3c2918,9px 0 #f0c688; }
.pulse,.knock { border:2px solid #eed39a; border-radius:50%; animation:fade 1.4s both; width:13%; aspect-ratio:1; left:79%; top:52%; }
.knock { left:46%; top:31%; animation-delay:.3s; }
.room-floor { background:radial-gradient(ellipse at top,#191108 10%,#0d0b09 40%,transparent 75%); }
.dinner { background:var(--image) center/100% 100%; mask-image:linear-gradient(to right,transparent 17%,black 23% 77%,transparent 83%); transition:transform .65s; }
.dinner.dragging { transition:none; }
.rim { background:radial-gradient(circle at 50% 57%,transparent 31vh,#0c090790 36vh,#050503 38vh,#161310 40vh,#090909 53vh); }
.soil { position:absolute; width:.12vw; height:.09vw; left:50%; top:50%; border-radius:33%; }
.pile {position:absolute;width:13%;height:9%;left:43%;top:22%;}
.pile i { position:absolute; width:3.5%; top:22%; height:62%; border-radius:50%; background:#8a572d; box-shadow:2px 1px 3px #0f0903,inset 0 1px 3px #351b08; animation:trace 2.4s both; transform-origin:top; }
.pile b { position:absolute; bottom:0; left:-20%; width:140%; height:220%; background:linear-gradient(transparent,#35271b 60%,#a47a55); border-radius:45%; animation:retreat 4s both; }
@keyframes retreat { 0%,45% {opacity:.9;} 100% {opacity:0;transform:translateY(-50%);} }
@keyframes trace { from { height:0 } }
@keyframes shake { 50% { transform:translateX(2px) } }
@keyframes creep { from { transform:scaleX(0) } }
@keyframes fade { from { opacity:.6; transform:scale(.08) } to { opacity:0; transform:scale(1.8) } }
@keyframes wrist { 0%,100% {transform:rotate(-4deg)} 34% {transform:rotate(10deg)} 55% {transform:rotate(-12deg)} }
@media(prefers-reduced-motion:reduce){ * { animation:none!important; transition:none!important; } .pulse,.knock{display:none;} }
</style>
