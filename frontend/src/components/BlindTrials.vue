<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { S } from '../store'
import { request } from '../entry'
type Trial = { id:string; digest:string; title:string; adult:boolean; tags:string[] }
type Play = { surface:string|string[]; qa:{q:string; a:string}[]; truth?:string; solved?:boolean; remaining:number }
const items = ref<Trial[]>([]), active = ref<Trial>(), play = ref<Play>()
const pending = ref(false), text = ref(''), message = ref('')
async function list() {
  try { items.value = (await request<{items:Trial[]}>('/api/trials',undefined,S.token)).items }
  catch { message.value = '未能读取盲测题目' }
}
async function move(item: Trial, action:string, fair?:boolean) {
  if (pending.value) return
  if (action === 'open' && item.adult && !confirm('强烈内容。请确认已满 18 岁并同意参加本次文字盲测。')) return
  pending.value = true
  message.value = ''
  try {
    const result = await request<Play>('/api/trials/'+item.id,
      { action, digest:item.digest, adult:item.adult, text:text.value, fair },S.token)
    text.value = ''
    if (action === 'fair') {
      active.value = play.value = undefined
      message.value = '已记录你的评价，谢谢试玩。'
      await list()
    } else {
      active.value = item
      play.value = result
    }
  } catch (error) { message.value = error instanceof Error ? error.message : '请稍后再试' }
  finally { pending.value = false }
}
onMounted(list)
</script>
<template>
  <section class="panel trials">
    <h3>独立盲测 · 文字单人局</h3>
    <p v-if="pending || message" role="status">{{ pending ? '等待主持判答…' : message }}</p>
    <template v-if="play && active">
      <h4>{{ active.title }}　·　还可问 {{ play.remaining }} 次</h4>
      <p>{{ Array.isArray(play.surface) ? play.surface.join('\n') : play.surface }}</p>
      <p v-for="(row,i) in play.qa" :key="i">{{ row.q }}　<strong>{{ row.a }}</strong></p>
      <template v-if="play.truth">
        <strong>{{ play.solved ? '已还原' : '未还原' }} · 汤底</strong><p>{{ play.truth }}</p>
        <h4>仅凭汤面与追问，关键线索公平吗？</h4>
        <div><button class="btn" :disabled="pending" @click="move(active,'fair',true)">公平</button>
          <button class="btn" :disabled="pending" @click="move(active,'fair',false)">线索不足</button></div>
      </template>
      <template v-else>
        <textarea v-model="text" maxlength="1000" placeholder="输入是非问题，或一次性提交完整推断" />
        <div><button class="btn" :disabled="pending || !play.remaining || !text.trim()" @click="move(active,'ask')">提问</button>
          <button class="btn" :disabled="pending || !text.trim()" @click="move(active,'guess')">交答并揭底（仅一次）</button></div>
      </template>
      <button class="btn" :disabled="pending" @click="active=undefined; play=undefined; text=''">退出盲测</button>
    </template>
    <template v-else>
      <p v-if="!items.length">暂无你可参加的盲测。作者和已看过汤底的人不参与。</p>
      <div v-for="item in items" :key="item.id">
        <button class="btn" :disabled="pending" @click="move(item,'open')">试玩《{{ item.title }}》{{ item.adult ? ' · 强烈内容' : '' }}</button>
        <details v-if="item.adult"><summary>展开提示</summary>{{ item.tags.join(' · ') || '成人主题' }}</details>
      </div>
    </template>
  </section>
</template>
<style scoped>
.trials { display:grid; gap:12px; padding:20px; line-height:1.8 }
.trials p { white-space:pre-line; overflow-wrap:anywhere }
button { margin-right:10px }
textarea { padding:12px; background:#121315; color:inherit; border:1px solid var(--line) }
</style>
