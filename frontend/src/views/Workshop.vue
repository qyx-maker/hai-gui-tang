<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { S, loadRoomPuzzles } from '../store'
import { api, openDesk } from '../lib/desk'
import { surfaceLines } from '../lib/format'
const props = defineProps<{ mechanism: boolean; item?: any }>()
const code = S.room?.code,
  base = 'rooms/' + code,
  path = base + '/mechanisms'
const loading = ref(false),
  error = ref(''),
  notice = ref(''),
  trial = ref<any>(),
  idea = ref(''),
  config = ref(''),
  cases = ref<any[]>([])
const mine = computed(() => S.puzzles.filter((c) => c.mine && c.source === 'custom'))
const sections = {
  openers: '提示方向',
  forbidden: '禁止泄露',
  accepted: '可接受的答案',
  reject: '不足以通关的答案',
}
const fresh = () => ({
  title: '',
  adult: false,
  surface: '',
  truth: '',
  type: '人心长期行为',
  flavor: '清汤',
  difficulty: '中',
  per_player: 6,
  core: '',
  facts: [],
  keystones: [],
  direction: '',
  twist: '',
  hidden_info: '',
  openers: [],
  forbidden: [],
  accepted: [],
  reject: [],
})
const form = ref<any>(fresh())
watch(
  form,
  () => {
    trial.value = null
    notice.value = ''
  },
  { deep: true, flush: 'sync' },
)
function resetDraft() {
  if (!confirm('清空当前编辑内容，另写一碗？')) return
  form.value = fresh()
  idea.value = ''
  error.value = ''
}
function fill(p: any) {
  form.value = { ...fresh(), ...p, surface: surfaceLines(p).join('\n') }
}
async function run(fn: () => Promise<void>) {
  if (loading.value) return
  loading.value = true
  error.value = notice.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}
