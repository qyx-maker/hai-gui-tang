<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { causalStages, type CausalChain, type CausalEdit, type CausalStage } from "../types/game";
import PuzzleCover from "./PuzzleCover.vue";

const props = defineProps<{ chain: CausalChain; editable?: boolean; review?: boolean; tone?: string; card?: { id: string; title?: string; cover_url?: string | null } | null }>();
const emit = defineEmits<{ edit: [operation: CausalEdit]; clues: [] }>();

const showSubmission = ref(!!props.review);
const useSubmission = computed(() => showSubmission.value && !!props.chain.submission);
const version = computed(() => useSubmission.value ? props.chain.submission! : props.chain);
const editing = computed(() => props.editable && !useSubmission.value);
const lanes = computed(() => causalStages.map(stage => ({
  ...stage, cards: version.value.cards.filter(card => card.stage === stage.key),
})));
const unsorted = computed(() => version.value.cards.filter(card => !card.stage));
const cardsById = computed(() => new Map(version.value.cards.map(card => [card.seq, card])));
const selectedId = ref<number>();
const selected = computed(() => cardsById.value.get(selectedId.value ?? -1));
const sourceId = ref<number>();
const targetId = ref<number>();
const reason = ref("");
const workspace = ref<HTMLElement>();
const canvas = ref<HTMLCanvasElement>();
const relationForm = ref<HTMLElement>();
const inspector = ref<HTMLElement>();
let observer: ResizeObserver | undefined;

watch(() => props.review, reviewing => { if (reviewing) showSubmission.value = true; });
const targets = computed(() => {
  const origin = cardsById.value.get(sourceId.value ?? -1);
  const index = causalStages.findIndex(stage => stage.key === origin?.stage);
  if (index < 0 || index === causalStages.length - 1) return new Set<number>();
  const taken = new Set(version.value.links.filter(link => link.source === sourceId.value).map(link => link.target));
  return new Set(version.value.cards.filter(card =>
    card.valid && card.stage === causalStages[index + 1].key && !taken.has(card.seq)).map(card => card.seq));
});

watch([version, editing], () => {
  if (!editing.value || !cardsById.value.get(sourceId.value ?? -1)?.valid ||
    (targetId.value != null && !targets.value.has(targetId.value))) cancelRelation();
});

function startRelation(seq: number) {
  sourceId.value = seq;
  nextTick(() => workspace.value?.querySelector(".destination")?.scrollIntoView({ block: "nearest" }));
}

function choose(seq: number) {
  if (sourceId.value != null && targets.value.has(seq)) {
    targetId.value = seq;
    nextTick(() => relationForm.value?.querySelector("input")?.focus());
  } else {
    selectedId.value = seq;
    nextTick(() => {
      if ((workspace.value?.clientWidth ?? 0) < 540) inspector.value?.scrollIntoView({ block: "nearest" });
    });
  }
}

function cancelRelation() {
  sourceId.value = undefined;
  targetId.value = undefined;
  reason.value = "";
}

function setStage(seq: number, event: Event) {
  const control = event.target as HTMLSelectElement;
  const stage = (control.value || null) as CausalStage | null;
  control.value = cardsById.value.get(seq)?.stage ?? "";
  emit("edit", { action: "stage", seq, stage });
}

function connect() {
  if (sourceId.value == null || targetId.value == null || !targets.value.has(targetId.value) || !reason.value.trim()) return;
  emit("edit", { action: "link", source: sourceId.value, target: targetId.value, reason: reason.value });
}

function drawLinks() {
  const board = workspace.value;
  const layer = canvas.value;
  if (!board || !layer) return;
  const bounds = board.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  layer.width = Math.ceil(bounds.width * ratio);
  layer.height = Math.ceil(bounds.height * ratio);
  const ctx = layer.getContext("2d");
  if (!ctx) return;
  ctx.scale(ratio, ratio);
  ctx.lineWidth = 2;
  const tiles = new Map(Array.from(board.querySelectorAll<HTMLElement>("[data-evidence]"), tile => [
    Number(tile.dataset.evidence), tile.getBoundingClientRect(),
  ]));
  for (const link of version.value.links) {
    const left = tiles.get(link.source);
    const right = tiles.get(link.target);
    if (!left || !right) continue;
    const across = right.left >= left.right;
    const x = (across ? left.right : left.left + left.width / 2) - bounds.left;
    const y = (across ? left.top + left.height / 2 : left.bottom) - bounds.top;
    const endX = (across ? right.left : right.left + right.width / 2) - bounds.left;
    const endY = (across ? right.top + right.height / 2 : right.top) - bounds.top;
    ctx.strokeStyle = cardsById.value.get(link.source)?.valid && cardsById.value.get(link.target)?.valid
      ? "#b24b3e" : "#766b5a";
    ctx.beginPath();
    ctx.moveTo(x, y);
    if (across) {
      const middle = (x + endX) / 2;
      ctx.bezierCurveTo(middle, y, middle, endY, endX, endY);
    } else {
      const middle = (y + endY) / 2;
      ctx.bezierCurveTo(x, middle, endX, middle, endX, endY);
    }
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(endX - (across ? 7 : 4), endY - (across ? 4 : 7));
    ctx.lineTo(endX, endY);
    ctx.lineTo(endX + (across ? -7 : 4), endY + (across ? 4 : -7));
    ctx.stroke();
  }
}

