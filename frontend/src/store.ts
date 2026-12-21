/**
 * 全局游戏状态。视图吃这里的数据，动作通过方法发 WS 消息。
 * 房间协议见 server/app.py ws_endpoint()：enter / start / ask / guess / talk / hint / end / leave …
 */
import { computed, reactive } from 'vue'
import { GameSocket } from './lib/ws'
import { request, RequestError } from './entry'
import type { CausalEdit, PrankCue, PrankDefense, RoomSettingsUpdate, TableSlap } from './types/game'

export type View = 'boot' | 'login' | 'lobby' | 'room'

function roomKey(){return 'hgt.last-room.'+S.me?.id.replace(/^u/,'')}
const TABLE_ROUND = 'hgt.tableRound'

export const S = reactive({
  view: 'boot' as View,
  token: '' as string,
  guest: null as null | { code: string; token: string; name?: string },
  me: null as null | { id: string; name: string; role: string; avatar_url?: string | null },
  room: null as null | { code: string; name: string; host?: string; mine?: boolean; can_manage?: boolean; practice?: boolean; proof?: string },
  state: null as any,
  entryConsent: null as any,
  priv: {} as any,
  puzzles: [] as any[],
  rooms: [] as any[],
  passwordRoom: '',
  guestsAllowed: false,
  online: false,
  busy: false,
  leaving: false,
  notice: '' as string,
  toastMsg: '' as string,
  prankCues: [] as PrankCue[],
  prankDefense: null as PrankDefense | null,
})

let socket: GameSocket | null = null
let toastTimer: number | null = null
let prankCueKey = 0

export function toast(text: string) {
  S.toastMsg = text
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => (S.toastMsg = ''), 3200)
}

export const phase = computed(() => S.state?.phase ?? 'lobby')
export const isHost = computed(() => !!S.state && S.state.host === S.me?.id)
export const myPlayer = computed(() => S.state?.players?.find((p: any) => p.id === S.me?.id) ?? null)
export const asksLeft = computed(() => S.priv?.asks_available ?? null)

/* ------------------------------- 启动 ------------------------------- */

export async function boot() {
  S.notice = ""
  S.guest = readGuest()
  const room = new URLSearchParams(location.search).get('room')?.trim().toLowerCase()
  const token = localStorage.getItem('hgt.token')
  if (token || S.guest?.code !== room) S.guest = null
  S.token = token || S.guest?.token || ''
  if (!S.token) {
    S.view = 'login'
    return
  }
  if (S.guest) {
    await enterRoom(S.guest.code)
    return
  }
  try {
    const me = await request<{ id: number; username: string; role: string; avatar_url?: string | null }>('/api/me', undefined, S.token)
    S.me = { id: 'u' + me.id, name: me.username, role: me.role, avatar_url: me.avatar_url }
  } catch (e) {
    if(!(e instanceof RequestError) || e.status!==401){
      S.notice='未能恢复登录状态，请检查网络后重试。'
      return
    }
    localStorage.removeItem('hgt.token')
    S.token = ''
    S.view = 'login'
    return
  }
  if (!room && new URLSearchParams(location.search).get('game') === 'night') {
    S.view = 'lobby'
    return
  }
  // Adopt the previous Vue session once, then use the same account key as web.
  const oldRoom=localStorage.getItem('hgt.lastRoom')
  if(oldRoom&&!readLastRoom() && !room)localStorage.setItem(roomKey(),oldRoom)
  localStorage.removeItem('hgt.lastRoom')
  const remembered = readLastRoom()
  if (room) {
    await enterRoom(room, '', remembered?.code === room ? remembered.proof : '')
    return
  }
  if (remembered) {
    await enterRoom(remembered.code, '', remembered.proof)
    return
  }
  S.view = 'lobby'
  await loadRooms()
}

