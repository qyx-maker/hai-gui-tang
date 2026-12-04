<script setup lang="ts">
import CausalBoard from "./CausalBoard.vue";
import type { CausalChain } from "../types/game";

defineProps<{ chain?: CausalChain | null; tone?: string }>();
</script>

<template>
  <details v-if="chain && (chain.cards.length || chain.submission)" class="panel causal-review">
    <summary>回顾「{{ chain.title }}」的因果链</summary>
    <CausalBoard :chain="chain" :tone="tone" review />
  </details>
</template>

<style scoped>
.causal-review { padding: 12px 14px; overflow: visible; }
summary { cursor: pointer; color: var(--c-paper); }
.causal-review[open] summary { margin-bottom: 10px; }
</style>
