<script setup lang="ts">
import { computed, ref } from "vue";
import type { CausalChain, TheorySubmission } from "../types/game";

/**
 * 本桌探索的公开快照。字段形状由 Codex 的 20261204-team-exploration 设计给定；
 * 共享类型落到 types/game 后，把这里的本地接口换成 import 即可。
 */
type ExplorationStatus = "playing" | "watching" | "concluded" | "solved" | "left";

interface ExplorationCounts {
  found: number;
  excluded: number;
  linked: number;
  hypotheses: number;
  revised: number;
  relays: number;
  organized: number;
}

interface ExplorationPerson {
  id: string;
  name: string;
  status: ExplorationStatus;
  counts: ExplorationCounts;
}

interface ExplorationItem {
  seq: number;
  author_id: string;
  name: string;
  text: string;
  verdict: string;
  facts: number;
}

interface ExplorationHypothesis extends TheorySubmission {
  revises?: number;
}

interface ExplorationRelay {
  source_seq: number;
  question_seq: number;
  from_name: string;
  to_name: string;
}

interface ExplorationSummary {
  round_id: string;
  title: string;
  closed: boolean;
  totals: ExplorationCounts;
  people: ExplorationPerson[];
  discoveries: ExplorationItem[];
  exclusions: ExplorationItem[];
  hypotheses: ExplorationHypothesis[];
  relays: ExplorationRelay[];
}

const props = defineProps<{
  summary: ExplorationSummary;
  chain?: CausalChain | null;
}>();

const METRICS = [
  { key: "found", label: "线索" },
  { key: "excluded", label: "排除" },
  { key: "linked", label: "连线" },
  { key: "hypotheses", label: "假设" },
  { key: "revised", label: "修正" },
  { key: "relays", label: "接力" },
  { key: "organized", label: "共编" },
] as const;

const STATUS_LABEL: Record<ExplorationStatus, string> = {
  playing: "还在桌上",
  watching: "旁观",
  concluded: "已结束推理",
  solved: "已解开",
  left: "已离开",
};

const metrics = computed(() =>
  METRICS.map((metric) => ({
    ...metric,
    value: Number(props.summary?.totals?.[metric.key] ?? 0),
  }))
);

const isClosed = computed(() => !!props.summary?.closed);
const isSolved = computed(() => (props.summary?.people ?? []).some((person) => person.status === "solved"));
const hasConcluded = computed(() => (props.summary?.people ?? []).some((person) => person.status === "concluded"));
const hypotheses = computed(() =>
  (props.summary?.hypotheses ?? []).filter((entry) => entry.public !== false)
);
const relays = computed(() => props.summary?.relays ?? []);
const discoveries = computed(() => props.summary?.discoveries ?? []);
const exclusions = computed(() => props.summary?.exclusions ?? []);

const chainLinks = computed(() => {
  const cards = new Map((props.chain?.cards ?? []).map((card) => [card.seq, card]));
  return (props.chain?.links ?? [])
    .filter((link) => cards.has(link.source) && cards.has(link.target))
    .map((link) => ({
      ...link,
      sourceText: cards.get(link.source)?.text ?? "",
      targetText: cards.get(link.target)?.text ?? "",
    }))
    .slice(0, 8);
});

const hasClosedContent = computed(
  () =>
    (props.summary?.people?.length ?? 0) > 0 ||
    discoveries.value.length > 0 ||
    exclusions.value.length > 0 ||
    hypotheses.value.length > 0 ||
    relays.value.length > 0 ||
    chainLinks.value.length > 0
);

const hasLiveDetails = computed(() => hypotheses.value.length > 0 || relays.value.length > 0);

function countOf(person: ExplorationPerson, key: (typeof METRICS)[number]["key"]): number {
  return Number(person.counts?.[key] ?? 0);
}

function hasCounts(person: ExplorationPerson): boolean {
  return METRICS.some((metric) => countOf(person, metric.key) > 0);
}

