<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import Icon from "./Icon.vue";
import type { AnswerFit, TheorySubmission } from "../types/game";

const props = defineProps<{
  fit: AnswerFit;
  theories?: TheorySubmission[];
  roundId?: string;
  online?: boolean;
}>();

const emit = defineEmits<{
  analyze: [version: number | null];
}>();

interface FitOption {
  version: number | null;
  title: string;
  meta: string;
  text: string;
}

const selected = ref<number | null>(null);
const sending = ref(false);
const stale = ref(false);
let receiptTimer: number | undefined;

const sameRound = computed(() => !props.roundId || props.fit.round_id === props.roundId);
const availableTheories = computed(() =>
  (props.theories ?? []).filter((entry) => {
    const extra = entry as TheorySubmission & { folded?: boolean; hidden?: boolean };
    return !extra.folded && !extra.hidden && (!props.roundId || entry.round_id === props.roundId);
  })
);
const foldedCount = computed(() => (props.theories ?? []).length - availableTheories.value.length);

const options = computed<FitOption[]>(() => {
  const list: FitOption[] = [];
  if (props.fit.has_guess) {
    list.push({
      version: null,
      title: "我的正式交答",
      meta: "最近一次提交的完整答案",
      text: "",
    });
  }
  for (const entry of [...availableTheories.value].sort((a, b) => b.version - a.version)) {
    list.push({
      version: entry.version,
      title: `第 ${entry.version} 版想法`,
      meta: `${entry.public ? "公开过" : "只给自己"}${entry.revises ? ` · 修订自第 ${entry.revises} 版` : ""}`,
      text: entry.text || "（留白）",
    });
  }
  return list;
});

const result = computed(() => props.fit.result);
const criterionLabels = {
  matched: "命中",
  partial: "部分命中",
  missing: "缺少这一环",
  contradicted: "与汤底矛盾",
};
const isComplete = computed(() => result.value?.status === "complete");
const isUnavailable = computed(() => result.value?.status === "unavailable");
const isPending = computed(() => sending.value || (!!result.value && !isComplete.value && !isUnavailable.value));
const canChoose = computed(() => props.fit.can_request && (!result.value || isUnavailable.value));
const percent = computed(() => {
  const value = result.value?.percent;
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  return Math.max(0, Math.min(100, Math.round(value)));
});
const resultVersion = computed(() => result.value?.version ?? null);
const resultVersionLabel = computed(() => {
  if (resultVersion.value === null) return "我的正式交答";
  return `第 ${resultVersion.value} 版想法`;
});
const canAnalyze = computed(
  () =>
    sameRound.value &&
    props.fit.can_request &&
    props.online !== false &&
    canChoose.value &&
    options.value.length > 0 &&
    !isPending.value
);
const emptyText = computed(() => {
  if (foldedCount.value > 0) return "掀桌收起的想法不参与分析。";
  return "本局没有可分析的正式交答或想法。";
});

watch(
  () => options.value,
  () => {
    if (!canChoose.value) return;
    const exists = options.value.some((option) => option.version === selected.value);
    if (!exists) {
      selected.value = props.fit.has_guess ? null : options.value[0]?.version ?? null;
    }
  },
  { immediate: true, deep: true }
);

watch(
  () => props.fit.result,
  () => {
    window.clearTimeout(receiptTimer);
    sending.value = false;
    stale.value = false;
  },
  { deep: true }
);
onUnmounted(() => window.clearTimeout(receiptTimer));

function select(option: FitOption) {
  if (!canChoose.value) return;
  selected.value = option.version;
  stale.value = false;
}

function analyze() {
  if (!canAnalyze.value || sending.value) return;
  sending.value = true;
  stale.value = false;
  emit("analyze", selected.value);
  receiptTimer = window.setTimeout(() => {
    if (!sending.value) return;
    sending.value = false;
    stale.value = true;
  }, 8000);
}
</script>

