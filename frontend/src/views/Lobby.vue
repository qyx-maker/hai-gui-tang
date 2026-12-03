<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import Icon from '../components/Icon.vue'
import BrandMark from '../components/BrandMark.vue'
import { S, enterRoom, loadRooms, readLastRoomPublic } from '../store'

const keyword = ref('')
const joinCode = ref('')
const joinPassword = ref('')
const showJoin = ref(false)
const pendingRoom = ref<any>(null)
const password = ref('')
const loading = ref(false)

onMounted(() => {
  if (!S.rooms.length) loadRooms()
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
  if (room.has_password && room.code !== last?.code) {
    pendingRoom.value = room
    password.value = ''
    return
  }
  await go(room.code, '')
}

async function go(code: string, pwd: string) {
  if (!code) return
  loading.value = true
  pendingRoom.value = null
  await enterRoom(code, pwd)
  loading.value = false
}

async function submitPassword() {
  if (!pendingRoom.value) return
  await go(pendingRoom.value.code, password.value)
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
        <div class="me">
          <div class="avatar">{{ (S.me?.name ?? '?').slice(0, 1) }}</div>
          <span>{{ S.me?.name }}</span>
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
                  <span v-if="r.status === 'pending'" class="tag warn">待批准</span>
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
            <a class="btn" href="/">去经典界面创建一间</a>
          </div>
        </section>

        <aside class="side">
          <section class="panel join">
            <div class="panel-head"><Icon name="key" :size="14" /> 用房间码加入</div>
            <div class="join-body">
              <div class="field">
                <Icon name="door" :size="14" class="dim" />
                <input v-model="joinCode" maxlength="8" placeholder="6 位房间码" @keydown.enter="go(joinCode, '')" />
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
              <button class="btn wide" @click="go(last.code, '')">回到 {{ last.code }}</button>
            </div>
          </section>

          <section class="panel note">
            <div class="panel-head"><Icon name="book" :size="14" /> 还没搬过来的</div>
            <ul>
              <li>创建房间 / 提交新汤</li>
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
</style>