const copied = ref(false);
let copyTimer = 0;

function buildSummaryText(): string {
  const lines = [
    `《${props.summary.title || "这一局"}》· 本桌探索`,
    metrics.value.map((metric) => `${metric.label} ${metric.value}`).join(" · "),
    "",
    "桌上的座次：",
  ];
  for (const person of props.summary.people ?? []) {
    if (hasCounts(person)) {
      lines.push(
        `${person.name}（${STATUS_LABEL[person.status]}）· ` +
          metrics.value.map((metric) => `${metric.label} ${countOf(person, metric.key)}`).join(" · ")
      );
    } else {
      lines.push(`${person.name}（${STATUS_LABEL[person.status]}）· 在场`);
    }
  }
  if (hypotheses.value.length) {
    lines.push("", "公开假设：");
    for (const entry of hypotheses.value) {
      lines.push(
        `- ${entry.author_name} v${entry.version}` +
          `${entry.revises ? `（修正 ${entry.revises} 次）` : ""}：${entry.text || "（留白）"}`
      );
    }
  }
  if (relays.value.length) {
    lines.push("", "接力：");
    for (const relay of relays.value) {
      lines.push(`- ${relay.from_name} 的 #${relay.source_seq} 被 ${relay.to_name} 接成了 #${relay.question_seq}`);
    }
  }
  if (discoveries.value.length) {
    lines.push("", "确认：");
    for (const item of discoveries.value) lines.push(`- ${item.text}（${item.name}）`);
  }
  if (exclusions.value.length) {
    lines.push("", "排除：");
    for (const item of exclusions.value) lines.push(`- ${item.text}（${item.name}）`);
  }
  if (chainLinks.value.length) {
    lines.push("", "连线：");
    for (const link of chainLinks.value) {
      lines.push(`- ${link.sourceText || `#${link.source}`} → ${link.targetText || `#${link.target}`}：${link.reason}`);
    }
  }
  return lines.join("\n");
}

function fallbackCopy(text: string, done: () => void) {
  const area = document.createElement("textarea");
  area.value = text;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  try {
    document.execCommand("copy");
  } finally {
    area.remove();
  }
  done();
}

function copySummary() {
  const text = buildSummaryText();
  const done = () => {
    copied.value = true;
    window.clearTimeout(copyTimer);
    copyTimer = window.setTimeout(() => (copied.value = false), 2200);
  };
  if (navigator.clipboard?.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else {
    fallbackCopy(text, done);
  }
}
</script>

<template>
  <section class="exploration-review" :class="{ closed: isClosed }" aria-label="本桌探索">
    <header class="er-head">
      <div class="er-heading">
        <span class="er-kicker">{{ isClosed ? "TABLE REVIEW · 已收桌" : "TABLE LOG · 进行中" }}</span>
        <h2>本桌探索</h2>
        <p>{{ summary.title || "这一局" }}<span v-if="!isClosed"> · 记录会自己长出来</span></p>
      </div>
      <div class="er-head-actions">
        <button v-if="isClosed" type="button" class="er-copy" @click="copySummary">
          {{ copied ? "已复制" : "复制记录" }}
        </button>
        <span class="er-state" :class="isClosed ? 'closed' : 'live'">
          <i aria-hidden="true"></i>{{ isClosed ? "收桌复盘" : "实时" }}
        </span>
      </div>
    </header>

    <ul class="er-metrics" aria-label="本桌探索维度">
      <li v-for="metric in metrics" :key="metric.key" :class="{ zero: metric.value === 0 }">
        <b>{{ metric.value }}</b>
        <span>{{ metric.label }}</span>
      </li>
    </ul>

    <template v-if="!isClosed">
      <p class="er-live-note">
        线索、假设和接力会实时记在这里。没有唯一终点，收桌后再展开完整复盘。
      </p>

      <details v-if="hasLiveDetails" class="er-fold">
        <summary>看看桌上的公开假设和接力</summary>
        <ul v-if="hypotheses.length" class="er-hypotheses">
          <li v-for="entry in hypotheses" :key="`${entry.author_id}-${entry.version}`">
            <div class="er-hyp-head">
              <b>{{ entry.author_name }}</b>
              <span class="er-ver">v{{ entry.version }}</span>
              <span v-if="entry.revises" class="er-revise">修正 {{ entry.revises }} 次</span>
            </div>
            <p>{{ entry.text || "（留白）" }}</p>
          </li>
        </ul>
        <ul v-if="relays.length" class="er-relays">
          <li v-for="(relay, index) in relays" :key="`${relay.source_seq}-${relay.question_seq}-${index}`">
            <b>{{ relay.from_name }}</b> 的 <span>#{{ relay.source_seq }}</span>
            被 <b>{{ relay.to_name }}</b> 接成了 <span>#{{ relay.question_seq }}</span>
          </li>
        </ul>
      </details>
    </template>

    <template v-else>
      <p v-if="!isSolved" class="er-live-note">
        {{ hasConcluded ? "有人先结束了推理，桌上的记录照常留下。" : "这局没有唯一终点，桌上的这些也值得留下。" }}
      </p>
      <p v-else class="er-live-note">这一桌把故事讲圆了；下面仍然是按座次留下的记录。</p>

      <section class="er-section">
        <header class="er-section-head">
          <h3>桌上的座次</h3>
          <span>按座次，不按贡献排序</span>
        </header>
        <div class="er-person-labels" aria-hidden="true">
          <span>玩家</span>
          <span v-for="metric in metrics" :key="`label-${metric.key}`">{{ metric.label }}</span>
        </div>
        <ul v-if="summary.people.length" class="er-people">
          <li v-for="person in summary.people" :key="person.id">
            <div class="er-person-main">
              <b>{{ person.name }}</b>
              <span class="er-status" :class="person.status">{{ STATUS_LABEL[person.status] }}</span>
            </div>
            <dl v-if="hasCounts(person)" class="er-counts">
              <div v-for="metric in metrics" :key="`${person.id}-${metric.key}`">
                <dt>{{ metric.label }}</dt>
                <dd :class="{ zero: countOf(person, metric.key) === 0 }">{{ countOf(person, metric.key) }}</dd>
              </div>
            </dl>
            <p v-else class="er-quiet">在场，听完了这一桌的故事。</p>
          </li>
        </ul>
        <p v-else class="er-empty">这一局没有留下座次记录。</p>
      </section>

      <section class="er-section">
        <header class="er-section-head">
          <h3>桌上的假设</h3>
          <span>只显示公开版本</span>
        </header>
        <ul v-if="hypotheses.length" class="er-hypotheses">
          <li v-for="entry in hypotheses" :key="`${entry.author_id}-${entry.version}`">
            <div class="er-hyp-head">
              <b>{{ entry.author_name }}</b>
              <span class="er-ver">v{{ entry.version }}</span>
              <span v-if="entry.revises" class="er-revise">修正 {{ entry.revises }} 次</span>
            </div>
            <p>{{ entry.text || "（留白）" }}</p>
          </li>
        </ul>
        <p v-else class="er-empty">这一局没有公开的假设。</p>
      </section>

      <section v-if="relays.length" class="er-section">
        <header class="er-section-head">
          <h3>接力</h3>
          <span>谁把谁的线索接了下去</span>
        </header>
        <ul class="er-relays">
          <li v-for="(relay, index) in relays" :key="`${relay.source_seq}-${relay.question_seq}-${index}`">
            <b>{{ relay.from_name }}</b> 的 <span>#{{ relay.source_seq }}</span>
            被 <b>{{ relay.to_name }}</b> 接成了 <span>#{{ relay.question_seq }}</span>
          </li>
        </ul>
      </section>

      <section v-if="discoveries.length || exclusions.length" class="er-section">
        <header class="er-section-head">
          <h3>线索与排除</h3>
          <span>公开确认 / 公开排除</span>
        </header>
        <div class="er-columns">
          <div class="er-column">
            <h4>确认</h4>
            <ul v-if="discoveries.length" class="er-items">
              <li v-for="item in discoveries" :key="`found-${item.seq}`">
                <p>{{ item.text }}</p>
                <small>
                  {{ item.name }} · {{ item.verdict }}
                  <template v-if="item.facts"> · {{ item.facts }} 条事实</template>
                </small>
              </li>
            </ul>
            <p v-else class="er-empty tiny">还没有确认的线索。</p>
          </div>
          <div class="er-column">
            <h4>排除</h4>
            <ul v-if="exclusions.length" class="er-items">
              <li v-for="item in exclusions" :key="`excluded-${item.seq}`">
                <p>{{ item.text }}</p>
                <small>{{ item.name }} · {{ item.verdict }}</small>
              </li>
            </ul>
            <p v-else class="er-empty tiny">还没有排除的方向。</p>
          </div>
        </div>
      </section>

      <section v-if="chainLinks.length" class="er-section">
        <header class="er-section-head">
          <h3>桌上的连线</h3>
          <span>只显示有效关联</span>
        </header>
        <ul class="er-links">
          <li v-for="link in chainLinks" :key="`${link.source}-${link.target}`">
            <div class="er-link-flow">
              <span>{{ link.sourceText || `#${link.source}` }}</span>
              <i aria-hidden="true">→</i>
              <span>{{ link.targetText || `#${link.target}` }}</span>
            </div>
            <p v-if="link.reason">{{ link.reason }}</p>
          </li>
        </ul>
      </section>

      <p v-if="!hasClosedContent" class="er-empty">
        这一局没有留下可回顾的公开内容；桌上的时间也算数。
      </p>
    </template>
  </section>
</template>

<style scoped>
.exploration-review {
  position: relative;
  display: grid;
  gap: 14px;
  padding: 16px 18px 18px;
  overflow: hidden;
  color: var(--text);
  background:
    radial-gradient(ellipse at 88% 0%, rgba(217, 162, 108, 0.08), transparent 48%),
    linear-gradient(165deg, rgba(24, 20, 17, 0.9), rgba(11, 10, 9, 0.94));
  border: 1px solid rgba(197, 181, 154, 0.17);
  border-radius: 14px;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.exploration-review.closed {
  background:
    radial-gradient(ellipse at 88% 0%, rgba(217, 162, 108, 0.11), transparent 48%),
    linear-gradient(165deg, rgba(28, 23, 19, 0.92), rgba(12, 10, 9, 0.95));
}

.exploration-review::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(217, 162, 108, 0.5), transparent);
  pointer-events: none;
}

.er-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.er-head-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  flex: none;
}