<template>
  <section class="answer-fit" aria-label="个人贴合度">
    <header class="af-head">
      <div class="af-heading">
        <span class="af-kicker">PERSONAL REVIEW · 仅你可见</span>
        <h2>贴合度</h2>
        <p>这段推理离真相有多远</p>
      </div>
      <span class="af-lock"><Icon name="lock" :size="11" /> 私密</span>
    </header>

    <p v-if="!sameRound" class="af-state">这一局已经切换，等下一局再评。</p>

    <template v-else>
      <div v-if="isComplete" class="af-result">
        <div class="af-ring" :class="{ empty: percent === null }" :style="{ '--pct': percent ?? 0 }">
          <span>{{ percent === null ? "—" : `${percent}%` }}</span>
        </div>
        <div class="af-result-body">
          <h3>{{ resultVersionLabel }}</h3>
          <p>按事件和因果含义评分，只用于个人复盘，不进颁奖。</p>
        </div>
      </div>
      <ul v-if="isComplete && result?.criteria?.length" class="af-breakdown" aria-label="语义贴合度明细">
        <li v-for="criterion in result.criteria" :key="criterion.id">
          <strong>{{ criterionLabels[criterion.status] }}</strong>
          <b>{{ criterion.fact }}</b>
          <p>{{ criterion.reason }}</p>
        </li>
      </ul>

      <div v-if="isPending" class="af-pending" role="status">
        <span class="af-pulse" aria-hidden="true"></span>
        <div>
          <b>AI 正在看这段推理…</b>
          <p>结果只会给你看。</p>
        </div>
      </div>

      <div v-else-if="!isComplete" class="af-body">
        <p v-if="isUnavailable" class="af-warn">
          这次没评出来。<template v-if="fit.can_request">可以换一段再试一次。</template>
        </p>
        <p v-else-if="!fit.can_request" class="af-warn">本局现在不能分析。<template v-if="foldedCount">掀桌收起的卡先放下了。</template></p>

        <template v-if="canChoose">
          <div v-if="options.length" class="af-options" role="radiogroup" aria-label="选择要分析的推理">
            <button
              v-for="option in options"
              :key="option.version ?? 'guess'"
              type="button"
              class="af-option"
              :class="{ on: selected === option.version }"
              :aria-checked="selected === option.version"
              role="radio"
              @click="select(option)"
            >
              <span class="af-radio" aria-hidden="true"></span>
              <span class="af-option-body">
                <span class="af-option-head"><b>{{ option.title }}</b><small>{{ option.meta }}</small></span>
                <span v-if="option.text" class="af-text">{{ option.text }}</span>
              </span>
            </button>
          </div>
          <p v-else class="af-empty">{{ emptyText }}</p>

          <div v-if="options.length" class="af-actions">
            <button type="button" class="af-analyze" :disabled="!canAnalyze" @click="analyze">
              {{ sending ? "正在送出…" : "AI 分析贴合度" }}
            </button>
            <p class="af-disclosure">选中的内容会交给 AI 评估，仅你可见。</p>
            <p v-if="stale" class="af-warn">没收到回执，内容还在，可以再试一次。</p>
          </div>
        </template>

        <p v-else-if="isUnavailable" class="af-state">本局不能再试了，下一局再来。</p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.af-breakdown { display: grid; gap: 8px; list-style: none; margin: 12px 0 0; padding: 0; }
.af-breakdown li { padding: 8px 10px; border-inline-start: 2px solid #9d784e; overflow-wrap: anywhere; }
.af-breakdown strong { display: block; color: #e3b780; font-size: 12px; }
.af-breakdown b { font-size: 14px; }
.af-breakdown p { margin: 4px 0 0; font-size: 13px; opacity: .82; }
.answer-fit {
  --af-accent: var(--c-amber);
  position: relative;
  display: grid;
  gap: 12px;
  padding: 15px 17px 16px;
  overflow: hidden;
  background:
    radial-gradient(ellipse at 90% 0%, rgba(217, 162, 108, 0.09), transparent 52%),
    linear-gradient(165deg, rgba(24, 20, 17, 0.9), rgba(11, 10, 9, 0.94));
  border: 1px solid rgba(197, 181, 154, 0.17);
  border-radius: 14px;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.answer-fit::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(217, 162, 108, 0.5), transparent);
  pointer-events: none;
}

.af-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.af-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.2em;
}

.af-heading h2 {
  margin: 3px 0 3px;
  color: #ece2d2;
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 500;
  letter-spacing: 0.14em;
}

.af-heading p {
  margin: 0;
  color: var(--text-mute);
  font-size: 10.5px;
}

.af-lock {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  flex: none;
  padding: 3px 7px;
  color: var(--c-paper);
  font-size: 9px;
  letter-spacing: 0.06em;
  border: 1px solid rgba(197, 181, 154, 0.18);
  border-radius: 999px;
}

.af-result {
  display: flex;
  gap: 14px;
  align-items: center;
  padding: 4px 0 2px;
}

.af-ring {
  --pct: 0;
  position: relative;
  display: grid;
  place-items: center;
  flex: none;
  width: 78px;
  height: 78px;
  background: conic-gradient(var(--af-accent) calc(var(--pct) * 1%), rgba(197, 181, 154, 0.1) 0);
  border-radius: 50%;
}

.af-ring::before {
  position: absolute;
  inset: 6px;
  content: "";
  background: #14110e;
  border-radius: 50%;
  box-shadow: inset 0 0 0 1px rgba(197, 181, 154, 0.12);
}