onMounted(() => {
  if (!workspace.value) return;
  observer = new ResizeObserver(drawLinks);
  observer.observe(workspace.value);
  drawLinks();
});
onBeforeUnmount(() => observer?.disconnect());
watch(version, drawLinks, { flush: "post" });
</script>

<template>
  <section class="causal" :aria-label="review ? '因果链回顾' : '协作因果链'">
    <header class="case-header">
      <div v-if="card" class="case-photo"><PuzzleCover :card="card" /></div>
      <div class="case-summary">
        <h3>{{ chain.title }} · {{ review ? "因果链回顾" : "因果链" }}</h3>
        <p v-if="review && !chain.submission">本局未提交，以下是收桌时的协作稿。</p>
        <p v-else-if="useSubmission">由 {{ chain.submission?.by.name }} 提交 · 结构校验通过</p>
        <p v-else-if="chain.submission">
          {{ chain.revision === chain.submission.revision ? "当前版本已提交。" : "协作稿有新改动，可重新提交。" }}
        </p>
        <p v-else>把公开证据排列成事件经过，给每条连线写下推理依据。</p>
      </div>
      <div class="submit">
        <button v-if="chain.submission" type="button" class="btn" :aria-pressed="useSubmission"
          @click="showSubmission = !showSubmission">{{ useSubmission ? "查看协作稿" : "查看已提交版本" }}</button>
        <button v-if="editing && version.cards.length && chain.submission?.revision !== chain.revision"
          type="button" class="btn primary" @click="emit('edit', { action: 'submit' })">提交因果链</button>
      </div>
    </header>

    <div v-if="!version.cards.length" class="chain-empty">
      <p>还没有证据卡。</p>
      <button v-if="editable" type="button" class="btn" @click="emit('clues')">从已确认线索收录证据</button>
    </div>

    <div v-if="unsorted.length" class="unsorted">
      <h4>待归类</h4>
      <button v-for="card in unsorted" :key="card.seq" type="button" class="btn"
        :aria-pressed="selectedId === card.seq" @click="choose(card.seq)">#{{ card.seq }} {{ card.text }}</button>
    </div>

    <section class="layout" :class="{ awaiting: unsorted.length === version.cards.length }" ref="workspace" aria-label="证据阶段">
      <canvas ref="canvas" class="threads" aria-hidden="true"></canvas>
      <div v-for="lane in lanes" :key="lane.key" class="lane">
        <h4>{{ lane.name }}</h4>
        <p v-if="!lane.cards.length" class="lane-empty">暂无证据</p>
        <button v-for="card in lane.cards" :key="card.seq" class="evidence" type="button"
          :data-evidence="card.seq" :data-stage="lane.key" :class="{ destination: targets.has(card.seq), invalid: !card.valid }"
          :aria-pressed="selectedId === card.seq || sourceId === card.seq" @click="choose(card.seq)">
          <span class="evidence-number" aria-hidden="true">#{{ card.seq }}</span>
          <span class="tile-text">{{ card.text }}</span>
          <small>{{ card.valid ? card.verdict : "线索已改判" }} · {{ card.finder.name }}</small>
        </button>
      </div>
    </section>



    <form v-if="sourceId != null" ref="relationForm" class="inspector" @submit.prevent="connect">
      <h4>从证据 #{{ sourceId }} 连线</h4>
      <p v-if="targetId == null">{{ targets.size ? "点选下一阶段高亮的证据卡。" : "下一阶段暂无可连接的证据。请先归类证据卡。" }}</p>
      <label v-else>证据 #{{ targetId }} 的关联依据
        <input v-model="reason" maxlength="140" placeholder="说明前一条证据怎样导致后一条" required />
      </label>
      <div class="chain-controls">
        <button v-if="targetId != null" class="btn primary" :disabled="!reason.trim() || !targets.has(targetId)">保存连线</button>
        <button type="button" class="btn" @click="cancelRelation">取消连线</button>
      </div>
    </form>

    <section v-else-if="selected" ref="inspector" class="inspector" aria-label="证据详情">
      <h4>#{{ selected.seq }} {{ selected.text }}</h4>
      <p>{{ selected.verdict }} · {{ selected.finder.name }}发现 · {{ selected.added_by.name }}收录</p>
      <p v-if="!selected.valid">原线索已改判，请移除此证据再提交。</p>
      <div v-if="editing" class="chain-controls">
        <label v-if="selected.valid">分类
          <select :value="selected.stage ?? ''" @change="setStage(selected.seq, $event)">
            <option value="">待归类</option>
            <option v-for="stage in causalStages" :key="stage.key" :value="stage.key">{{ stage.name }}</option>
          </select>
        </label>
        <button v-if="selected.valid && selected.stage && selected.stage !== 'outcome'" type="button" class="btn"
          @click="startRelation(selected.seq)">从此证据连线</button>
        <button type="button" class="btn remove" @click="emit('edit', { action: 'remove', seq: selected.seq })">移除证据及其连线</button>
      </div>
    </section>

    <section v-if="version.links.length" class="relations">
      <h4>连线依据</h4>
      <ol>
        <li v-for="link in version.links" :key="`${link.source}-${link.target}`">
          <div>
            <button type="button" @click="choose(link.source)">#{{ link.source }}</button>
            <span aria-label="指向"> → </span>
            <button type="button" @click="choose(link.target)">#{{ link.target }}</button>
            <small> {{ link.by.name }}</small>
          </div>
          <p>{{ link.reason }}</p>
          <button v-if="editing" type="button" class="remove"
            @click="emit('edit', { action: 'unlink', source: link.source, target: link.target })">移除连线</button>
        </li>
      </ol>
    </section>

    <section v-if="version.contributions.length" class="contributions">
      <h4>{{ useSubmission ? "提交版本贡献" : "协作稿贡献" }}</h4>
      <ul>
        <li v-for="person in version.contributions" :key="person.id">
          <strong>{{ person.name }}</strong>
          <span v-if="person.found">发现 {{ person.found }}</span><span v-if="person.added">收录 {{ person.added }}</span>
          <span v-if="person.organized">归类 {{ person.organized }}</span><span v-if="person.linked">连线 {{ person.linked }}</span>
        </li>
      </ul>
    </section>

    <p v-if="editing && version.cards.length" class="chain-note">通关仍使用本局的交答入口。</p>
  </section>
