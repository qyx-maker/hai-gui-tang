<script setup lang="ts">
import { computed } from "vue";
import Icon from "./Icon.vue";
import AnswerFitReview from "./AnswerFitReview.vue";
import RoundAwardsReview from "./RoundAwardsReview.vue";
import ExplorationReview from "./ExplorationReview.vue";
import CausalReview from "./CausalReview.vue";
import { requestAnswerFit } from "../store";
import type { PreviousRound, PreviousRoundPrivate } from "../types/game";

const props = defineProps<{ previous: PreviousRound; mine?: PreviousRoundPrivate | null; online?: boolean }>();
const seat = computed(() => props.mine?.round_id === props.previous.round_id ? props.mine : null);
const title = computed(() => props.previous.title || "上一碗");
const hasPublic = computed(() => !!props.previous.exploration || !!props.previous.chain || !!props.previous.awards);
const hasPrivate = computed(() => !!seat.value && (!!seat.value.reveal || !!seat.value.answer_fit));
</script>

<template>
  <details :key="previous.round_id" class="panel previous-round">
    <summary class="pr-summary">
      <span class="pr-summary-copy">
        <span class="pr-kicker">PREVIOUS ROUND · 上一碗</span>
        <span class="pr-title">{{ title }}</span>
      </span>
      <span class="pr-summary-side">
        <span class="pr-hint pr-hint-open">展开回看</span>
        <span class="pr-hint pr-hint-close">收起</span>
        <span class="pr-chevron" aria-hidden="true"></span>
      </span>
    </summary>

    <div class="previous-content">
      <section v-if="hasPublic" class="pr-public" aria-label="上一碗公开回顾">
        <ExplorationReview v-if="previous.exploration" :summary="previous.exploration" :chain="previous.chain" />
        <CausalReview v-else-if="previous.chain" :chain="previous.chain" />
        <RoundAwardsReview v-if="previous.awards" :awards="previous.awards" />
      </section>

      <section v-if="hasPrivate" class="pr-private" aria-label="上一碗的私密内容">
        <header class="pr-private-head">
          <span class="pr-private-label"><Icon name="lock" :size="11" /> 只给你看</span>
          <span class="pr-private-hint">上一碗的私密部分</span>
        </header>

        <section v-if="seat?.reveal" class="pr-truth">
          <h2>上一碗汤底</h2>
          <p>{{ seat.reveal.truth }}</p>
          <p v-if="seat.reveal.core" class="pr-core">核心：{{ seat.reveal.core }}</p>
        </section>

        <AnswerFitReview
          v-if="seat?.answer_fit"
          :fit="seat.answer_fit"
          :theories="seat.theories"
          :round-id="previous.round_id"
          :online="online"
          @analyze="(version) => requestAnswerFit(previous.round_id, version)"
        />
      </section>

      <p v-if="!hasPublic && !hasPrivate" class="pr-empty">上一碗没有留下可回看的内容。</p>
    </div>
  </details>
</template>

<style scoped>
.previous-round {
  min-width: 0;
  padding: 0;
  overflow: hidden;
}

.pr-summary {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  min-height: 48px;
  padding: 12px 16px;
  cursor: pointer;
  list-style: none;
  touch-action: manipulation;
  -webkit-tap-highlight-color: transparent;
}

.pr-summary::-webkit-details-marker {
  display: none;
}

.pr-summary:hover {
  background: rgba(197, 181, 154, 0.025);
}

.pr-summary:focus-visible {
  outline: 1px solid rgba(217, 162, 108, 0.55);
  outline-offset: -1px;
}

.pr-summary-copy {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.pr-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 8px;
  letter-spacing: 0.2em;
}

.pr-title {
  color: var(--c-paper);
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 500;
  letter-spacing: 0.06em;
  overflow-wrap: anywhere;
}

.pr-summary-side {
  display: flex;
  flex: none;
  gap: 6px;
  align-items: center;
}

.pr-hint {
  color: var(--text-mute);
  font-size: 10px;
}

.pr-hint-close {
  display: none;
}

.pr-chevron {
  width: 8px;
  height: 8px;
  margin-right: 2px;
  border-right: 1px solid var(--text-mute);
  border-bottom: 1px solid var(--text-mute);
  transform: rotate(45deg);
  transition: transform 0.18s ease;
}

.previous-round[open] .pr-chevron {
  transform: rotate(225deg);
}

.previous-round[open] .pr-hint-open {
  display: none;
}

.previous-round[open] .pr-hint-close {
  display: inline;
}

.previous-content {
  display: grid;
  gap: 12px;
  padding: 12px 16px 16px;
  border-top: 1px solid rgba(197, 181, 154, 0.12);
}

.previous-round[open] .previous-content {
  animation: pr-open 0.22s ease-out;
}

.pr-public,
.pr-private {
  display: grid;
  gap: 10px;
  min-width: 0;
}

.pr-private {
  padding: 11px 12px 12px;
  background: rgba(11, 13, 15, 0.3);
  border: 1px dashed rgba(197, 181, 154, 0.16);
  border-radius: 8px;
}

.pr-private-head {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  align-items: baseline;
  justify-content: space-between;
}

.pr-private-label {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  color: var(--c-amber);
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.16em;
}

.pr-private-hint {
  color: var(--text-mute);
  font-size: 9.5px;
}

.pr-truth {
  padding-top: 2px;
  overflow-wrap: anywhere;
}

.pr-truth h2 {
  margin: 0 0 5px;
  color: #e3d9ca;
  font-family: var(--font-display);
  font-size: 16px;
  font-weight: 500;
  letter-spacing: 0.06em;
}

.pr-truth p {
  margin: 0 0 5px;
  color: var(--text-dim);
  font-size: 12px;
  line-height: 1.7;
  white-space: pre-line;
}

.pr-truth .pr-core {
  color: var(--text-mute);
  font-size: 10.5px;
}

.pr-empty {
  margin: 0;
  padding: 12px 10px;
  color: var(--text-mute);
  font-size: 10.5px;
  text-align: center;
  border: 1px dashed rgba(197, 181, 154, 0.14);
  border-radius: 5px;
}

@keyframes pr-open {
  from {
    opacity: 0;
    transform: translateY(-4px);
  }
}

@media (max-width: 420px) {
  .pr-summary {
    min-height: 46px;
    padding: 11px 13px;
  }

  .pr-title {
    font-size: 15px;
  }

  .pr-hint {
    font-size: 9px;
  }

  .previous-content {
    padding: 11px 13px 13px;
  }

  .pr-private {
    padding: 10px 10px 11px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .pr-chevron {
    transition: none;
  }

  .previous-round[open] .previous-content {
    animation: none;
  }
}
</style>
