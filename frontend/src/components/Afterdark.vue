<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { sceneAudio } from '../lib/sceneAudio'
import { S, send } from '../store'
import type { SceneState } from '../types/game'

const props = defineProps<{ scene: SceneState; id: string; round: string; canPlay: boolean }>()
const emit = defineEmits<{ select: [label: string] }>()
const artwork = ref(''), failure = ref(false)
const audio = ref(false)
const supported = typeof AudioContext !== 'undefined'
let sound: ReturnType<typeof sceneAudio> | undefined
function toggleAudio() {
  if (sound) { sound.close(); sound = undefined }
  else { sound = sceneAudio(); sound.play('on') }
  audio.value = !!sound
}
watch(() => props.scene.revision, () => {
  if (props.scene.last.action) sound?.play(props.scene.last.action)
})
const controller = new AbortController()
const obj = computed(() => props.scene.objects)
const lens = ref(''), show = ref(false)
type Spot = [string, string, number, number, string]
const locations: Record<string, Spot[]> = {
  negative: [['clips','取件小样',49,26,'对光看'], ['woman','左边的人像',45,54,'遮住左脸'],
    ['man','右边的人像',58,50,'遮住右脸'], ['tilt','盘中血迹',61,73,'倾斜显影盘']],
  ward: [['palm','墙面掌印',58,31,'比对指节'], ['tube','输液管',78,43,'检查血流'],
    ['glass','窗玻璃',29,30,'转动玻璃'], ['curtain','床帘',15,59,'拉开床帘']],
  lift: [['feet','血脚印',49,78,'量脚印'], ['side','门槛',68,69,'打侧光'],
    ['up','轿厢',85,28,'上一层'], ['down','轿厢',85,42,'下一层']],
  thread: [['hand','手指上的线',36,70,'顺线摸索'], ['lamp','衣襟血迹',29,47,'移灯斜照'],
    ['loosen','衣缝',72,59,'放半寸'], ['rewind','线轴',86,44,'收半寸']],
}
function label([key, , , , title]: Spot) {
  const s = obj.value
  if (s.mask === key) return '撤下遮片'
  if (key === 'curtain' && !s.curtain) return '拉回床帘'
  if (key === 'side' && s.side) return '熄灭侧灯'
  if (key === 'tilt' && s.tilt) return '放平显影盘'
  return title
}
function act([action, name, x, y]: Spot) {
  lens.value = x + '% ' + y + '%'
  emit('select', name)
  send({type:'inspect_scene', action, revision:props.scene.revision, round_id:props.round})
}
async function load() {
  failure.value = false
  try {
    const res = await fetch('/api/scenes/' + props.round, {
      signal:controller.signal, headers:{Authorization:'Bearer ' + S.token}, cache:'no-store'
    })
    if (!res.ok) throw Error()
    const blob = await res.blob()
    if (!controller.signal.aborted) artwork.value = URL.createObjectURL(blob)
  } catch { failure.value = true }
}
onMounted(load)
onBeforeUnmount(() => {sound?.close(); controller.abort(); if (artwork.value) URL.revokeObjectURL(artwork.value)})
</script>

<template>
  <section class="darkroom" aria-label="共享现场">
    <div v-if="artwork" class="plate" :class="[id,{show}]">
      <div class="print" :class="{ close:lens, pale:obj.glass || obj.curtain===false, tilted:obj.tilt }"
        :style="{backgroundImage:'url('+artwork+')',transformOrigin:lens}">
        <template v-if="id==='negative'">
          <i v-if="obj.mask!=='none'" class="mask" :class="String(obj.mask)"></i>
          <i v-else class="seep"></i>
        </template>
        <template v-if="id==='ward'">
          <i class="fabric" :class="{ drawn:!obj.curtain }"></i>
          <i v-if="obj.glass" class="reflection" :style="{backgroundImage:'url('+artwork+')'}"></i>
        </template>
        <template v-if="id==='lift'">
          <i class="shadow" :style="{height:(Number(obj.floor)-1)*4+'%'}"></i>
          <i v-if="obj.side" class="grazing"></i>
        </template>
        <template v-if="id==='thread'">
          <i v-if="obj.lamp" class="glow"></i>
          <svg viewBox="0 0 100 56" class="cord">
            <path :d="'M36 38 Q57 '+(45-Number(obj.inch)*5.5)+' 74 35'" />
          </svg>
        </template>
      </div>
      <button v-for="spot in locations[id]" :key="spot[0]" class="spot" :disabled="!canPlay"
        :style="{left:spot[2]+'%',top:spot[3]+'%'}" @click="act(spot)">{{ label(spot) }}</button>
    </div>
    <div class="meter">
      <span v-if="failure">现场加载失败 <button @click="load">重试</button></span>
      <span v-else-if="!artwork">现场显影中…</span>
      <span v-else-if="id==='lift'">{{ obj.floor }} 楼</span>
      <span v-else-if="id==='thread'">放宽 {{ Number(obj.inch)/2 }} 寸</span>
      <span v-else>共同调查</span>
      <button v-if="artwork" @click="show=!show">{{ show ? '隐藏操作' : '显示操作' }}</button>
      <button v-if="supported" :aria-pressed="audio" @click="toggleAudio">{{ audio ? '静音' : '听现场' }}</button>
      <button v-if="lens" @click="lens=''">退后观察</button>
    </div>
  </section>
