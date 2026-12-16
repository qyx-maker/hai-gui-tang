<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { send } from '../store'
import { explore, type Session } from '../lib/ward/controller'
const props=defineProps<Session>()
const emit=defineEmits<{select:[name:string]}>()
const canvas=ref<HTMLCanvasElement>()
const failed=ref(false)
const ui=reactive({walking:false,quiet:false,torch:true,hint:'',reading:false,focus:0,injury:0})
let game:ReturnType<typeof explore> | undefined
onMounted(()=>{
  try{
    game=explore(canvas.value!,props,ui,send,name=>emit('select',name),()=>{failed.value=true})
  }catch(err){
    failed.value=true
    console.error('病区加载失败',err)
  }
})
watch(()=>props.scene,()=>game?.sync())
watch(()=>props.active && props.canPlay,enabled=>{if(!enabled)game?.cancel()})
onBeforeUnmount(()=>game?.dispose())
</script>

<template>
  <section class="ward" :class="{ 'is-walking':ui.walking }" aria-label="第一人称病区">
    <canvas ref="canvas" tabindex="0" aria-label="病区视野，点击用鼠标环顾，方向键也可转动视角"></canvas>
    <div class="edges"></div>
    <div class="hurt" :style="{opacity:ui.injury}"></div>
    <template v-if="active && canPlay">
      <p v-if="failed" class="failed" role="alert">无法渲染病区，请开启 WebGL 2 后重连。你仍可按回车提问，按 J 查看记录。</p>
      <template v-else>
        <div class="help" v-if="!ui.walking && !ui.reading">
          <button @click="game?.grab()">点击环顾　·　也可拖动或用方向键</button>
          <span>WASD 移动　 Shift 快走　 C 蹲下</span>
          <span>F 手电　 E 互动　 M 声音　 Esc 松开鼠标</span>
        </div>
        <div v-if="!ui.reading" class="dot" :class="{target:ui.hint}" :style="{'--progress':ui.focus*360+'deg'}"></div>
        <div v-if="ui.hint" class="hint" :class="{reading:ui.reading}" role="status">{{ ui.hint }}</div>
        <div v-if="ui.walking && !ui.reading && !ui.focus" class="keys">E 互动　 C 蹲下　 F {{ ui.torch?'关灯':'手电' }}　 M {{ ui.quiet?'开声':'静音' }}　 J 记录　 ↵ 提问　 Esc 松开鼠标</div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.ward,canvas,.edges,.hurt { position:absolute; inset:0; width:100%; height:100% }
.ward { color:#f5e6c9; background:#080e10; font:14px/1.95 var(--font-display); text-shadow:0 2px 5px #000,0 0 8px #030405 }
canvas { cursor:crosshair; outline:none }
.edges,.hurt,.dot,.hint,.keys { pointer-events:none }
.edges {background:radial-gradient(ellipse 71% 76% at center,transparent 42%,#04101233 66%,#000c)}
.hurt {background:radial-gradient(ellipse 70% 75% at center,transparent 53%,#550a04b0 95%);mix-blend-mode:screen}
.help,.keys,.hint,.failed { position:absolute; letter-spacing:.08em }
.help { left:2.5vw; bottom:16vh; display:grid; padding:14px 22px; border-left:1px solid #c4ad80; background:linear-gradient(90deg,#050b0fbe,transparent); color:#c1c7bc; pointer-events:none }
.help button { color:#ffdf9b; text-align:left; pointer-events:auto; padding:0 0 5px }
.keys { bottom:3vh; left:50%; transform:translateX(-50%); white-space:nowrap; font-size:13px; opacity:.84 }
.dot {position:absolute;left:50%;top:50%;translate:-50% -50%;border-radius:100%;width:4px;height:4px;background:#fef8dfb8;box-shadow:0 1px 5px #000}
.dot.target::after { content:''; position:absolute; inset:-12px; border-radius:50%;background:conic-gradient(#e9cc86 var(--progress),#e1d5af62 0); mask:radial-gradient(transparent 58%,black 59%) }
.hint,.failed { left:50%;top:56%;transform:translateX(-50%);padding:4px 18px;background:#080c0dc2;border-bottom:1px solid #c0a6778c }
.hint.reading { top:90% }
</style>
