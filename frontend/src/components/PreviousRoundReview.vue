<script setup lang="ts">
import { computed } from "vue";
import AnswerFitReview from "./AnswerFitReview.vue";
import RoundAwardsReview from "./RoundAwardsReview.vue";
import ExplorationReview from "./ExplorationReview.vue";
import CausalReview from "./CausalReview.vue";
import { requestAnswerFit } from "../store";
import type { PreviousRound, PreviousRoundPrivate } from "../types/game";

const props = defineProps<{ previous: PreviousRound; mine?: PreviousRoundPrivate | null; online?: boolean }>();
const seat = computed(() => props.mine?.round_id === props.previous.round_id ? props.mine : null);
</script>

<template>
  <details :key="previous.round_id" class="panel previous-round">
    <summary>上一碗回看 · {{ previous.title }}</summary>
    <div class="previous-content">
      <ExplorationReview v-if="previous.exploration" :summary="previous.exploration" :chain="previous.chain" />
      <CausalReview v-else :chain="previous.chain" />
      <section v-if="seat?.reveal" class="previous-truth">
        <h2>上一碗汤底</h2>
        <p>{{ seat.reveal.truth }}</p>
      </section>
      <AnswerFitReview v-if="seat?.answer_fit" :fit="seat.answer_fit" :theories="seat.theories"
        :round-id="previous.round_id" :online="online" @analyze="version => requestAnswerFit(previous.round_id, version)" />
      <RoundAwardsReview v-if="previous.awards" :awards="previous.awards" />
    </div>
  </details>
</template>

<style scoped>
.previous-round { min-width: 0; padding: 12px 16px; }
.previous-round summary { cursor: pointer; overflow-wrap: anywhere; font-weight: 600; }
.previous-content { display: grid; gap: 12px; margin-top: 12px; }
.previous-truth { white-space: pre-line; overflow-wrap: anywhere; }
.previous-truth h2 { font-size: 16px; }
</style>
