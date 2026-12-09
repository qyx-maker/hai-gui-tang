<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import PuzzleCover from "../components/PuzzleCover.vue";
import PersonalChain from "../components/PersonalChain.vue";
import { depictsPublicClue } from "../lib/puzzleCovers";
import CausalBoard from "../components/CausalBoard.vue";
import ExplorationReview from "../components/ExplorationReview.vue";
import { editCausalChain } from "../store";
import type { CausalEdit, ClueRow, GameState, TableCards } from "../types/game";

const props = defineProps<{
  state: GameState;
  embedded?: boolean;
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
const showSharedChain = ref(false);
const chain = computed(() => props.state.causal_chain);
const canEditChain = computed(() => props.state.phase === "playing" && props.canFollow === true);
watch(() => props.state.phase, phase => {
  if (phase === "revealed" && props.state.exploration) tab.value = "exploration";
  else if (phase === "revealed" && chain.value?.revision) tab.value = "chain";
});

function edit(operation: CausalEdit) {
  if (canEditChain.value && chain.value) editCausalChain(operation, chain.value.revision);
}

const shelf = ref<(typeof columns)[number]["key"]>("confirmed");
const shelfChosen = ref(false);
const selectedSeq = ref<number>();
const detail = ref<HTMLElement>();
const shelfInfo = computed(() => columns.find(column => column.key === shelf.value)!);
watch(cards, (current, previous) => {
  if (shelfChosen.value || current[shelf.value].length || previous[shelf.value].length) return;
  const first = columns.find(({ key }) => current[key].length);
  if (first) shelf.value = first.key;
});
function openShelf(key: (typeof columns)[number]["key"]) {
  shelfChosen.value = true;
  shelf.value = key;
  selectedSeq.value = undefined;
}
async function openClue(seq: number) {
  selectedSeq.value = selectedSeq.value === seq ? undefined : seq;
  if (selectedSeq.value === undefined) return;
  await nextTick();
  detail.value?.scrollIntoView({ block: "nearest" });
}
const selected = computed(() => columns.flatMap(({ key }) => cards.value[key])
  .find(card => card.seq === selectedSeq.value));
</script>

<template>
  <section class="board" :class="{ panel: !embedded }" aria-label="推理桌">
    <header class="board-heading">
      <h2 v-if="!embedded"><Icon name="table" :size="17" /> 推理桌</h2>
      <p v-if="names.length">在桌：{{ names.join("、") }}</p>
    </header>
    <div v-if="chain || state.exploration" class="board-tabs" role="group" aria-label="推理桌视图">
      <button type="button" class="btn" :aria-pressed="tab === 'clues'" @click="tab = 'clues'">公开线索</button>
      <button v-if="chain" type="button" class="btn" :aria-pressed="tab === 'chain'" @click="tab = 'chain'">推理链（可选）</button>
      <button v-if="state.exploration" type="button" class="btn" :aria-pressed="tab === 'exploration'"
        @click="tab = 'exploration'">{{ state.exploration.closed ? "探索回顾" : "本桌探索" }}</button>
    </div>
    <div v-if="tab === 'chain' && chain" class="chain-space">
      <PersonalChain v-if="state.phase === 'playing'" :round="state.round_id" :room="state.room" :player="me" />
      <details :open="showSharedChain || state.phase === 'revealed'"
        @toggle="showSharedChain = ($event.target as HTMLDetailsElement).open">
        <summary>全桌共享因果链 · {{ chain.cards.length }} 张证物</summary>
        <CausalBoard :chain="chain" :card="state.card" :editable="canEditChain" :review="state.phase === 'revealed'"
          @edit="edit" @clues="tab = 'clues'" />
      </details>
    </div>
    <ExplorationReview v-else-if="tab === 'exploration' && state.exploration"
      :summary="state.exploration" :chain="chain" />
    <div v-else class="evidence-file">
      <div class="desk-lamp" aria-hidden="true"><i></i></div>
      <div class="file-tabs" role="group" aria-label="线索分类">
        <button v-for="column in columns" :key="column.key" :class="column.key" type="button"
          :aria-pressed="shelf === column.key" @click="openShelf(column.key)">
          <i class="folder-pin" aria-hidden="true"></i><Icon :name="column.icon" :size="13" /> {{ column.title }} <span>{{ cards[column.key].length }}</span>
        </button>
      </div>
      <div class="folder" :class="shelf">
        <p v-if="!cards[shelf].length" class="empty">
          {{ shelf === "confirmed" ? "主持人确认关键线索后，记录会留在这里。" : `暂无${shelfInfo.title}线索。` }}
        </p>
        <ul v-else class="clue-papers">
          <li v-for="card in cards[shelf]" :key="card.seq">
            <button type="button" class="paper" :aria-pressed="selectedSeq === card.seq"
              @click="openClue(card.seq)">
              <small>#{{ card.seq }} <b>{{ card.a }}</b></small>
              <span>{{ card.q }}</span>
            </button>
          </li>
        </ul>
      </div>
    </div>

    <article v-if="tab === 'clues' && selected" ref="detail" class="paper detail" aria-label="线索原文">
      <header><small>#{{ selected.seq }} · {{ selected.name }}</small>
        <button type="button" aria-label="收起线索" @click="selectedSeq = undefined"><Icon name="x" :size="15" /></button>
      </header>
      <h3>{{ selected.q }}</h3>
      <figure v-if="state.card && !state.card.cover_url && depictsPublicClue(state.card.id, selected.q)" class="scene-detail">
        <PuzzleCover :card="state.card" :detail="selected.q" />
        <figcaption>汤面场景局部</figcaption>
      </figure>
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
.chain-space { display: grid; gap: 12px; }
.chain-space summary { min-height: 44px; padding-block: 11px; cursor: pointer; }
.evidence-file { position: relative; padding-top: 48px; isolation: isolate; }
.desk-lamp { position: absolute; top: 0; left: 50%; transform: translateX(-50%); width: 82px; height: 40px; pointer-events: none; z-index: -1; }
.desk-lamp::before { content: ""; position: absolute; top: -23px; left: 39px; height: 27px; width: 4px; background: #201b17; }
.desk-lamp i { position: absolute; inset: 3px 10px 11px; border-radius: 66% 66% 21% 21%;
  background: linear-gradient(90deg, #3d3424, #918363 42%, #675b43 65%, #332c22);
  box-shadow: inset 0 -3px #d8c28b, 0 4px 11px #e1b96a70; }
.desk-lamp::after { content: ""; position: absolute; top: 25px; left: -92px; width: 266px; height: 140px;
  background: radial-gradient(ellipse at 50% 0, #e3c08281, #dfb97821 47%, transparent 73%); }
.folder-pin { position: absolute; top: 4px; left: 7px; width: 7px; height: 7px; border-radius: 50%;
  background: radial-gradient(at 28% 18%, #f0a485, #8e4940 56%, #542623); box-shadow: 1px 2px 1px #2b1e19bb; }
.scene-detail { width: min(100%, 195px); margin: 0 0 9px; padding: 4px; background: #f5ead5; box-shadow: 1px 3px 4px #58432845; }
.scene-detail .puzzle-cover { height: 90px; }
.scene-detail figcaption { color: #614d37; font-size: 11px; padding: 2px 3px; }

.board { min-width: 0; color: #f0e2c9; }
.board.panel { padding: clamp(12px, 2vw, 20px); }
.board-heading { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px; margin-bottom: 8px; }
.board-heading h2 { display: flex; align-items: center; gap: 6px; font-size: 17px; }
.board-heading p { font-size: 12px; color: #d4c7ae; }
.board-tabs { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
.board-tabs button { min-height: 44px; }
.board-tabs button[aria-pressed="true"] { color: #28251d; background: #dfd1b5; border-color: #f1e0bc; }
.file-tabs { display: flex; gap: 5px; position: relative; z-index: 1; }
.file-tabs button { position: relative; min-width: 0; min-height: 44px; padding: 10px clamp(6px, 2vw, 14px) 4px; display: flex; align-items: center;
  gap: 5px; color: #eee1c8; border: 1px solid #9b886569; border-radius: 6px 6px 0 0; background: #222923; font-size: 12px; }
.file-tabs button[aria-pressed="true"] { color: #282116; background: #c7b28d; border-color: #c7b28d; font-weight: 650; }
.file-tabs button span { color: inherit; opacity: .8; font-variant-numeric: tabular-nums; }
.confirmed { --stamp: #365642; }
.excluded { --stamp: #80362d; }
.pending { --stamp: #715020; }
.folder { padding: 12px; border: 1px solid #b69c75; border-radius: 0 6px 6px 6px; background: #c7b28d;
  box-shadow: inset 0 1px #eddbb8, 0 4px 0 #151a14aa; }
.empty { margin: 0; padding-block: 8px; font-size: 13px; color: #3e3022; }
.clue-papers { margin: 0; padding: 2px; list-style: none; display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(175px, 100%), 1fr)); gap: 8px; max-height: 290px; overflow: auto; }
.paper { color: #2b241c; background: linear-gradient(160deg, #f2e7cf, #e7d7b8); border: 1px solid #ac9876;
  border-radius: 2px; overflow-wrap: anywhere; box-shadow: 1px 3px 4px #38251638; }
button.paper { width: 100%; min-height: 64px; text-align: left; display: grid; align-content: start; gap: 5px; padding: 8px 10px; }
.paper[aria-pressed="true"] { outline: 2px solid var(--stamp); outline-offset: -3px; }
.paper small { display: flex; justify-content: space-between; color: #604d3c; font-size: 11px; font-variant-numeric: tabular-nums; }
.paper small b { padding-inline: 4px; color: var(--stamp); border: 1px solid currentColor; transform: rotate(-4deg); }
.paper span, .paper p { font-size: 13px; line-height: 1.55; }
.detail { margin-top: 12px; padding: 13px; }
.detail header { display: flex; justify-content: space-between; align-items: center; }
.detail header button { min-width: 44px; min-height: 44px; display: grid; place-items: center; }
.detail h3 { margin: 2px 0 8px; font-size: 16px; }
.detail footer { display: flex; flex-wrap: wrap; gap: 7px; }
.detail footer button { min-height: 44px; border: 1px solid #927a64; border-radius: 4px; padding: 5px 8px; margin-top: 8px; font-size: 12px; }
@media (max-width: 520px) {
  .clue-papers { grid-template-columns: 1fr; max-height: 245px; }
}
</style>
