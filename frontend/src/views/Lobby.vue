<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import PlayerAvatar from '../components/PlayerAvatar.vue'
import PuzzleCover from '../components/PuzzleCover.vue'
import { pictureUpload } from '../lib/pictureUpload'
import Icon from '../components/Icon.vue'
import { request } from '../entry'
import type { PuzzleCard } from '../types/game'
import BrandMark from '../components/BrandMark.vue'
import { S, enterRoom, loadRooms, readLastRoomPublic, toast } from '../store'

defineEmits<{ quality: [] }>()
const recommendations = ref<Array<PuzzleCard & { quality_score: number; rating: number | null }>>([])
const recommendationStatus = ref("正在读取…")
const keyword = ref('')
const newRoom = ref('')
async function createRoom() {
  if (!newRoom.value.trim()) return
  try {
    const result = await request<{room:{code:string}}>('/api/rooms', {name:newRoom.value.trim()}, S.token)
    await loadRooms()
    await go(result.room.code, '')
  } catch (e) { toast(e instanceof Error ? e.message : '建房失败') }
}
const joinCode = ref('')
const joinPassword = ref('')
const pendingRoom = ref<any>(null)
const password = ref('')
const loading = computed(() => S.busy)

onMounted(async () => {
  if (!S.rooms.length) loadRooms()
  if (S.guest) return
  try {
    recommendations.value = (await request<{ puzzles: typeof recommendations.value }>(
      '/api/puzzles/recommended', undefined, S.token)).puzzles
    recommendationStatus.value = '暂无通过验收的推荐汤。'
  } catch {
    recommendationStatus.value = '暂时无法读取推荐。'
  }
})

const rooms = computed(() =>
  S.rooms.filter((r) => {
    if (!keyword.value.trim()) return true
    const k = keyword.value.trim().toLowerCase()
    return `${r.name} ${r.code} ${r.host}`.toLowerCase().includes(k)
  })
)

const last = readLastRoomPublic()

async function open(room: any) {
  if (loading.value || room.status !== 'active') return
  if (room.has_password && room.code !== last?.code) {
    pendingRoom.value = room
    password.value = ''
    return
  }
  await go(room.code, '')
}

async function go(code: string, pwd: string) {
  code = code.trim().toLowerCase()
  if (!code || loading.value) return
  pendingRoom.value = null
  await enterRoom(code, pwd, code === last?.code ? last.proof : '')
}

async function submitPassword() {
  if (!pendingRoom.value) return
  await go(pendingRoom.value.code, password.value)
}

const avatarInput = ref<HTMLInputElement>();
const savingAvatar = ref(false);
async function changeAvatar(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  input.value = '';
  if (!file || savingAvatar.value) return;
  if (file.size > 12 * 1024 * 1024) {
    toast('请选择不超过 12 MB 的图片');
    return;
  }
  savingAvatar.value = true;
  try {
    const response = await fetch('/api/me/avatar', {
      method: 'PUT', headers: { Authorization: 'Bearer ' + S.token }, body: await pictureUpload(file, 384, 384),
    });
    const result = await response.json().catch(() => null);
    if (!response.ok || !result) throw new Error(typeof result?.detail === 'string' ? result.detail : '头像上传失败');
    if (S.me) S.me.avatar_url = result.avatar_url;
    toast('头像已更新');
  } catch (error) {
    toast(error instanceof Error ? error.message : '头像上传失败');
  } finally {
    savingAvatar.value = false;
  }
}

function logout() {
  localStorage.removeItem('hgt.token')
  location.assign('/preview/')
}
</script>

