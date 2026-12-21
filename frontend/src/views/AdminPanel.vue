<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { api, date, openDesk } from '../lib/desk'
import { S, loadRooms } from '../store'
const tabs = ['账号', '房间', '玩家反馈', '内置题库', '游戏设置', '操作记录']
const tab = ref(tabs[0]),
  search = ref(''),
  status = ref(''),
  busy = ref(false)
const error = ref(''),
  success = ref(''),
  data = ref<any>(),
  cost = ref(0),
  usage = ref<any>()
const feedback = ref<any[]>([]),
  cursor = ref<number>(),
  puzzles = ref<any[]>([])
const statuses: Record<string, string> = { active: '正常', banned: '已封禁', closed: '已关闭', rejected: '已拒绝' }
const list = computed<any[]>(() => {
  const rows =
    tab.value === '账号'
      ? data.value.users
      : tab.value === '房间'
        ? data.value.rooms
        : tab.value === '玩家反馈'
          ? feedback.value
          : tab.value === '操作记录'
            ? data.value.audit
            : puzzles.value
  return rows.filter(
    (r: any) =>
      (!status.value || (status.value === 'online' ? r.online : r.status === status.value)) &&
      [
        r.username,
        r.id,
        r.name,
        r.host,
        r.code,
        r.title,
        r.category,
        r.message,
        r.topic,
        r.action,
        r.detail,
        r.who,
      ]
        .join(' ')
        .toLowerCase()
        .includes(search.value.trim().toLowerCase()),
  )
})
async function perform(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = success.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
async function overview() {
  data.value = await api('admin/overview')
  cost.value = data.value.settings.hint_cost
  usage.value = null
}
async function messages(more = false) {
  const result = await api('admin/feedback' + (more ? '?before=' + cursor.value : ''))
  feedback.value = more ? [...feedback.value, ...result.rows] : result.rows
  cursor.value = result.next_before
}
function show(name: string) {
  if (busy.value) return
  if (tab.value !== name) {
    search.value = status.value = ''
    usage.value = null
  }
  tab.value = name
  perform(async () => {
    if (name === '玩家反馈') {
      feedback.value = []
      cursor.value = undefined
      await messages()
    } else if (name === '内置题库') puzzles.value = (await api('admin/puzzles')).puzzles
    else await overview()
  })
}
function inspect(u: any) {
  if (usage.value?.id === u.id) {
    usage.value = null
    return
  }
  perform(async () => {
    usage.value = { id: u.id, rows: (await api('admin/user/' + u.id + '/usage')).rows }
  })
}
function act(r: any, action: 'ban' | 'unban' | 'delete' | 'close') {
  const user = tab.value === '账号',
    key = user ? r.id : r.code
  const name = user ? r.username + ' #' + key : r.name + ' · ' + key
  const verb = { ban: '封禁', unban: '解封', delete: '永久删除', close: '关闭' }[action]
  const effect =
    action === 'delete'
      ? user
        ? '账号及名下房间将被移除，无法恢复。'
        : '所有成员将断开，房间无法恢复。'
      : action === 'ban'
        ? '将立即断开连接，可再解封。'
        : action === 'close'
          ? '将断开所有成员，无法重新开启。'
          : '将恢复使用权限。'
  if (!confirm(verb + '「' + name + '」？\n' + effect)) return
  perform(async () => {
    if (user && action === 'delete') await api('admin/user/' + key, undefined, 'DELETE')
    else await api('admin/' + (user ? 'user/' : 'room/') + key + '/' + action, {})
    await Promise.all([overview(), loadRooms()])
    success.value = '已' + verb + ' · ' + name
  })
}
function save() {
  perform(async () => {
    const result = await api('admin/settings', { hint_cost: cost.value }, 'PUT')
    data.value.settings = result
    success.value = '已同步到普通房间'
  })
}
onMounted(() => show(tab.value))
</script>
<template>
  <div v-if="data" class="stats">
    <span
      >在线账号 <b>{{ data.users.filter((u: any) => u.online).length }} / {{ data.users.length }}</b></span
    >
    <span
      >可用房间 <b>{{ data.rooms.filter((r: any) => r.status === 'active').length }}</b></span
    >
    <span
      >模型调用 <b>{{ data.total_calls.toLocaleString() }}</b></span
    >
    <span
      >Tokens <b>{{ data.total_tokens.toLocaleString() }}</b></span
    >
  </div>
  <nav>
    <button v-for="name in tabs" :key="name" :aria-pressed="name === tab" :disabled="busy" @click="show(name)">
      {{ name }}
    </button>
    <button :disabled="busy" @click="show(tab)">刷新</button>
  </nav>
  <p v-if="error" role="alert">{{ error }}</p>
  <p role="status" v-if="success || busy">{{ busy ? '处理中…' : success }}</p>
  <template v-if="data">
    <form v-if="tab === '游戏设置'" @submit.prevent="save">
      <label
        >购买一条方向消耗的问数（0–100）<input
          required
          type="number"
          :disabled="busy"
          v-model.number="cost"
          min="0"
          max="100"
          step="1"
      /></label>
      <button class="primary" :disabled="busy || cost === data.settings.hint_cost">保存费用</button>
    </form>
    <template v-else>
      <div class="row">
        <input v-model="search" type="search" :placeholder="'搜索' + tab" />
        <select v-if="tab === '账号' || tab === '房间'" v-model="status">
          <option value="">全部状态</option>
          <option value="online">在线</option>
          <option v-for="(name, k) in statuses" :key="k" :value="k">{{ name }}</option>
        </select>
        <small>{{ list.length }} 条</small>
      </div>
      <p v-if="!busy && !list.length">暂无匹配记录</p>
      <article v-for="(r, i) in list" :key="r.code ?? r.id ?? i">
        <template v-if="tab === '账号' || tab === '房间'">
          <div class="row">
            <div class="grow">
              <strong>{{ r.username || r.name }}</strong
              >　<small
                >{{ r.code || '#' + r.id }} · {{ statuses[r.status] || r.status }}
                {{ r.role === 'admin' ? ' · 管理员' : '' }}</small
              >
              <p v-if="r.code">
                房主 {{ r.host }}　{{ r.online }} 人在线　{{ r.has_password ? '有口令' : '无口令' }}
              </p>
              <p v-else>
                {{ r.online ? '在线' : '离线' }} {{ r.room || '' }} · {{ r.calls }} 次 / {{ r.tokens }} tokens ·
                最近登录 {{ date(r.last_login) }}
              </p>
            </div>
            <button v-if="!r.code" :disabled="busy" @click="inspect(r)">
              {{ usage?.id === r.id ? '收起' : '用量' }}
            </button>
            <template v-if="r.code || S.me?.id !== 'u' + r.id">
              <button v-if="r.status === 'active'" :disabled="busy" @click="act(r, 'ban')">封禁</button>
              <button v-if="r.status === 'banned'" :disabled="busy" @click="act(r, 'unban')">解封</button>
              <button v-if="r.code && r.mine && r.status === 'active'" :disabled="busy" @click="act(r, 'close')">
                关闭房间
              </button>
              <button class="danger" :disabled="busy" @click="act(r, 'delete')">删除</button>
            </template>
          </div>
          <section v-if="usage && !r.code && usage.id === r.id">
            <p v-if="!usage.rows.length">暂无调用</p>
            <details v-for="(log, n) in usage.rows" :key="n">
              <summary>{{ date(log.at) }} · {{ log.room }} · {{ log.kind }} · {{ log.total }} tokens</summary>
              <p>{{ log.question }}　{{ log.answer }}</p>
            </details>
          </section>
        </template>
        <template v-else-if="tab === '玩家反馈'"
          ><strong>{{ r.category }}　{{ r.topic }}</strong
          >　<small>{{ r.username }} · {{ date(r.created_at) }}</small>
          <p>{{ r.message }}</p></template
        >
        <div v-else-if="tab === '内置题库'" class="row">
          <strong>{{ r.title }} · {{ r.series }} {{ r.adult ? '18+' : '' }}</strong
          ><button @click="openDesk('创作', r)">编辑内置题</button>
        </div>
        <template v-else
          ><small>{{ date(r.at) }} · {{ r.who }}</small
          >　{{ r.action }}　{{ r.detail }}</template
        >
      </article>
      <button v-if="tab === '玩家反馈' && cursor" :disabled="busy" @click="messages(true)">加载更早的反馈</button>
    </template>
  </template>
</template>