.er-copy {
  padding: 4px 9px;
  color: var(--text-mute);
  font-size: 10px;
  letter-spacing: 0.06em;
  background: transparent;
  border: 1px solid rgba(197, 181, 154, 0.18);
  border-radius: 999px;
}

.er-copy:hover {
  color: var(--c-paper);
  border-color: rgba(197, 181, 154, 0.34);
}

.er-heading h2 {
  margin: 3px 0 4px;
  color: #ece2d2;
  font-family: var(--font-display);
  font-size: 21px;
  font-weight: 500;
  letter-spacing: 0.14em;
}

.er-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.22em;
}

.er-heading p {
  margin: 0;
  color: var(--text-mute);
  font-size: 11.5px;
}

.er-heading p span {
  color: var(--text-dim);
}

.er-state {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  flex: none;
  padding: 4px 9px;
  color: var(--c-paper);
  font-size: 10px;
  letter-spacing: 0.08em;
  border: 1px solid rgba(197, 181, 154, 0.2);
  border-radius: 999px;
}

.er-state i {
  width: 5px;
  height: 5px;
  background: #d7a0a0;
  border-radius: 50%;
  box-shadow: 0 0 6px rgba(215, 160, 160, 0.7);
}

.er-state.closed i {
  background: var(--c-amber);
  box-shadow: 0 0 6px rgba(217, 162, 108, 0.6);
}