<template>
  <div class="scene">
    <div class="vignette"></div>
    <div class="stage">
      <header class="topbar">
        <BrandMark />
        <div class="title">
          <h2>房间大厅</h2>
          <p>加入一间推理室，或回到上次的桌子</p>
        </div>
        <a class="btn" v-if="S.me && !S.guest" href="/preview/?game=night">夜班总机　18+</a>
        <div class="me">
          <PlayerAvatar :name="S.me?.name ?? '?'" :url="S.me?.avatar_url" :guest="!!S.guest" />
          <span>{{ S.me?.name }}</span>
          <template v-if="S.me && !S.guest">
            <button class="link" type="button" :disabled="savingAvatar" @click="avatarInput?.click()">
              {{ savingAvatar ? "上传中…" : "更换头像" }}
            </button>
            <input ref="avatarInput" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="changeAvatar">
          </template>
          <button class="link" @click="logout">退出</button>
        </div>
      </header>

      <div class="grid">
        <section class="panel list">
          <div class="panel-head">
            <Icon name="home" :size="15" /> 房间列表
            <span class="count">{{ rooms.length }}</span>
            <span class="spacer"></span>
            <button class="mini-btn" @click="loadRooms"><Icon name="refresh" :size="13" /> 刷新</button>
          </div>

          <div class="filter">
            <div class="field">
              <Icon name="search" :size="14" class="dim" />
              <input v-model="keyword" placeholder="搜索房间名 / 房间码 / 房主" />
            </div>
          </div>

          <ul v-if="rooms.length" class="rooms">
            <li v-for="r in rooms" :key="r.code" :class="{ mine: r.mine }" @click="open(r)">
              <div class="thumb"><Icon name="door" :size="18" /></div>
              <div class="info">
                <div class="line">
                  <b>{{ r.name }}</b>
                  <span v-if="r.mine" class="tag wine">我的</span>
                  <span v-if="r.status !== 'active'" class="tag warn">{{ r.status === 'banned' ? '已封禁' : '不可用' }}</span>
                  <span v-if="r.mode === 'mechanism' || r.mode === 'guided'" class="tag mute">{{ r.mode === 'mechanism' ? '机制汤' : '新人路线' }}</span>
                  <span v-if="r.has_password" class="tag mute"><Icon name="lock" :size="9" /> 口令</span>
                </div>
                <div class="sub">
                  <span>房主 {{ r.host }}</span>
                  <span class="dot">·</span>
                  <span>房间码 {{ r.code }}</span>
                  <span class="dot">·</span>
                  <span>{{ r.online }} 人在线</span>
                </div>
              </div>
              <button class="btn enter" :disabled="loading || r.status !== 'active'" @click.stop="open(r)">
                加入 <Icon name="chevronRight" :size="13" />
              </button>
            </li>
          </ul>

          <div v-else class="empty">
            <Icon name="door" :size="26" />
            <p>还没有可加入的房间</p>
          </div>
        </section>

        <aside class="side">
          <form class="panel join" @submit.prevent="createRoom">
            <div class="panel-head">创建普通房间</div>
            <div class="join-body">
              <div class="field"><input v-model="newRoom" maxlength="20" placeholder="房间名" required /></div>
              <button class="btn wide" :disabled="loading || !newRoom.trim()">创建并进入</button>
            </div>
          </form>
          <section class="panel join">
            <div class="panel-head"><Icon name="key" :size="14" /> 用房间码加入</div>
            <div class="join-body">
              <div class="field">
                <Icon name="door" :size="14" class="dim" />
                <input v-model="joinCode" maxlength="8" placeholder="6 位房间码" @keydown.enter="go(joinCode, joinPassword)" />
              </div>
              <div class="field">
                <Icon name="lock" :size="14" class="dim" />
                <input v-model="joinPassword" type="password" placeholder="房间口令（没设就留空）" @keydown.enter="go(joinCode, joinPassword)" />
              </div>
              <button class="btn primary wide" :disabled="!joinCode.trim() || loading" @click="go(joinCode, joinPassword)">
                进入房间
              </button>
            </div>
          </section>

          <section v-if="last" class="panel back">
            <div class="panel-head"><Icon name="refresh" :size="14" /> 上次的桌子</div>
            <div class="back-body">
              <p>{{ last.name }}</p>
              <button class="btn wide" @click="go(last.code, '')" :disabled="loading">回到 {{ last.code }}</button>
            </div>
          </section>

          <section v-if="!S.guest" class="panel note recommendations">
            <div class="panel-head"><Icon name="star" :size="14" /> 好汤推荐</div>
            <ul v-if="recommendations.length">
              <li v-for="item in recommendations.slice(0, 5)" :key="item.id">
                <PuzzleCover class="recommended-cover" :card="item" />
                <strong>{{ item.title }}</strong><br />
                <small><template v-if="item.adult">强烈内容 · </template>{{ item.difficulty }}汤 · AI {{ item.quality_score }}/10<template v-if="item.rating != null"> · 玩家 {{ item.rating.toFixed(1) }}/5</template></small>
              </li>
            </ul>
            <ul v-else><li>{{ recommendationStatus }}</li></ul>
            <button class="btn wide ghost" @click="$emit('quality')">独立盲测与题库验收</button>
          </section>
          <section class="panel note">
            <div class="panel-head"><Icon name="book" :size="14" /> 还没搬过来的</div>
            <ul>
              <li>创建其他模式 / 提交新汤</li>
              <li>汤库与个人档案</li>
              <li>管理后台</li>
            </ul>
            <a class="btn wide ghost" href="/">打开经典界面</a>
          </section>
        </aside>
      </div>

      <div v-if="pendingRoom" class="modal" @click.self="pendingRoom = null">
        <div class="modal-card">
          <h3>{{ pendingRoom.name }}</h3>
          <p>这间房设了口令。</p>
          <div class="field">
            <Icon name="lock" :size="14" class="dim" />
            <input v-model="password" type="password" autofocus placeholder="输入房间口令" @keydown.enter="submitPassword" />
          </div>
          <div class="modal-actions">
            <button class="btn" @click="pendingRoom = null">取消</button>
            <button class="btn primary" :disabled="loading" @click="submitPassword">进入</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.recommended-cover { height: 76px !important; margin-bottom: 7px; border-radius: 4px; }