</template>

<style scoped>
.darkroom,.plate,.print,.cord { position:absolute; inset:0; overflow:hidden; }
.darkroom { background:#060708; color:#eee0c8 }
.plate { width:min(100vw,177.78vh); height:min(100vh,56.25vw); margin:auto }
.print { background-size:100% 100%; transition:transform 1.25s, filter 1.6s; --zoom:1; transform:scale(var(--zoom)) }
.close { --zoom:1.16 }
.tilted { transform:scale(var(--zoom)) rotate(-2deg) }
.print i { position:absolute; pointer-events:none; transition:all 1.5s }
.mask { top:48%; left:42%; width:10%; height:17%; background:linear-gradient(135deg,#21201d,#080504); transform:rotate(-6deg); box-shadow:0 5px 12px #130401 }
.mask.man { left:53%; top:46% }
.seep { background:#a00b0b80; top:77%; left:53%; width:.34%; height:8%; border-radius:50%; transform-origin:top; animation:drip 5s infinite }
@keyframes drip { from{transform:scaleY(0)} to{transform:scaleY(1.8);opacity:.1} }
.fabric { left:0; top:13%; height:73%; width:16%; background:repeating-linear-gradient(92deg,#12435166,#02161b9c 13%,#14505e55 22%); box-shadow:8px 0 21px #00131670 }
.drawn { transform:translateX(-90%) }
.pale { filter:saturate(.26) brightness(1.18) }
.reflection { inset:4% 63% 56% 17%; background-size:210%; background-position:58% 32%; transform:scaleX(-1); opacity:.64; mix-blend-mode:screen }
.shadow { top:75%; left:39%; width:25%; background:#23180e; filter:blur(12px) }
.grazing,.glow { inset:0; background:radial-gradient(ellipse 33% 9% at 53% 81%,#ffc47d75,transparent) }
.grazing::after { content:''; position:absolute; top:82%; left:51%; width:1%; height:1.2%; border-radius:50%; border:3px solid #1d0f0c; box-shadow:0 0 9px #eba }
.glow { background:radial-gradient(ellipse 26% 11% at 30% 45%,#ffe6ac65,transparent) }
.cord path { fill:none; stroke:#a12e24; stroke-width:.16; transition:d 1.2s }
.spot,.meter button { color:inherit; padding:8px 13px; font:14px var(--font-display); background:#0e100ee6; border:1px solid #c8b89677; letter-spacing:.08em; box-shadow:0 6px 18px #0007 }
.spot { position:absolute; transform:translate(-50%,-50%); opacity:.78; transition:opacity .3s }
.spot:hover,.spot:focus-visible,.meter button:hover { opacity:1; background:#55251b; border-color:#d7bb85 }
.meter { position:absolute; left:3%; top:12%; display:flex; align-items:center; gap:16px; letter-spacing:.24em; text-shadow:0 2px 6px #000 }
.plate:not(.show) .spot:not(:hover,:focus-visible) { background:transparent; border-color:transparent; box-shadow:none; color:transparent }
.spot::before { content:''; display:block; position:absolute; top:50%; left:50%; width:9px; height:9px; margin:-5px; border:1px solid #fae0b5; border-radius:50%; box-shadow:0 0 0 6px #14100e70,0 0 19px #fff9ca; background:#b78a5370 }
.show .spot::before,.spot:is(:hover,:focus-visible)::before { display:none }
@media(prefers-reduced-motion:reduce){ .print,.print i,.cord path{transition:none;animation:none} }
</style>