.af-ring span {
  position: relative;
  z-index: 1;
  color: #f1e4ce;
  font-family: var(--font-display);
  font-size: 19px;
  letter-spacing: 0.01em;
}

.af-ring.empty span {
  color: var(--text-mute);
}

.af-result-body h3 {
  margin: 0 0 4px;
  color: #e3d9ca;
  font-family: var(--font-display);
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0.06em;
}

.af-result-body p {
  margin: 0;
  color: var(--text-mute);
  font-size: 10px;
  line-height: 1.65;
}

.af-pending {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 11px 12px;
  background: rgba(197, 181, 154, 0.035);
  border: 1px dashed rgba(197, 181, 154, 0.17);
  border-radius: 7px;
}

.af-pulse {
  flex: none;
  width: 8px;
  height: 8px;
  margin-top: 4px;
  background: var(--af-accent);
  border-radius: 50%;
  box-shadow: 0 0 0 4px rgba(217, 162, 108, 0.1);
  animation: af-pulse 1.4s ease-in-out infinite;
}

.af-pending b {
  display: block;
  color: var(--c-paper);
  font-size: 11.5px;
  font-weight: 500;
}

.af-pending p {
  margin: 2px 0 0;
  color: var(--text-mute);
  font-size: 10px;
}

.af-body {
  display: grid;
  gap: 9px;
}

.af-warn {
  margin: 0;
  color: #e0b8ae;
  font-size: 10.5px;
  line-height: 1.65;
}

.af-state {
  margin: 0;
  color: var(--text-mute);
  font-size: 10.5px;
  line-height: 1.65;
}

.af-options {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
  gap: 7px;
}

.af-option {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  min-width: 0;
  padding: 9px 10px;
  text-align: left;
  background: rgba(197, 181, 154, 0.03);
  border: 1px solid rgba(197, 181, 154, 0.11);
  border-radius: 7px;
  transition: border-color 0.16s, background 0.16s;
}

.af-option:hover {
  background: rgba(197, 181, 154, 0.065);
  border-color: rgba(197, 181, 154, 0.24);
}

.af-option.on {
  background: rgba(122, 22, 26, 0.14);
  border-color: rgba(217, 162, 108, 0.48);
  box-shadow: inset 0 -2px 0 rgba(217, 162, 108, 0.45);
}

.af-radio {
  flex: none;
  width: 11px;
  height: 11px;
  margin-top: 2px;
  border: 1px solid rgba(197, 181, 154, 0.3);
  border-radius: 50%;
}

.af-option.on .af-radio {
  background: var(--af-accent);
  border-color: var(--af-accent);
  box-shadow: 0 0 0 3px rgba(217, 162, 108, 0.12);
}

.af-option-body {
  display: grid;
  gap: 3px;
  min-width: 0;
}

.af-option-head {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  align-items: baseline;
}

.af-option-head b {
  color: #e3d9ca;
  font-size: 11.5px;
  font-weight: 500;
}

.af-option-head small {
  color: var(--text-mute);
  font-size: 9px;
}

.af-text {
  display: -webkit-box;
  overflow: hidden;
  color: var(--text-dim);
  font-size: 10.5px;
  line-height: 1.6;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.af-actions {
  display: grid;
  gap: 6px;
  justify-items: start;
}

.af-analyze {
  padding: 8px 13px;
  color: #f3e7d8;
  font-size: 11.5px;
  letter-spacing: 0.08em;
  background: linear-gradient(180deg, #8c2024, #6c1216);
  border: 1px solid rgba(217, 162, 108, 0.34);
  border-radius: 4px;
}

.af-analyze:hover:not(:disabled) {
  background: linear-gradient(180deg, #a0282c, #7a161a);
}

.af-analyze:disabled {
  opacity: 0.45;
}

.af-disclosure {
  margin: 0;
  color: var(--text-mute);
  font-size: 9.5px;
  line-height: 1.6;
}

.af-empty {
  margin: 0;
  padding: 12px 10px;
  color: var(--text-mute);
  font-size: 10.5px;
  text-align: center;
  border: 1px dashed rgba(197, 181, 154, 0.14);
  border-radius: 5px;
}

@keyframes af-pulse {
  50% {
    opacity: 0.45;
    box-shadow: 0 0 0 7px rgba(217, 162, 108, 0.04);
  }
}

@media (max-width: 420px) {
  .answer-fit {
    padding: 13px 14px 14px;
  }

  .af-options {
    grid-template-columns: minmax(0, 1fr);
  }

  .af-ring {
    width: 66px;
    height: 66px;
  }

  .af-ring span {
    font-size: 16px;
  }

  .af-analyze {
    width: 100%;
  }
}

@media (prefers-reduced-motion: reduce) {
  .af-pulse {
    animation: none;
  }

  .af-option {
    transition: none;
  }
}
</style>
