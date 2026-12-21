<script setup lang="ts">
import { onMounted, onUnmounted, ref, computed } from 'vue'
import { S, loadRooms, enterRoom, toast, forgetRoom, readLastRoomPublic } from '../store'
import { api, desk, openDesk } from '../lib/desk'
import AdminPanel from './AdminPanel.vue'
import Workshop from './Workshop.vue'
import './desk.css'
const { page, item } = desk.value!
function removeFriend(id: number, name: string, isFriend: boolean) {
  if (!isFriend || window.confirm('移除好友 ' + name + '？')) friend('/' + id, 'DELETE')
}
const dialog = ref<HTMLDialogElement>()
const busy = ref(false),
  error = ref(''),
  info = ref('')
const profile = ref<any>(),
  friends = ref<any>(),
  catalog = ref<any>(),
  keyword = ref(''),
  filter = ref('')
const room = ref(item?.name || ''),
  pwd = ref(''),
  change = ref('保持口令'),
  user = ref('')
const feedback = ref({ category: '题目', topic: S.state?.card?.title || '', message: '' })
const password = ref({ old_password: '', new_password: '' })
const groups = ['incoming', 'friends', 'outgoing'] as const
const labels = { incoming: '收到的申请', friends: '我的好友', outgoing: '已发出的申请' }
const metrics: Record<string, string> = {
  rounds: '探索场次',
  found: '确认线索',
  excluded: '排除方向',
  linked: '因果关联',
  hypotheses: '提出假设',
  revised: '修正假设',
  relays: '思路接力',
  organized: '共同整理',
}
const series = ref(''),
  difficulty = ref(''),
  tradition = ref('')
