<script setup lang="ts">
import { computed, ref } from "vue";

const props = defineProps<{ name: string; url?: string | null; guest?: boolean }>();
const failed = ref<string | null>(null);
const image = computed(() => !props.guest && props.url !== failed.value ? props.url : null);
</script>

<template>
  <span class="avatar player-avatar" aria-hidden="true">
    <img v-if="image" :src="image" alt="" @error="failed = image ?? null">
    <template v-else>{{ guest ? "🐢" : Array.from(name)[0] || "?" }}</template>
  </span>
</template>

<style scoped>
.player-avatar { flex: none; overflow: hidden; }
img { display: block; width: 100%; height: 100%; object-fit: cover; }
</style>