function edit(p: any) {
  if (
    !confirm(
      (p.adult ? '我已满 18 岁，同意查看强烈内容。\n' : '') + '编辑会看到汤底并记为已知，替换当前稿件。继续？',
    )
  )
    return
  run(async () => fill((await api('puzzles/' + p.id + (p.adult ? '?adult=yes' : ''))).puzzle))
}
async function list() {
  cases.value = (await api(path)).cases
}
onMounted(() => {
  if (props.mechanism) run(list)
  else if (props.item) edit(props.item)
  else if (code) loadRoomPuzzles(code)
})
function analyze(preserve_text: boolean) {
  run(async () => {
    const d = await api('puzzles/analyze', {
      ...form.value,
      inspiration: idea.value,
      preserve_text,
      target_difficulty: form.value.difficulty,
    })
    if (!d.ready) {
      error.value =
        [d.feedback, ...(d.questions || [])]
          .filter(Boolean)
          .map((q) => (typeof q === 'string' ? q : q.question || q.text))
          .join('\n') || '请补充关键事实'
      return
    }
    fill({ ...form.value, ...d.draft, adult: form.value.adult })
    trial.value = d.trial
    notice.value = '草稿已更新，核对后再保存'
  })
}
function save() {
  run(async () => {
    const f = { ...form.value }
    for (const k of Object.keys(sections)) f[k] = f[k].map((line: string) => line.trim()).filter(Boolean)
    if (f.id && props.item && !confirm('保存将更新内置题「' + f.title + '」，确认继续？')) return
    const res = f.id ? await api('puzzles/' + f.id, f, 'PUT') : await api(base + '/puzzles', f)
    form.value.id = res.puzzle.id
    if (code) await loadRoomPuzzles(code)
    notice.value = res.message
  })
}
function change(p: any, remove = false) {
  if (remove && !confirm('下架「' + p.title + '」？此操作无法撤销。')) return
  run(async () => {
    const result = remove
      ? await api('puzzles/' + p.id, undefined, 'DELETE')
      : await api('puzzles/' + p.id + '/visibility', { public: p.status !== 'active' })
    if (remove && p.id === form.value.id) form.value = fresh()
    if (code) await loadRoomPuzzles(code)
    notice.value = result.message
  })
}
function add() {
  const f = form.value
  let n = f.facts.length + 1
  while (f.facts.some((v: any) => v.id === 'f' + n)) n++
  f.facts.push({ id: 'f' + n, text: '' })
}
function drop(i: number) {
  const [fact] = form.value.facts.splice(i, 1)
  form.value.keystones = form.value.keystones.filter((id: string) => id !== fact.id)
}
function lines(key: string, e: Event) {
  form.value[key] = (e.target as HTMLTextAreaElement).value.split('\n')
}
function loadCase(id?: string) {
  if (config.value && !confirm('替换当前机制稿？')) return
  run(async () => {
    const data = id ? await api(path + '/' + id) : await api(path + '/draft', { idea: idea.value })
    config.value = JSON.stringify(data.case, null, 2)
  })
}
function importCases() {
  run(async () => {
    const obj = JSON.parse(config.value)
    const entries = Array.isArray(obj) ? obj : obj.cases || [obj]
    if (!confirm('保存 ' + entries.length + ' 个机制汤？同编号的房内稿件会被替换。')) return
    const r = await api(path, { cases: entries }, 'PUT')
    await list()
    notice.value = '已保存 ' + r.saved + ' 个机制汤'
  })
}
</script>
<template>
  <fieldset :disabled="loading">
    <template v-if="mechanism">
      <div class="row">
        <button v-for="c in cases" :key="c.id" @click="loadCase(c.id)">{{ c.title }}</button>
      </div>
      <textarea v-model="idea" placeholder="角色、线索和操作规则，至少五个字" maxlength="2000"></textarea>
      <button @click="loadCase()">生成机制草稿</button>
      <textarea
        v-model="config"
        rows="14"
        placeholder="粘贴单篇或最多十篇机制汤 JSON"
        aria-label="机制汤配置"
      ></textarea>
      <button class="primary" @click="importCases">保存到当前房间</button>
    </template>
    <template v-else>
      <button v-if="item" @click="openDesk('管理')">← 返回管理</button>
      <template v-if="!item">
        <details v-if="mine.length">
          <summary>我的房间作品 · {{ mine.length }}</summary>
          <div class="row" v-for="p in mine" :key="p.id">
            <strong>{{ p.title }}</strong> <button @click="edit(p)">编辑</button
            ><button @click="change(p)">{{ p.status === 'active' ? '收回为私稿' : '开放给本房' }}</button>
            <button class="danger" @click="change(p, true)">下架</button>
          </div>
        </details>
        <textarea
          v-model="idea"
          placeholder="灵感创作 · 写下反常细节、人物动机或结局，也可以直接填写下方汤面和汤底。"
          maxlength="4000"
        ></textarea>
      </template>
      <form v-if="!item || form.id" @submit.prevent="save">
        <div class="row">
          <input placeholder="标题" v-model="form.title" maxlength="60" />
          <select v-model="form.difficulty" aria-label="难度">
            <option v-for="t in ['浅', '中', '深']" :key="t" :value="t">{{ t }}汤</option>
          </select>
          <label><input type="checkbox" v-model="form.adult" /> 强烈内容 18+</label>
        </div>
        <label>汤面<textarea v-model="form.surface" minlength="10" maxlength="600" required></textarea></label>
        <label>汤底<textarea v-model="form.truth" minlength="10" maxlength="4000" required></textarea></label>
        <details>
          <summary>创作方向与反转</summary>
          <label>方向<input v-model="form.direction" maxlength="300" /></label>
          <label>反转<textarea v-model="form.twist" maxlength="600"></textarea></label>
          <label>隐藏信息<textarea v-model="form.hidden_info" maxlength="1200"></textarea></label>
        </details>
        <div class="row">
          <button type="button" @click="analyze(false)">补全故事并试推</button>
          <button type="button" @click="analyze(true)">保留原文提取判据</button>
        </div>
        <details v-if="trial" open>
          <summary>试推记录</summary>
          <article v-for="p in trial.paths" :key="p.quote">
            <strong>{{ p.quote }}</strong>
            <p v-for="s in p.steps" :key="s.question">
              {{ s.question }} · {{ s.answer }}　{{ form.facts.find((f: any) => f.id === s.fact_id)?.text }}
            </p>
          </article>
          <p>另一种解释　{{ trial.alternative }}</p>
          <p>反证　{{ form.facts.find((f: any) => f.id === trial.refuted_by)?.text }}　{{ trial.turn }}</p>
        </details>
        <details>
          <summary>判答规则 · {{ form.facts.length }} 条事实，{{ form.keystones.length }} 项必解</summary>
          <div class="row">
            <label>类型<input v-model="form.type" /></label><label>口味<input v-model="form.flavor" /></label>
            <label
              >每人问数<input type="number" min="4" max="20" required v-model.number="form.per_player"
            /></label>
            <select v-if="item" v-model="form.series">
              <option v-for="t in ['新手教程', '民俗异闻', '本格推理', '反转故事', '变格推理']" :key="t">
                {{ t }}
              </option>
            </select>
          </div>
          <label>核心真相<input v-model="form.core" /></label>
          <div class="row" v-for="(f, i) in form.facts" :key="f.id">
            <input v-model="f.text" placeholder="事实内容" required />
            <label><input type="checkbox" v-model="form.keystones" :value="f.id" /> 必解</label>
            <button type="button" @click="drop(Number(i))">移除</button>
          </div>
          <button type="button" @click="add">添加事实</button>
          <label v-for="(name, k) in sections" :key="k"
            >{{ name }} · 每行一条<textarea :value="form[k].join('\n')" @input="lines(k, $event)"></textarea>
          </label>
        </details>
        <div class="row">
          <button class="primary">{{ form.id ? '保存修改' : '提交到本房间' }}</button>
          <button
            v-if="!item"
            type="button"
            @click="resetDraft"
          >
            另写一碗
          </button>
        </div>
      </form>
    </template>
  </fieldset>
  <p v-if="error" role="alert">{{ error }}</p>
  <p v-if="loading || notice" role="status">{{ loading ? '处理中，请稍候…' : notice }}</p>
</template>