.er-metrics {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  margin: 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid rgba(197, 181, 154, 0.1);
  border-bottom: 1px solid rgba(197, 181, 154, 0.1);
}

.er-metrics li {
  display: grid;
  gap: 2px;
  padding: 9px 8px 8px;
  border-left: 1px solid rgba(197, 181, 154, 0.08);
}

.er-metrics li:first-child {
  border-left: 0;
}

.er-metrics b {
  color: var(--c-amber);
  font-family: var(--font-display);
  font-size: 18px;
  font-weight: 500;
  line-height: 1;
}

.er-metrics span {
  color: var(--text-mute);
  font-size: 9.5px;
  letter-spacing: 0.04em;
}

.er-metrics li.zero b {
  color: var(--text-mute);
  opacity: 0.55;
}

.er-live-note {
  margin: 0;
  color: var(--text-dim);
  font-size: 11.5px;
  line-height: 1.7;
}

.er-fold {
  border-top: 1px solid rgba(197, 181, 154, 0.1);
  padding-top: 8px;
}

.er-fold summary {
  color: var(--c-paper);
  font-size: 11.5px;
  cursor: pointer;
}

.er-fold summary::marker {
  color: var(--c-wine-lit);
}

.er-section {
  display: grid;
  gap: 8px;
  padding-top: 12px;
  border-top: 1px solid rgba(197, 181, 154, 0.1);
}

