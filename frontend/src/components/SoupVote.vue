<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import PuzzleCover from "./PuzzleCover.vue";
import { send } from "../store";
import type { GameState } from "../types/game";

const props = defineProps<{ state: GameState; votedFor?: string | null; online?: boolean; next?: boolean }>();
const now = ref(Date.now());
const requested = ref(false);
const seconds = computed(() => Math.max(0, Math.ceil(((props.state.vote?.expires_at ?? 0) * 1000 - now.value) / 1000)));
const cards = computed(() => [...(props.state.next_cards ?? [])]
  .sort((a, b) => (props.state.vote?.counts[b.id] ?? 0) - (props.state.vote?.counts[a.id] ?? 0)));
const onlinePlayers = computed(() => props.state.players.filter(player => player.online).length);
let clock: number;

function suggest() {
  if (send({ type: "next_suggest", round_id: props.state.round_id })) requested.value = true;
}

onMounted(() => {
  clock = window.setInterval(() => (now.value = Date.now()), 500);
  if (props.next && !cards.value.length && props.online !== false) suggest();
});
onUnmounted(() => window.clearInterval(clock));
</script>

<template>
  <section class="vote-sheet" aria-label="全桌投票">
    <h3 v-if="next">投票续局</h3>
    <p v-if="state.vote" role="status">已投 {{ state.vote.voted }}/{{ state.vote.eligible }} 人 · 剩 {{ seconds }} 秒</p>
    <p v-else-if="next">优先选全桌未看过的汤。同票看最早的有效票。</p>
    <p v-else>任选一碗发起投票。全员投完或倒计时结束后，最高票自动开局。</p>
    <p v-if="votedFor && !next">已投 {{ votedFor }}，结算前可改票。</p>
    <template v-if="next">
      <ul>
        <li v-for="card in cards" :key="card.id">
          <button type="button" class="btn" :aria-pressed="votedFor === card.id"
            :disabled="online === false || (card.min_players ?? 0) > onlinePlayers || (!!state.vote && seconds === 0)"
            @click="send({ type: 'next_vote', round_id: state.round_id, puzzle_id: card.id })">
            <PuzzleCover class="vote-cover" :card="card" />
            <strong>{{ card.title }}</strong><span>{{ card.summary }}</span>
            <small>{{ card.seen ? `${card.seen} 人已看过` : "全桌未看过" }} · {{ state.vote?.counts[card.id] ?? 0 }} 票
              <template v-if="votedFor === card.id"> · 已投</template></small>
          </button>
        </li>
      </ul>
      <p v-if="!cards.length && requested">暂时没有可续的汤。</p>
      <button v-if="!cards.length" type="button" class="btn" :disabled="online === false" @click="suggest">刷新候选</button>
    </template>
  </section>
</template>

<style scoped>
.vote-sheet { padding: 13px 16px; display: grid; gap: 8px; border-top: 1px solid var(--line); background: #141819; }
.vote-sheet h3 { font-size: 17px; }
.vote-sheet p, small { color: var(--text-dim); font-size: 12px; }
.vote-sheet ul { display: grid; gap: 6px; }
.vote-sheet li button { width: 100%; display: grid; grid-template-columns: 68px minmax(0, 1fr); gap: 3px 10px; text-align: left; }
.vote-cover { grid-column: 1; grid-row: 1 / span 3; min-height: 58px; border-radius: 4px; }
.vote-sheet li strong, .vote-sheet li button > span:not(.vote-cover), .vote-sheet li small { grid-column: 2; }
.vote-sheet [aria-pressed="true"] { border-color: var(--c-paper); }
.vote-sheet li span { font-size: 12px; }
</style>