.scene {
  position: relative; min-height: 100vh;
  background: #07090a url('../assets/room-backdrop.png') center / cover no-repeat;
  overflow: hidden;
}
.vignette {
  position: absolute; inset: 0;
  background:
    radial-gradient(85% 65% at 40% 28%, rgba(0,0,0,.05), rgba(4,5,6,.7) 92%),
    linear-gradient(180deg, rgba(4,6,7,.4), rgba(4,6,7,.1) 35%, rgba(4,6,7,.78));
  pointer-events: none;
}
.stage {
  position: relative; z-index: 1;
  height: 100vh; max-width: 1180px; margin: 0 auto;
  padding: 0 24px 24px; display: flex; flex-direction: column;
}
.topbar { height: 78px; display: flex; align-items: center; gap: 28px; flex: none; }
.title h2 { font-size: 17px; letter-spacing: .1em; color: #ece4d6; }
.title p { font-size: 11px; color: var(--text-mute); }
.me { margin-left: auto; display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-dim); }
.me .avatar { width: 28px; height: 28px; font-size: 12px; }
.link { font-size: 11px; color: var(--text-mute); text-decoration: underline; }

.grid { flex: 1; min-height: 0; display: grid; grid-template-columns: minmax(0,1fr) 292px; gap: 20px; }
.panel { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.mini-btn { display: flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-mute); }
.mini-btn:hover { color: var(--c-paper); }

.filter { padding: 12px 16px; border-bottom: 1px solid var(--line); }
.rooms { flex: 1; overflow: auto; padding: 8px; }
.rooms li {
  display: flex; align-items: center; gap: 12px;
  padding: 12px 12px; border-radius: 10px; cursor: pointer;
  border: 1px solid transparent; transition: .16s;
}
.rooms li:hover { background: rgba(197,181,154,.06); border-color: var(--line); }
.thumb {
  width: 44px; height: 44px; border-radius: 8px; flex: none;
  display: grid; place-items: center; color: var(--c-paper);
  background: linear-gradient(160deg, rgba(43,50,56,.8), rgba(11,13,15,.9));
  border: 1px solid var(--line);
}
.info { flex: 1; min-width: 0; }
.line { display: flex; align-items: center; gap: 7px; }
.line b { font-size: 13.5px; font-weight: 500; color: #e4dbcb; }
.sub { display: flex; gap: 6px; font-size: 11px; color: var(--text-mute); margin-top: 3px; }
.dot { opacity: .5; }
.enter { padding: 7px 14px; font-size: 12px; border-radius: 8px; }
.enter:hover:not(:disabled) { border-color: rgba(217,162,108,.5); }

.empty {
  flex: 1; display: grid; place-content: center; gap: 12px; justify-items: center;
  color: var(--text-mute); font-size: 12px;
}
.empty .btn { padding: 8px 16px; font-size: 12px; }

.side { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.join-body { padding: 12px 16px 16px; display: flex; flex-direction: column; gap: 9px; }
.btn.wide { padding: 10px; font-size: 12.5px; }
.back-body { padding: 12px 16px 16px; display: flex; flex-direction: column; gap: 9px; }
.back-body p { font-size: 12px; color: var(--text-dim); }
.note ul { padding: 10px 16px; display: flex; flex-direction: column; gap: 6px; font-size: 11.5px; color: var(--text-mute); }
.note ul li::before { content: "· "; }
.note .btn { margin: 0 16px 14px; }

.modal {
  position: fixed; inset: 0; z-index: 120;
  display: grid; place-items: center;
  background: rgba(4,5,6,.72); backdrop-filter: blur(4px);
}
.modal-card {
  width: 320px; padding: 22px;
  background: #12171a; border: 1px solid var(--line-strong); border-radius: 14px;
  box-shadow: 0 30px 70px rgba(0,0,0,.7);
}
.modal-card h3 { font-size: 17px; color: #eee5d6; }
.modal-card p { font-size: 12px; color: var(--text-mute); margin: 6px 0 12px; }
.modal-actions { display: flex; gap: 10px; margin-top: 14px; }
.modal-actions .btn { flex: 1; padding: 9px; font-size: 12.5px; }
@media (max-width: 740px) {
  .stage { height: auto; padding: 0 12px 16px; }
  .topbar { height: auto; padding: 12px 0; gap: 12px; flex-wrap: wrap; }
  .grid { grid-template-columns: minmax(0, 1fr); gap: 12px; }
}
</style>
