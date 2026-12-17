<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import investigationRoom from './assets/investigation-room.png'
import { classicHref, readInvitation, request, RequestError, type InvitationDetails } from './entry'

type Mode = 'login' | 'register' | 'guest'
type Notice = { kind: 'error' | 'success', message: string }

const choice = ref(new URLSearchParams(location.search).get('game') || 'all')
const invitation = readInvitation()
const legacy = classicHref(invitation)
const previewHref = (inv: { code: string } | null) =>
  '/preview/' + (inv ? `?room=${inv.code}` : '?game=' + encodeURIComponent(choice.value))
const mode = ref<Mode>('login')
const registrationOpen = ref(false)
const invitedRoom = ref<InvitationDetails | null>(null)
const savedUser = ref('')
const username = ref('')
const password = ref('')
const nickname = ref('')
const roomPassword = ref('')
const showPassword = ref(false)
const pending = ref(false)
const notice = ref<Notice | null>(null)
const inviteError = ref('')
const usernameField = ref<HTMLInputElement | null>(null)
const nicknameField = ref<HTMLInputElement | null>(null)
const revealLabel = computed(() => showPassword.value ? '隐藏密码' : '显示密码')
const title = computed(() => {
  if (mode.value === 'guest') return invitedRoom.value?.name ?? '访客进入'
  return mode.value === 'register' ? '注册账号' : '进入推理室'
})
const submitLabel = computed(() => {
  if (pending.value) return mode.value === 'register' ? '正在注册…' : '正在进入…'
  if (mode.value === 'guest') return '加入房间'
  return mode.value === 'register' ? '立即注册' : '进入游戏'
})

function changeMode(value: Mode) {
  if (pending.value || mode.value === value) return
  mode.value = value
  notice.value = null
  password.value = ''
  roomPassword.value = ''
  showPassword.value = false
  nextTick(() => (value === 'guest' ? nicknameField.value : usernameField.value)?.focus())
}

async function submit() {
  if (pending.value) return
  pending.value = true
  notice.value = null
  try {
    if (mode.value === 'guest' && invitation && invitedRoom.value) {
      const { token } = await request<{ token: string }>('/api/invites/' + invitation.code + '/join', {
        invite: invitation.key,
        nickname: nickname.value.trim(),
        password: roomPassword.value,
      })
      sessionStorage.setItem('hgt.guest', JSON.stringify({ code: invitation.code, token, name: nickname.value.trim() }))
      window.location.assign(previewHref(invitation))
    } else if (mode.value === 'register') {
      const result = await request<{ message: string }>('/api/register', {
        username: username.value.trim(),
        password: password.value,
      })
      pending.value = false
      changeMode('login')
      notice.value = { kind: 'success', message: result.message }
    } else {
      const { token } = await request<{ token: string }>('/api/login', {
        username: username.value.trim(),
        password: password.value,
      })
      localStorage.setItem('hgt.token', token)
      window.location.assign(previewHref(invitation))
    }
  } catch (error) {
    notice.value = { kind: 'error', message: error instanceof Error ? error.message : '暂时连不上游戏，请稍后重试。' }
  } finally {
    pending.value = false
  }
}

onMounted(async () => {
  const savedToken = localStorage.getItem('hgt.token')
  const [status, account, room] = await Promise.allSettled([
    request<{ register_open: boolean }>('/api/status'),
    savedToken ? request<{ username: string }>('/api/me', undefined, savedToken) : null,
    invitation?.key ? request<InvitationDetails>('/api/invites/' + invitation.code + '/preview', { invite: invitation.key }) : null,
  ])
  if (status.status === 'fulfilled') registrationOpen.value = status.value.register_open
  if (account.status === 'fulfilled' && account.value) savedUser.value = account.value.username
  if (account.status === 'rejected' && account.reason instanceof RequestError && account.reason.status === 401) {
    if (localStorage.getItem('hgt.token') === savedToken) localStorage.removeItem('hgt.token')
  }
  if (room.status === 'fulfilled' && room.value) {
    invitedRoom.value = room.value
    if (!savedUser.value && !username.value && !password.value && mode.value === 'login') mode.value = 'guest'
  } else if (room.status === 'rejected') {
    inviteError.value = '访客邀请暂不可用。可以用正式账号继续入房。'
  }
})
</script>

