<script setup lang="ts">
import { computed, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import CausalBoard from "../components/CausalBoard.vue";
import ExplorationReview from "../components/ExplorationReview.vue";
import { editCausalChain } from "../store";
import type { CausalEdit, ClueRow, GameState, TableCards } from "../types/game";

const props = defineProps<{
  state: GameState;
  followed?: number[];
  me?: string;
  canQuote?: boolean;
  canFollow?: boolean;
}>();
const emit = defineEmits<{
  quote: [card: ClueRow];
  follow: [seq: number, following: boolean];
}>();

const columns = [
  { key: "confirmed", title: "已确认", icon: "check" },
  { key: "excluded", title: "已排除", icon: "x" },
  { key: "pending", title: "待验证", icon: "help" },
] as const;
const cards = computed<TableCards>(() => {
  const source = props.state.table?.cards;
  function readable(rows: ClueRow[] = []) {
    return rows.filter(item => !item.to || item.to === props.me).map(item =>
      item.q ? item : { ...item, q: item.text ?? "", a: item.activity ?? "场景线索" });
  }
  return { confirmed: readable(source?.confirmed), excluded: readable(source?.excluded), pending: readable(source?.pending) };
});
const counts = computed(() => props.state.mechanism?.clue_followers ?? props.state.board?.clue_followers ?? {});
const names = computed(() => (props.state.table?.members ?? [])
  .map(id => props.state.players.find(player => player.id === id)?.name)
  .filter(Boolean));

const tab = ref<"clues" | "chain" | "exploration">(
  props.state.exploration?.closed ? "exploration"
    : props.state.phase === "revealed" && props.state.causal_chain?.revision ? "chain" : "clues",
);
const chain = computed(() => props.state.causal_chain);
const canEditChain = computed(() => props.state.phase === "playing" && props.canFollow === true);
watch(() => props.state.phase, phase => {
  if (phase === "revealed" && props.state.exploration) tab.value = "exploration";
  else if (phase === "revealed" && chain.value?.revision) tab.value = "chain";
});

function edit(operation: CausalEdit) {
  if (canEditChain.value && chain.value) editCausalChain(operation, chain.value.revision);
}

const selectedSeq = ref<number>();
const selected = computed(() => columns.flatMap(({ key }) => cards.value[key])
  .find(card => card.seq === selectedSeq.value));
</script>

<template>
  <section class="panel board" aria-label="推理桌">
    <header class="board-heading">
      <h2><Icon name="table" :size="17" /> 推理桌</h2>
      <p v-if="names.length">在桌：{{ names.join("、") }}</p>
    </header>
    <div v-if="chain || state.exploration" class="board-tabs" role="group" aria-label="推理桌视图">
      <button type="button" class="btn" :aria-pressed="tab === 'clues'" @click="tab = 'clues'">公开线索</button>
      <button v-if="chain" type="button" class="btn" :aria-pressed="tab === 'chain'" @click="tab = 'chain'">因果链（{{ chain.cards.length }}）</button>
      <button v-if="state.exploration" type="button" class="btn" :aria-pressed="tab === 'exploration'"
        @click="tab = 'exploration'">{{ state.exploration.closed ? "探索回顾" : "本桌探索" }}</button>
    </div>
    <CausalBoard v-if="tab === 'chain' && chain" :chain="chain" :tone="state.card?.tone"
      :editable="canEditChain" :review="state.phase === 'revealed'" @edit="edit" @clues="tab = 'clues'" />
    <ExplorationReview v-else-if="tab === 'exploration' && state.exploration"
      :summary="state.exploration" :chain="chain" />
    <div v-else class="columns">
      <section v-for="column in columns" :key="column.key" :class="column.key">
        <h3><Icon :name="column.icon" :size="13" /> {{ column.title }} <span>{{ cards[column.key].length }}</span></h3>
        <p v-if="!cards[column.key].length" class="empty">暂无线索</p>
        <ul v-else>
          <li v-for="card in cards[column.key]" :key="card.seq">
            <button type="button" class="paper" :aria-pressed="selectedSeq === card.seq"
              @click="selectedSeq = selectedSeq === card.seq ? undefined : card.seq">
              <small>#{{ card.seq }} · {{ card.a }}</small>
              <span>{{ card.q }}</span>
            </button>
          </li>
        </ul>
      </section>
    </div>

    <article v-if="tab === 'clues' && selected" class="paper detail">
      <header><small>#{{ selected.seq }} · {{ selected.name }}</small>
        <button type="button" aria-label="收起线索" @click="selectedSeq = undefined"><Icon name="x" :size="15" /></button>
      </header>
      <h3>{{ selected.q }}</h3>
      <p>裁决：{{ selected.a }}<template v-if="selected.label"> · {{ selected.label }}</template></p>
      <p v-if="selected.split">{{ selected.split }}</p>
      <footer>
        <button v-if="canEditChain && chain && cards.confirmed.some(card => card.seq === selected?.seq)"
          type="button" :disabled="chain.cards.some(card => card.seq === selected?.seq)"
          @click="edit({ action: 'add', seq: selected.seq })">
          {{ chain.cards.some(card => card.seq === selected?.seq) ? "已收录证据" : "收录为证据卡" }}
        </button>
        <button v-if="canQuote" type="button" @click="emit('quote', selected)">引用提问</button>
        <button v-if="canFollow && (state.mechanism || selected.label)" type="button" :aria-pressed="followed?.includes(selected.seq) ?? false"
          @click="emit('follow', selected.seq, !followed?.includes(selected.seq))">
          {{ followed?.includes(selected.seq) ? "取消关注" : "关注线索" }}
          （{{ counts[selected.seq] ?? 0 }}）
        </button>
      </footer>
    </article>
  </section>
</template>

<style scoped>
.board { padding: 16px; color: var(--text); }
.board-heading { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 14px; }
.board-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.board-tabs button[aria-pressed="true"] { border-color: var(--c-paper); }
.board-heading h2, .columns h3 { display: flex; align-items: center; gap: 6px; }
.board-heading h2 { font-size: 17px; }
.board-heading p, .empty { font-size: 12px; color: var(--text-dim); }
.columns { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.columns section { min-width: 0; padding: 10px; background: #0c1012; border-top: 2px solid var(--ink); border-radius: 5px; }
.confirmed { --ink: #9bc7a5; }
.excluded { --ink: #e6a198; }
.pending { --ink: #e2b97e; }
.columns h3 { font-size: 12px; color: var(--ink); margin-bottom: 10px; }
.columns h3 span { margin-left: auto; }
.columns ul { display: grid; gap: 7px; max-height: 256px; overflow: auto; padding: 2px; }
.paper { color: #2b211a; background: #e7d9bd; border-radius: 4px; overflow-wrap: anywhere; }
button.paper { width: 100%; text-align: left; display: grid; gap: 4px; padding: 8px; }
.paper[aria-pressed="true"] { outline: 2px solid var(--ink); }
.paper small { color: #634e3d; font-size: 11px; }
.paper span, .paper p { font-size: 13px; line-height: 1.55; }
.detail { margin-top: 13px; padding: 12px; }
.detail header { display: flex; justify-content: space-between; align-items: center; }
.detail h3 { margin: 6px 0; font-size: 16px; }
.detail footer { display: flex; flex-wrap: wrap; gap: 8px; }
.detail footer button { border: 1px solid #927a64; border-radius: 4px; padding: 5px 8px; margin-top: 8px; font-size: 12px; }
@media (max-width: 520px) {
  .columns { grid-template-columns: 1fr; }
  .columns ul { max-height: 175px; }
}
</style>
