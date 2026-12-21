<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { openDesk, api } from '../lib/desk'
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
const mode=ref('classic'), secret=ref(''), creating=ref(false)
async function createRoom() {
  if (loading.value || !newRoom.value.trim()) return
  creating.value=true
  try {
    const result = await request<{room:{code:string}}>('/api/rooms', {name:newRoom.value.trim(),mode:mode.value,password:secret.value}, S.token)
    await loadRooms()
    creating.value=false
    await go(result.room.code, secret.value)
  } catch (e) { toast(e instanceof Error ? e.message : '建房失败') } finally {creating.value=false}
}
const joinCode = ref('')
const joinPassword = ref('')
const pendingRoom = ref<any>(null)
const password = ref('')
const loading = computed(() => S.busy || creating.value)

onMounted(async () => {
  if (!S.rooms.length && !S.guest) loadRooms()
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

const last = computed(()=>S.passwordRoom ? null : readLastRoomPublic())
watch(()=>S.passwordRoom,code=>{
  if(!code)return
  pendingRoom.value={name:'房间 '+code,code}
  password.value=''
},{immediate:true})

async function open(room: any) {
  if (loading.value || room.status !== 'active') return
  if (room.has_password && room.code !== last.value?.code) {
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
  await enterRoom(code, pwd, !pwd && code === last.value?.code ? last.value.proof : '')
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

async function logout() {
  try {await api('logout',{})}catch(e){toast((e as Error).message);return}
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
          <p>创建房间，或用朋友分享的房间码加入</p>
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

      <nav class="desk-nav" v-if="S.me && !S.guest">
        <button v-for="page in (['练习与汤库','我的档案','好友','账号与反馈'] as const)" :key="page" class="btn" @click="openDesk(page)">{{page}}</button>
        <button class="btn" @click="$emit('quality')">盲测与验收</button>
        <button v-if="S.me.role==='admin'" class="btn btn-primary" @click="openDesk('管理')">管理</button>
      </nav>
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
              <button v-if="r.can_manage" class="btn" @click.stop="openDesk('房间设置',r)">设置</button>
              <button class="btn enter" :disabled="loading || r.status !== 'active'" @click.stop="open(r)">
                加入 <Icon name="chevronRight" :size="13" />
              </button>
            </li>
          </ul>

          <div v-else-if="keyword" class="empty">没有找到对应的房间 <button class="btn" @click="keyword=''">清空搜索</button></div>
          <div v-else class="empty first">
            <Icon name="door" :size="34" />
            <h3>今晚，从哪一碗开始？</h3>
            <p>独自推理可直接练习。和朋友一起玩，在右侧建房或输入房间码。</p>
            <button class="btn btn-primary" @click="openDesk('练习与汤库')">选择练习汤　→</button>
          </div>
        </section>

        <aside class="side">
          <form class="panel join" @submit.prevent="createRoom">
            <div class="panel-head">创建房间</div>
            <div class="join-body">
              <div class="field"><input v-model="newRoom" maxlength="20" placeholder="房间名" required /></div>
              <select class="field" v-model="mode" aria-label="房间模式"><option value="classic">普通汤</option><option value="guided">新人路线</option><option value="mechanism">机制汤</option></select>
              <div class="field"><input type="password" v-model="secret" placeholder="设置口令（可选）" autocomplete="new-password" /></div>
              <button class="btn wide btn-primary" :disabled="loading || !newRoom.trim()">创建并进入</button>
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
            <div class="panel-head"><Icon name="refresh" :size="14" /> 上次的房间</div>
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
  background: var(--room-light);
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

.first{background:radial-gradient(ellipse,#b8804012,transparent 66%);text-align:center;padding:28px}
.first h3{font:24px var(--serif);color:var(--bone);letter-spacing:.05em}
.first p{max-width:345px;line-height:1.9;color:#c6bbab;font-size:14px}
.first button{margin-top:14px}
.desk-nav .btn{padding:8px 15px;font-size:14px}
.desk-nav{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px}
.desk-nav button.btn-primary{margin-left:auto}
.side>.panel{flex:none}
.side select{color:#e8dac6;background:#13181c;padding:9px 12px}
.side { overflow:auto; display: flex; flex-direction: column; gap: 14px; min-height: 0; }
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