<template>
  <main class="entry" :class="{hospital:choice==='night'}">
    <div class="entry-scene" aria-hidden="true">
      <img v-if="choice==='night'" class="night-poster" src="./night/art/rain.png" alt="">
      <img v-else class="entry-scene-image" :src="investigationRoom" alt="" fetchpriority="high">
    </div>

    <div class="entry-content">
      <a class="classic-link" :href="legacy">返回经典界面 <span aria-hidden="true">↗</span></a>

      <section class="entry-panel" aria-labelledby="entry-title">
        <header class="identity">
          <div class="wordmark">{{choice==='night'?'夜班总机':'海龟汤'}}</div>
          <p>{{choice==='night'?'第一人称合作调查 · 1–4 人':'好友推理派对'}}</p>
          <nav v-if="!invitation" class="dest" aria-label="选择游戏">
            <button v-for="(label,id) in {all:'全部汤题',清汤:'清汤',黑汤:'黑汤',adult:'18+ 现场',night:'夜班总机 18+'}" :key="id"
              :aria-pressed="choice===id" @click="choice=id">{{label}}</button>
          </nav>
        </header>

        <div class="entry-body">
          <div v-if="mode !== 'guest' && registrationOpen" class="segments" role="group" aria-label="账号操作">
            <button type="button" :aria-pressed="mode === 'login'" :disabled="pending" @click="changeMode('login')">登录</button>
            <button type="button" :aria-pressed="mode === 'register'" :disabled="pending" @click="changeMode('register')">注册</button>
          </div>

          <div class="entry-heading">
            <h1 id="entry-title">{{ title }}</h1>
            <p v-if="mode === 'guest'">用临时昵称入座，本桌按休闲局计分。</p>
            <p v-else-if="mode === 'register'">注册后即可登录。</p>
            <p v-else-if="invitation">登录后继续进入朋友邀请的房间。</p>
            <p v-else-if="choice==='night'">登录后独立组队。含血迹、死亡与身体异变，须确认已满 18 岁。</p>
            <p v-else>和朋友坐到同一桌，问出故事背后的真相。</p>
          </div>

          <p v-if="inviteError && mode !== 'guest'" class="notice" role="status">{{ inviteError }}</p>

          <div v-if="savedUser && mode === 'login'" class="saved-account">
            <span>已登录 · {{ savedUser }}</span>
            <a class="secondary" :href="previewHref(invitation)">{{ invitation ? '继续入房' : '进入大厅' }}</a>
          </div>

          <form class="entry-form" :aria-busy="pending" @submit.prevent="submit">
            <template v-if="mode === 'guest'">
              <label for="entry-nickname">临时昵称</label>
              <input id="entry-nickname" ref="nicknameField" v-model="nickname" autocomplete="nickname"
                maxlength="12" placeholder="怎么称呼你？" :disabled="pending" required>
              <template v-if="invitedRoom?.has_password">
                <label for="entry-room-password">房间口令</label>
                <input id="entry-room-password" v-model="roomPassword" type="password" maxlength="128"
                  placeholder="输入朋友发来的口令" :disabled="pending" required>
              </template>
            </template>
            <template v-else>
              <label for="entry-username">用户名</label>
              <input id="entry-username" ref="usernameField" v-model="username" autocomplete="username"
                autocapitalize="none" :minlength="mode === 'register' ? 3 : undefined" maxlength="20"
                placeholder="输入用户名" :disabled="pending" required>
              <label for="entry-password">密码</label>
              <div class="password-field">
                <input id="entry-password" v-model="password" :type="showPassword ? 'text' : 'password'"
                  :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
                  :minlength="mode === 'register' ? 8 : undefined"
                  :placeholder="mode === 'register' ? '至少 8 位' : '输入密码'" :disabled="pending" required>
                <button type="button" class="password-toggle" :aria-label="revealLabel"
                  :aria-pressed="showPassword" :disabled="pending" @click="showPassword = !showPassword">{{ showPassword ? '隐藏' : '显示' }}</button>
              </div>
            </template>
            <p v-if="notice" class="notice" :class="notice.kind" :role="notice.kind === 'error' ? 'alert' : 'status'">{{ notice.message }}</p>
            <button class="primary" type="submit" :disabled="pending">
              <span v-if="pending" class="spinner" aria-hidden="true"></span>{{ submitLabel }}
              <span v-if="!pending" class="chevron" aria-hidden="true"></span>
            </button>
          </form>

          <button v-if="invitedRoom && !savedUser" type="button" class="secondary entry-alternative" :disabled="pending"
            @click="changeMode(mode === 'guest' ? 'login' : 'guest')">
            {{ mode === 'guest' ? '使用正式账号' : '访客进入' }} <span class="chevron" aria-hidden="true"></span>
          </button>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.dest {display:flex;justify-content:center;flex-wrap:wrap;gap:6px 10px;margin:18px -14px 0}
.dest button {color:#bbafa0;font:13px var(--sans);padding:6px 1px;border-bottom:1px solid transparent}
.dest button[aria-pressed=true],.dest button:hover {color:#ffc688;border-color:currentColor}
.night-poster{position:absolute;width:205%;height:205%;max-width:none;object-fit:cover;object-position:12% top;left:0;top:0}
.entry .identity{padding:20px 15px 12px}
.entry .wordmark{font-size:48px}
</style>