.er-section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}

.er-section-head h3 {
  margin: 0;
  color: #ded5c5;
  font-family: var(--font-display);
  font-size: 13.5px;
  font-weight: 500;
  letter-spacing: 0.08em;
}

.er-section-head span {
  color: var(--text-mute);
  font-size: 9.5px;
}

.er-person-labels,
.er-people li {
  display: grid;
  grid-template-columns: minmax(126px, 1.15fr) repeat(7, minmax(30px, 0.7fr));
  gap: 6px;
  align-items: center;
}

.er-person-labels {
  padding: 0 6px 4px;
  color: var(--text-mute);
  font-size: 9px;
  text-align: center;
}

.er-person-labels span:first-child {
  text-align: left;
}

.er-people {
  display: grid;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.er-people li {
  padding: 7px 6px;
  background: rgba(197, 181, 154, 0.025);
  border: 1px solid transparent;
  border-radius: 6px;
}

.er-people li:hover {
  border-color: rgba(197, 181, 154, 0.1);
}

.er-person-main {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 6px;
  align-items: center;
  min-width: 0;
}

.er-person-main b {
  overflow: hidden;
  color: #e3d9ca;
  font-size: 11.5px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.er-status {
  padding: 1px 5px;
  color: var(--text-mute);
  font-size: 8.5px;
  border: 1px solid rgba(197, 181, 154, 0.16);
  border-radius: 3px;
}

.er-status.solved {
  color: #9ed4b3;
  border-color: rgba(78, 155, 107, 0.4);
}

.er-status.concluded {
  color: #d7a0a0;
  border-color: rgba(166, 42, 47, 0.36);
}

.er-status.watching {
  color: var(--c-amber);
  border-color: rgba(217, 162, 108, 0.3);
}

.er-counts {
  display: grid;
  grid-column: 2 / -1;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 4px;
  margin: 0;
}

.er-counts div {
  display: grid;
  gap: 1px;
  justify-items: center;
}

.er-counts dt {
  display: none;
  color: var(--text-mute);
  font-size: 8.5px;
}

.er-counts dd {
  margin: 0;
  color: var(--c-paper);
  font-family: var(--font-mono);
  font-size: 10.5px;
}

.er-counts dd.zero {
  color: var(--text-mute);
  opacity: 0.45;
}

.er-quiet {
  grid-column: 2 / -1;
  margin: 0;
  color: var(--text-mute);
  font-family: var(--font-display);
  font-size: 10.5px;
  font-style: italic;
  letter-spacing: 0.04em;
}

.er-hypotheses {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 18rem;
  overflow: auto;
}

.er-hypotheses li {
  padding: 9px 10px;
  background: rgba(197, 181, 154, 0.035);
  border: 1px solid rgba(197, 181, 154, 0.1);
  border-radius: 5px;
}

.er-hyp-head {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  align-items: center;
  color: var(--text-mute);
  font-size: 10px;
}

.er-hyp-head b {
  color: var(--c-paper);
  font-size: 11px;
  font-weight: 500;
}

.er-ver {
  padding: 0 4px;
  color: var(--c-amber);
  font-family: var(--font-mono);
  font-size: 8.5px;
  border: 1px solid rgba(217, 162, 108, 0.24);
  border-radius: 2px;
}

.er-revise {
  color: #d7a0a0;
  font-size: 9px;
}

.er-hypotheses p {
  margin: 5px 0 0;
  color: #ded7c8;
  font-size: 12px;
  line-height: 1.7;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.er-relays {
  display: grid;
  gap: 5px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.er-relays li {
  color: var(--text-dim);
  font-size: 11px;
  line-height: 1.6;
}

.er-relays b {
  color: var(--c-paper);
  font-weight: 500;
}

.er-relays span {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 9.5px;
}

.er-columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px;
}

.er-column h4 {
  margin: 0 0 6px;
  color: var(--c-paper);
  font-family: var(--font-body);
  font-size: 10.5px;
  font-weight: 500;
  letter-spacing: 0.08em;
}

.er-items {
  display: grid;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.er-items li {
  padding-left: 8px;
  border-left: 1px solid rgba(197, 181, 154, 0.18);
}

.er-items p {
  margin: 0;
  color: #ded7c8;
  font-size: 11.5px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.er-items small {
  display: block;
  margin-top: 2px;
  color: var(--text-mute);
  font-size: 9.5px;
}

.er-links {
  display: grid;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.er-links li {
  padding: 7px 9px;
  background: rgba(122, 22, 26, 0.08);
  border-left: 2px solid rgba(166, 42, 47, 0.45);
}

.er-link-flow {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  color: #ded7c8;
  font-size: 11px;
}

.er-link-flow i {
  color: var(--c-wine-lit);
  font-style: normal;
}

.er-links p {
  margin: 3px 0 0;
  color: var(--text-mute);
  font-size: 10px;
  line-height: 1.6;
}

.er-empty {
  margin: 0;
  padding: 12px 8px;
  color: var(--text-mute);
  font-size: 11px;
  text-align: center;
  border: 1px dashed rgba(197, 181, 154, 0.13);
  border-radius: 4px;
}

.er-empty.tiny {
  padding: 8px;
  font-size: 10px;
  text-align: left;
  border: 0;
}

@media (max-width: 760px) {
  .exploration-review {
    padding: 14px;
  }

  .er-metrics {
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }

  .er-metrics li:nth-child(5) {
    border-left: 0;
  }

  .er-person-labels {
    display: none;
  }

  .er-people li {
    grid-template-columns: minmax(0, 1fr);
    gap: 7px;
  }

  .er-counts {
    grid-column: 1 / -1;
    grid-template-columns: repeat(4, minmax(0, 1fr));
  }

  .er-quiet {
    grid-column: 1 / -1;
  }

  .er-counts dt {
    display: block;
  }

  .er-counts div {
    justify-items: start;
  }

  .er-columns {
    grid-template-columns: minmax(0, 1fr);
  }

  .er-hypotheses {
    max-height: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .exploration-review * {
    transition: none !important;
    animation: none !important;
  }
}
</style>