const categories = computed(() =>
  Array.from(new Set<string>(catalog.value?.hall.map((c: any) => c.series).filter(Boolean))),
)
const cards = computed(
  () =>
    catalog.value?.hall.filter(
      (c: any) =>
        (!series.value || c.series === series.value) &&
        (!difficulty.value || c.difficulty === difficulty.value) &&
        (!tradition.value || c.tradition === tradition.value) &&
        [c.title, c.series, c.tone].join(' ').includes(keyword.value.trim()) &&
        (!filter.value || (filter.value === '18+' ? c.adult : c.tone === filter.value)),
    ) || [],
)
async function run(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = info.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
function close() {
  if (!busy.value) desk.value = undefined
}
let timer: number
onMounted(() => {
  dialog.value?.showModal()
  run(async () => {
    if (page === '玩家档案' || page === '我的档案')
      profile.value = (
        await api(page === '我的档案' ? 'me/profile' : 'players/' + item.id.slice(1) + '/profile')
      ).profile
    if (page === '练习与汤库') catalog.value = await api('puzzles/catalog')
    if (page === '好友') {
      friends.value = await api('friends')
      timer = window.setInterval(() => {
        if (!document.hidden && !busy.value) refreshFriends()
      }, 10000)
    }
  })
})
onUnmounted(() => clearInterval(timer))
async function refreshFriends() {
  const old = friends.value
  try {
    const data = await api('friends')
    if (old === friends.value) friends.value = data
  } catch (e) {
    error.value = (e as Error).message
  }
}
function friend(path: string, method: string, body?: object) {
  run(async () => {
    await api('friends' + path, body, method)
    user.value = ''
    friends.value = await api('friends')
  })
}
function manage(remove = false) {
  if (remove && !window.confirm('关闭「' + item.name + '」将断开全体连接，无法重新打开。确认关闭？')) return
  run(async () => {
    const url = 'rooms/' + item.code
    const res = remove
      ? await api(url + '/close', {})
      : await api(
          url,
          {
            name: room.value.trim(),
            password: change.value === '保持口令' ? null : change.value === '取消口令' ? '' : pwd.value,
          },
          'PATCH',
        )
    if (readLastRoomPublic()?.code === item.code) forgetRoom()
    await loadRooms()
    desk.value = undefined
    toast(res.message)
  })
}
function practice(id: string) {
  close()
  enterRoom('', '', '', id)
}
function bio() {
  run(async () => {
    profile.value = (await api('me/profile/bio', {})).profile
  })
}
function submitFeedback() {
  run(async () => {
    await api('feedback', feedback.value)
    feedback.value.message = ''
    info.value = '反馈已送达'
  })
}
function changePassword() {
  run(async () => {
    info.value = (await api('me/password', password.value)).message
    password.value = { old_password: '', new_password: '' }
  })
}
</script>
<template>
  <dialog ref="dialog" class="desk" aria-labelledby="desk-title" @cancel.prevent="close">
    <header>
      <h2 id="desk-title">{{ page }}</h2>
      <button :disabled="busy" @click="close">关闭　×</button>
    </header>
    <div class="deskbody">
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="info || busy" role="status">{{ busy ? '正在处理…' : info }}</p>
      <AdminPanel v-if="page === '管理' && S.me?.role === 'admin'" />
      <Workshop v-else-if="page === '创作' || page === '机制创作'" :mechanism="page === '机制创作'" :item="item" />
      <template v-else-if="profile">
        <h3>{{ profile.username }}　·　{{ profile.rank?.name }}　{{ profile.rank?.note }}</h3>
        <progress :value="profile.rank?.progress || 0" max="1"></progress>
        <p>
          历史 {{ profile.rounds }} 局　场均 {{ profile.avg }}　最佳 {{ profile.best }}　排位
          {{ profile.rank_rounds }} 局　排位场均 {{ profile.rank_avg }}
        </p>
        <div class="stats" v-if="profile.exploration">
          <span v-for="(name, k) in metrics" :key="k"
            >{{ name }} <b>{{ profile.exploration[k] || 0 }}</b></span
          >
        </div>
        <h3>高光提问</h3>
        <p v-for="q in profile.highlights" :key="q">{{ q }}</p>
        <p v-if="!profile.highlights?.length">还没有高光提问</p>
        <template v-if="page === '我的档案'">
          <h3>称号与画像</h3>
          <p v-for="a in profile.awards" :key="a.name">{{ a.name }} · 《{{ a.puzzle_title }}》</p>
          <p>{{ profile.bio || '完成对局后可以生成个人画像。' }}</p>
          <button :disabled="busy" @click="bio">更新画像</button>
        </template>
      </template>
      <template v-else-if="page === '好友'">
        <form class="row" @submit.prevent="friend('', 'POST', { username: user.trim() })">
          <input v-model="user" placeholder="输入好友账号" required maxlength="20" /><button
            class="primary"
            :disabled="busy"
          >
            发送申请
          </button>
        </form>
        <section v-for="g in groups" :key="g">
          <h3>{{ labels[g] }} · {{ friends?.[g]?.length || 0 }}</h3>
          <div class="row" v-for="f in friends?.[g]" :key="f.id">
            <strong>{{ f.username }}</strong
            ><small v-if="g === 'friends'">{{ f.online ? '在线' : '离线' }}</small>
            <button v-if="g === 'incoming'" :disabled="busy" @click="friend('/' + f.id + '/accept', 'POST')">
              接受
            </button>
            <button :disabled="busy" @click="removeFriend(f.id, f.username, g === 'friends')">
              {{ g === 'friends' ? '移除' : g === 'incoming' ? '拒绝' : '撤回' }}
            </button>
          </div>
        </section>
      </template>
      <template v-else-if="page === '账号与反馈'">
        <form @submit.prevent="submitFeedback">
          <h3>向管理员反馈 · 附带当前账号</h3>
          <div class="row">
            <select v-model="feedback.category">
              <option v-for="c in ['题目', 'AI 主持', '联机', '功能建议', '其他']" :key="c">{{ c }}</option>
            </select>
            <input v-model="feedback.topic" maxlength="80" placeholder="涉及的题目或功能" />
          </div>
          <textarea
            v-model="feedback.message"
            required
            maxlength="2000"
            placeholder="发生了什么？请勿填写密码或邀请链接。"
          ></textarea>
          <button class="primary" :disabled="busy">提交反馈</button>
        </form>
        <form @submit.prevent="changePassword">
          <h3>修改密码</h3>
          <div class="row">
            <input
              type="password"
              v-model="password.old_password"
              required
              autocomplete="current-password"
              placeholder="当前密码"
            />
            <input
              type="password"
              v-model="password.new_password"
              required
              autocomplete="new-password"
              placeholder="新密码"
            />
            <button :disabled="busy">保存密码</button>
          </div>
        </form>
      </template>
      <form v-else-if="page === '房间设置'" @submit.prevent="manage()">
        <label>房间名<input v-model="room" required maxlength="20" /></label>
        <select v-model="change">
          <option>保持口令</option>
          <option>设置新口令</option>
          <option>取消口令</option>
        </select>
        <input v-if="change === '设置新口令'" v-model="pwd" type="password" placeholder="新口令" required />
        <p v-if="change !== '保持口令'">变更口令后，访客需要重新加入。</p>
        <div class="row">
          <button class="primary" :disabled="busy">保存设置</button
          ><button type="button" class="danger" :disabled="busy" @click="manage(true)">关闭房间</button>
        </div>
      </form>
      <template v-else-if="catalog">
        <h3>单人练习</h3>
        <p>先问一个能用「是 / 否」回答的问题。找到关键矛盾后，切到完整通关，写出原因和结果。</p>
        <div class="row">
          <button v-for="c in catalog.tutorials" :key="c.id" :disabled="S.busy" @click="practice(c.id)">
            {{ c.title }}　↗
          </button>
        </div>
        <h3>正式题库 · {{ cards.length }} 碗</h3>
        <div class="row">
          <input type="search" v-model="keyword" placeholder="搜索标题或系列" />
          <select v-model="series" aria-label="系列">
            <option value="">全部系列</option>
            <option v-for="s in categories" :key="s">{{ s }}</option>
          </select>
          <select v-model="difficulty" aria-label="难度">
            <option value="">全部难度</option>
            <option v-for="d in ['浅', '中', '深']" :key="d" :value="d">{{ d }}汤</option>
          </select>
          <select v-model="tradition" aria-label="推理类型">
            <option value="">推理类型</option>
            <option>本格</option>
            <option>变格</option>
          </select>
          <select v-model="filter" aria-label="题材">
            <option value="">全部题材</option>
            <option v-for="t in ['清汤', '黑汤', '红汤', '18+']" :key="t">{{ t }}</option>
          </select>
        </div>
        <details v-for="c in cards" :key="c.id">
          <summary>
            {{ c.title }}　<small
              >{{ c.series }} · {{ c.difficulty }}汤 {{ c.adult ? ' · 强烈内容' : c.tone }}</small
            >
          </summary>
          <p>{{ c.adult ? '需进入房间确认成年 · ' + c.tags?.join('、') : [c.surface].flat().join(' ') }}</p>
        </details>
      </template>
    </div>
  </dialog>
</template>
