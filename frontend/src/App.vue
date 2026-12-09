<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  S, boot, phase, leaveRoom, talk, ask, guess, useHint, endRound, followClue,
  setReady, setSettings, setGuestsAllowed, reviewAnswer, groupAnswer, submitTheory, concludeTheory, watchRound, unwatch,
  throwPrank, reflectPrank, washPrank, slapTable, flipTable, recoverTable, togglePranks, send, replyGroupAnswer, setDeductionTable,
} from './store'
import LoginView from './LoginView.vue'
import Lobby from './views/Lobby.vue'
import QualityDesk from './views/QualityDesk.vue'
import RoomInterior from './views/RoomInterior.vue'
import MechanismRoom from './views/MechanismRoom.vue'
import QuizDesk from './views/QuizDesk.vue'

const qualityOpen = ref(false)
onMounted(boot)

const qa = computed(() =>
  (S.state?.history ?? [])
    .filter((m: any) => m.kind === 'answer')
    .slice(-40)
    .map((m: any) => ({
      seq: m.seq,
      pid: m.pid,
      name: m.name || '玩家',
      self: m.pid === S.me?.id,
      chat_color: m.chat_color,
      q: m.q || '',
      a: m.a === '一半对' ? '一半对。' : (m.a || '无关') + '。',
      review: m.review ?? null,
      corrected: !!m.original_answer,
      original: m.original_answer,
    }))
)

function guided(action: 'advance' | 'reveal' | 'continue', puzzleId?: string) {
  send({ type: 'guided_' + action, round_id: S.state.round_id, puzzle_id: puzzleId ?? null })
}

function vote(puzzleId: string) {
  send({ type: 'vote_soup', puzzle_id: puzzleId })
}
</script>

<template>
  <div v-if="S.view === 'boot'" class="boot">
    <span class="mark">海龟汤</span>
    <p>正在回到推理室…</p>
    <a href="/">用经典界面打开</a>
  </div>

  <LoginView v-else-if="S.view === 'login'" />

  <QualityDesk v-else-if="S.view === 'lobby' && qualityOpen && !S.guest" @close="qualityOpen = false" />
  <Lobby v-else-if="S.view === 'lobby' || !S.state" @quality="qualityOpen = true" />

  <template v-else>
    <MechanismRoom v-if="S.state.mechanism" :key="`${S.state.phase === 'lobby' ? 'lobby' : 'scene'}:${S.state.round_id}`"
      :state="S.state" :evidence="S.priv.mechanism_evidence ?? []" :followed="S.priv.followed_clues ?? []"
      :me="S.me?.id ?? ''" :online="S.online" :voted-for="S.priv.voted_for"
      :previous-mine="S.priv.previous_round" @leave="leaveRoom" />
    <RoomInterior
      v-else-if="phase === 'lobby'"
      :room="S.room as any"
      :state="S.state"
      :me="{ id: S.me?.id ?? 'u0', name: S.me?.name ?? '' }"
      :online="S.online"
      :guests-allowed="S.guestsAllowed"
      :voted-for="S.priv.voted_for"
      :previous-mine="S.priv.previous_round"
      @vote="vote"
      @leave="leaveRoom"
      @ready="setReady"
      @settings="setSettings"
      @private="setGuestsAllowed"
      @pranks="togglePranks"
      @guided="guided('advance')"
    />
    <QuizDesk
      v-else
      :state="S.state"
      :priv="S.priv"
      :me="{ id: S.me?.id ?? 'u0', name: S.me?.name ?? '', level: 1 }"
      :qa="qa"
      :key="S.state.round_id"
      :online="S.online"
      :practice="S.room?.practice"
      :prank-cues="S.prankCues"
      :prank-defense="S.prankDefense"
      @table="setDeductionTable"
      @follow="followClue"
      @group-reply="replyGroupAnswer"
      @guided="guided"
      @ask="(text: string, extra?: any) => ask(text, extra || {})"
      @guess="(text: string, mates?: string[]) => (mates?.length ? groupAnswer(text, mates) : guess(text))"
      @talk="talk"
      @judge-talk="text => send({ type: 'judge_talk', text })"
      @hint="useHint"
      @end="endRound"
      @leave="leaveRoom"
      @review="reviewAnswer"
      @submit-theory="submitTheory"
      @conclude-theory="concludeTheory"
      @throw="(id: string, cost: number, power: number) => throwPrank(id, cost, power)"
      @reflect="reflectPrank"
      @wash="washPrank"
      @pranks="togglePranks"
      @slap="slapTable"
      @flip="flipTable"
      @recover="recoverTable"
      @watch="watchRound"
      @unwatch="unwatch"
    />
  </template>

  <transition name="fade">
    <div v-if="S.toastMsg" class="toast">{{ S.toastMsg }}</div>
  </transition>
  <div v-if="!S.online && S.view === 'room'" class="offline">连接中断，正在重连…</div>
</template>

<style scoped>
.boot {
  min-height: 100vh; display: grid; place-content: center; gap: 10px; text-align: center;
  background: #07090a url('./assets/room-backdrop.png') center / cover no-repeat;
}
.mark { font-family: var(--font-display); font-size: 34px; letter-spacing: .2em; color: #f1e9dc; }
.boot p { font-size: 12px; color: var(--text-mute); letter-spacing: .1em; }
.boot a { font-size: 12px; color: var(--c-paper); text-decoration: underline; }

.toast {
  position: fixed; left: 50%; bottom: 84px; transform: translateX(-50%);
  z-index: 200; padding: 10px 18px; border-radius: 8px;
  background: rgba(11, 13, 15, .95); border: 1px solid rgba(197, 181, 154, .25);
  color: #e8e2d6; font-size: 13px; box-shadow: 0 12px 30px rgba(0, 0, 0, .6);
  max-width: 70vw;
}
.offline {
  position: fixed; left: 50%; top: 12px; transform: translateX(-50%);
  z-index: 200; padding: 5px 14px; border-radius: 6px;
  background: rgba(122, 22, 26, .9); color: #f2dcd8; font-size: 11.5px;
}
.fade-enter-active, .fade-leave-active { transition: opacity .2s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