</template>

<style scoped>
.causal { container-type: inline-size; min-width: 0; color: var(--text); }
.case-header { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; border-bottom: 1px solid var(--line); padding-bottom: 12px; }
.case-summary { flex: 1 1 150px; }
.case-photo { width: 62px; height: 48px; border: 3px solid #d1be9a; border-bottom-width: 7px; transform: rotate(-3deg); }
.case-header h3 { font-size: 17px; }
.case-header p, .chain-note, .lane-empty, .relations small, .inspector p { font-size: 12px; color: var(--text-dim); }
.chain-empty { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; margin-top: 12px; }
.layout { position: relative; display: grid; gap: 24px; padding: 13px 0; }
.layout.awaiting { gap: 8px; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.threads { position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 1; }
.lane { min-width: 0; display: grid; align-content: start; gap: 8px; padding: 0 8px 8px; background: #19231bc9; border-top: 2px solid #8e785a; border-radius: 2px; }
.lane h4 { font-size: 14px; color: #e4c9a3; padding-top: 6px; }
.evidence { z-index: 2; position: relative; display: grid; min-width: 0; text-align: left; gap: 6px; padding: 8px; border: 1px solid #cdb692; background: #e6d6b7; color: #302217; border-radius: 3px; }
.evidence[aria-pressed="true"], .evidence.destination { outline: 2px solid #e3a75f; outline-offset: 2px; }
.evidence.invalid { background: #c0b6a3; }
.evidence-number { color: #654d37; padding: 3px 16px 2px 0; font: 11px var(--font-mono); border-bottom: 1px solid #a58f6c66; }
.evidence::before { content: ""; position: absolute; top: 7px; right: 7px; width: 7px; height: 7px; border-radius: 50%;
  background: radial-gradient(circle at 30% 25%, #df8a76, #844238 65%); box-shadow: 1px 2px 2px #3f231a8c; }
.tile-text, .evidence small { overflow-wrap: anywhere; }
.tile-text { font-size: 13px; line-height: 1.45; }
.evidence small { color: #624831; font-size: 11px; }
.unsorted, .inspector, .relations, .contributions, .chain-note { padding: 12px 0; border-top: 1px solid var(--line); }
.unsorted .btn { max-width: 100%; white-space: normal; text-align: left; }
.unsorted .btn, .inspector label { margin-block: 5px; }
.inspector h4, .relations p { overflow-wrap: anywhere; }
.inspector label { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.inspector input, .inspector select { background: #151914; border: 1px solid var(--line-strong); border-radius: 4px; padding: 6px 8px; }
.inspector input { width: min(100%, 360px); }
.chain-controls, .submit, .contributions li { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.relations li { margin-top: 8px; padding-left: 8px; border-left: 2px solid #a34b40; }
.relations li button { color: #efc594; text-decoration: underline; }
.remove { color: #f0b4a7; }
.contributions li span { font-size: 12px; color: var(--text-dim); }
@container (min-width: 540px) {
  .layout, .layout.awaiting { grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 18px; }
}
</style>