function readGuest() {
  try {
    const raw = sessionStorage.getItem('hgt.guest')
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

function readLastRoom(): { code: string; name: string; proof: string } | null {
  try {
    const raw = localStorage.getItem(roomKey())
    if (!raw) return null
    const data = JSON.parse(raw)
    return data?.code ? { code: data.code, name: data.name || data.code, proof: data.proof || '' } : null
  } catch {
    return null
  }
}

export function rememberRoom(code: string, name: string, proof: string) {
  if (S.guest) return
  localStorage.setItem(roomKey(), JSON.stringify({ code, name, proof }))
}

export function readLastRoomPublic() {
  return readLastRoom()
}

export function forgetRoom() {
  localStorage.removeItem(roomKey())
}

/* ------------------------------- 大厅 ------------------------------- */

export async function loadRooms() {
  try {
    const data = await request<{ rooms: any[] }>('/api/rooms', undefined, S.token)
    S.rooms = data.rooms
  } catch (e) {
    toast(e instanceof Error ? e.message : '房间列表加载失败')
  }
}

/* ------------------------------- 连接 ------------------------------- */

export async function enterRoom(code: string, password = '', proof = '', tutorial = '') {
  closeSocket()
  S.busy = true
  S.guestsAllowed = false
  S.passwordRoom = ''
  S.notice = ''
  const ws = new GameSocket(S.token, {
    onMessage(msg){
      if(msg.type==='error' && msg.code==='room_password' && !S.guest)S.passwordRoom=code
      if(msg.type==='error' && !S.room && !tutorial && !S.guest && readLastRoom()?.code===code)forgetRoom()
      onMessage(msg)
    },
    onOpen: () => {
      S.notice = ''
    },
    onClose: (code) => {
      S.entryConsent = null
      S.online = false
      if (code === 4002) {
        toast('这个账号已在另一处打开了房间')
        leaveToLobby()
        return
      }
      if (code === 4401 || code === 4003) {
        S.busy = false
        if (S.guest) sessionStorage.removeItem('hgt.guest')
        else localStorage.removeItem('hgt.token')
        S.guest = null
        S.token = ''
        toast('登录状态失效，请重新登录')
        S.view = 'login'
        return
      }
      if (S.view === 'room' && !S.leaving) {
        S.notice = '连接中断，正在重连…'
      }
    },
  }, tutorial ? {type:'tutorial',puzzle_id:tutorial} : { type: 'enter', room: code, password, resume: proof })
  socket = ws
  ws.connect()
}

export function closeSocket() {
  if (socket) {
    socket.close()
    socket = null
  }
  S.online = false
}

export function send(payload: Record<string, unknown>) {
  if (!socket || !socket.send(payload)) {
    toast('还没连上房间，请稍等')
    return false
  }
  return true
}

function onMessage(msg: any) {
  switch (msg.type) {
    case 'hello':
      S.me = { id: msg.player_id, name: msg.name, role: msg.role, avatar_url: msg.avatar_url }
      break

    case 'adult_join':
      S.entryConsent = msg.proposal
      break
    case 'entered':
      S.entryConsent = null
      S.room = {
        code: msg.room,
        name: msg.name,
        practice: !!msg.practice,
        can_manage: !!msg.can_author,
        proof: msg.resume || '',
      }
      S.view = 'room'
      S.busy = false
      if (!S.guest && !msg.practice) rememberRoom(msg.room, msg.name, msg.resume || '')
      if (msg.can_author) window.setTimeout(loadGuestInvite, 300)
      break

    case 'ward_pose':
      if (S.state?.round_id === msg.round_id && S.state.scene?.ward) {
        window.dispatchEvent(new CustomEvent('ward-pose', { detail:msg }))
      }
      break

    case 'state':
      S.online = true
      if (S.state?.round_id !== msg.state.round_id || msg.state.phase !== 'playing') {
        S.prankCues = []
        S.prankDefense = null
      }
      S.state = msg.state
      S.priv = msg.private || {}
      S.view = 'room'
      S.busy = false
      if (S.room && msg.state?.players) {
        const host = msg.state.players.find((p: any) => p.id === msg.state.host)
        S.room.mine = host?.id === S.me?.id
      }
      break

    case 'error':
      S.entryConsent = null
      S.busy = false
      if (!S.room) {
        closeSocket()
        if (S.guest) {
          sessionStorage.removeItem('hgt.guest')
          S.guest = null
          S.token = ''
          S.view = 'login'
        } else {
          S.view = 'lobby'
          loadRooms()
        }
      }
      toast(msg.message || '操作失败')
      break

    case 'left':
      leaveToLobby()
      break

    case 'kicked':
      toast(msg.message || '你被移出了房间')
      leaveToLobby()
      break

    case 'prank_action':
      if (S.state?.phase === 'playing' && msg.round_id === S.state.round_id) {
        S.prankCues = [...S.prankCues.slice(-15), { ...msg, key: ++prankCueKey }]
      }
      break

    case 'prank_defense':
      if (S.state?.phase === 'playing' && msg.round_id === S.state.round_id) S.prankDefense = msg
      break

    default:
      break
  }
}

export function leaveToLobby() {
  closeSocket()
  forgetRoom()
  sessionStorage.removeItem(TABLE_ROUND)
  S.room = null
  S.puzzles = []
  S.state = null
  S.priv = {}
  S.prankCues = []
  S.prankDefense = null
  S.busy = false
  if (S.guest) {
    sessionStorage.removeItem('hgt.guest')
    S.guest = null
    S.token = ''
    S.view = 'login'
    return
  }
  const url = new URL(location.href)
  if (url.searchParams.has('room')) {
    url.searchParams.delete('room')
    if (new URLSearchParams(url.hash.slice(1)).has('guest')) url.hash = ''
    history.replaceState(null, '', url)
  }
  S.view = 'lobby'
  loadRooms()
}

export function leaveRoom() {
  if (socket && socket.send({ type: 'leave' })) {
    // 服务端会回 left，这里不主动切视图
    return
  }
  leaveToLobby()
}

/* ------------------------------- 动作 ------------------------------- */

export function startRound(puzzleId: string) {
  return send({ type: 'start', puzzle_id: puzzleId })
}

export function ask(text: string, extra: Record<string, unknown> = {}) {
  const body = text.trim()
  if (!body) return false
  return send({ type: 'ask', text: body, round_id: S.state?.round_id, ...extra })
}

export function guess(text: string) {
  const body = text.trim()
  if (!body) return false
  return send({ type: 'guess', text: body })
}

export function talk(text: string, extra: Record<string, unknown> = {}) {
  const body = text.trim()
  if (!body) return false
  return send({ type: 'talk', text: body, round_id: S.state?.round_id, ...extra })
}

export function setReady(value: boolean) {
  return send({ type: 'ready', value })
}

export function sendRoomTalk(text: string) {
  return send({ type: 'room_talk', text })
}

export function setSettings(settings: RoomSettingsUpdate) {
  return send({ type: 'settings', ...settings })
}

/** 控制访客邀请是否开放 */
export async function setGuestsAllowed(enabled: boolean) {
  if (!S.room) return
  try {
    const res = await fetch(`/api/rooms/${S.room.code}/guest-invite`, {
      method: 'PUT',
      headers: { 'content-type': 'application/json', authorization: 'Bearer ' + S.token },
      body: JSON.stringify({ enabled }),
    })
    const data = await res.json().catch(() => null)
    if (!res.ok) throw new Error(data?.detail || '开关没保存成功')
    S.guestsAllowed = !!data?.invite
    toast(enabled ? '已开放访客加入' : '已关闭访客加入')
  } catch (e) {
    toast(e instanceof Error ? e.message : '开关没保存成功')
  }
}

export async function loadGuestInvite() {
  if (!S.room || !S.room.can_manage) return
  const code = S.room.code
  try {
    const data = await request<{ invite: string | null }>(`/api/rooms/${code}/guest-invite`, undefined, S.token)
    if (S.room?.code === code) S.guestsAllowed = !!data.invite
  } catch {
    S.guestsAllowed = false
  }
}

export function useHint() {
  const cost = S.state?.hint_cost ?? 0
  return send({ type: 'hint', cost })
}

export function endRound() {
  return send({ type: 'end' })
}

export function setDeductionTable(present: boolean) {
  const round = S.state?.round_id
  if (!round || !send({ type: 'table_presence', round_id: round, present })) return
  if (present) sessionStorage.setItem(TABLE_ROUND, round)
  else sessionStorage.removeItem(TABLE_ROUND)
}

export function editCausalChain(edit: CausalEdit, revision: number) {
  return send({ type: 'causal_chain', round_id: S.state?.round_id, revision, ...edit })
}

export function followClue(seq: number, follow: boolean) {
  return send({ type: 'clue_follow', seq, follow, round_id: S.state?.round_id })
}

/** 对某一条已裁决的问答申请复核（旧界面的「值得一判」） */
export function reviewAnswer(seq: number) {
  return send({ type: 'review_answer', seq, round_id: S.state?.round_id })
}

/** 和队友共同作答：答全也算通关，得分分摊 */
export function groupAnswer(text: string, teammates: string[]) {
  const body = text.trim()
  if (!body) return false
  return send({ type: 'group_answer', text: body, teammates })
}

export function replyGroupAnswer(id: string, accept: boolean) {
  return send({ type: 'group_answer_reply', id, accept })
}

export function submitTheory(text: string, isPublic: boolean, revises?: number) {
  return send({ type: 'theory_submit', round_id: S.state?.round_id, text, public: isPublic, revises })
}

export function concludeTheory(text: string, isPublic: boolean, revises?: number) {
  return send({
    type: 'conclude', round_id: S.state?.round_id, text, public: isPublic, revises, confirmed: true,
  })
}

export function requestAnswerFit(roundId: string, version: number | null) {
  return send({ type: 'answer_fit', round_id: roundId, version })
}

export function watchRound() {
  return send({ type: 'watch' })
}

export function unwatch() {
  return send({ type: 'unwatch' })
}

/* ---------------- 派对互动：丢大便 / 缩壳 / 清洗 / 拍桌 ---------------- */

export function throwPrank(targetId: string, cost: number, power = 0) {
  return send({ type: 'prank_throw', target: targetId, cost, power })
}

export function reflectPrank(flightId: string) {
  return send({ type: 'prank_reflect', flight_id: flightId })
}

export function washPrank() {
  return send({ type: 'prank_wash' })
}

export function slapTable(cue: TableSlap) {
  return send({ type: 'table_slap', cue })
}

export function flipTable() {
  return send({ type: 'table_flip', round_id: S.state?.round_id })
}

export function recoverTable(pickUp: boolean) {
  return send({ type: 'table_flip_recover', round_id: S.state?.round_id, pick_up: pickUp })
}

export function togglePranks(enabled: boolean) {
  return send({ type: 'prank_toggle', enabled })
}

export async function loadRoomPuzzles(code: string) {
  S.puzzles = []
  try {
    const data = await request<{ puzzles: any[] }>(`/api/rooms/${code}/puzzles`, undefined, S.token)
    if (S.room?.code === code) S.puzzles = data.puzzles
  } catch (e) {
    toast(e instanceof Error ? e.message : '汤库加载失败')
  }
}


export async function copyInvite(){
  const room=S.room
  if(!room?.can_manage)return
  try{
    const {invite}=await request<{invite:string|null}>('/api/rooms/'+room.code+'/guest-invite',undefined,S.token)
    if(S.room!==room)return
    const url=location.origin+'/preview/?room='+room.code+(invite?'#guest='+invite:'')
    try{await navigator.clipboard.writeText(url);toast('邀请链接已复制')}
    catch{window.prompt('复制邀请链接，仅分享给同伴',url)}
  }catch(e){toast((e as Error).message)}
}
