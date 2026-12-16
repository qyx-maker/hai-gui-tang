<script setup lang="ts">
import { ref, onMounted } from "vue"
import { send } from "../store"
const props = defineProps<{ proposal:{ late?:boolean; id:string; title:string; tags:string[]; has_scene:boolean; answered:boolean } }>()
const box = ref<HTMLDialogElement>()
onMounted(() => box.value?.showModal())
function reply(adult=false, visual=false) {
  send({type:'adult_reply', id:props.proposal.id, adult, visual})
}
</script>
<template>
  <dialog ref="box" @cancel.prevent="reply()">
    <small>18+　／　强烈内容</small>
    <h2>《{{ proposal.title }}》</h2>
    <details><summary>展开内容提示</summary>{{ proposal.tags.join(' · ') || '成人主题' }}</details>
    <p v-if="proposal.late">本局已开始。确认后才能查看汤面和已有问答。</p>
    <p v-else>全员同意才会开局。60 秒内未达成一致，将重新选汤。你的选择不会公开。</p>
    <p v-if="proposal.answered" role="status">已确认，正在等待其他玩家…</p>
    <template v-else>
      <button class="btn" @click="reply(true)">我已满 18 岁，{{ proposal.has_scene ? '仅看文字' : '同意参加' }}</button>
      <button v-if="proposal.has_scene" class="btn primary" @click="reply(true,true)">我已满 18 岁，进入写实现场</button>
    </template>
    <button class="btn" autofocus @click="reply()">{{ proposal.late ? "不加入" : "换一碗" }}</button>
  </dialog>
</template>
<style scoped>
dialog { margin:auto; background:#141514; color:#e1d6c2; width:min(440px,94vw); padding:34px; border:1px solid #8d7352; box-shadow:0 14px 80px #000a }
dialog::backdrop { background:#030607df; backdrop-filter:blur(8px) }
small { letter-spacing:.28em; color:#ddaa79 }
h2 { font:28px var(--font-display); margin:20px -12px }
summary { cursor:pointer; color:#c2af96 }
p,details { line-height:1.85; font-size:14px; margin:12px 0 }
.btn.primary { background:#683128; border-color:#ba8463 }
.btn { width:100%; margin-top:8px; justify-content:center; padding:12px }
</style>
