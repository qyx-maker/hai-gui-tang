<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { S } from "../store";
import { coverFor } from "../lib/puzzleCovers";

const props = defineProps<{ card?: { id: string; title?: string; cover_url?: string | null } | null; detail?: string }>();
const upload = ref<string>();
watch(() => [props.card?.cover_url, S.token] as const, ([url, token], _, onCleanup) => {
  upload.value = undefined;
  if (!url) return;
  const controller = new AbortController();
  let source: string | undefined;
  onCleanup(() => {
    controller.abort();
    if (source) URL.revokeObjectURL(source);
  });
  fetch(url, { signal: controller.signal, headers: token ? { Authorization: "Bearer " + token } : {} })
    .then(response => response.ok ? response.blob() : null)
    .then(image => {
      if (!image || controller.signal.aborted) return;
      source = upload.value = URL.createObjectURL(image);
    })
    .catch(() => { /* The default cover remains available. */ });
}, { immediate: true });
const scene = computed(() => coverFor(props.card?.id));
const focus = computed(() => {
  if (props.card?.id === "three_dry_alarms" && props.detail?.includes("纸")) return "68% 110%";
  if (props.card?.id === "three_dry_alarms" && props.detail?.includes("钟")) return "12% 30%";
  return "50% 63%";
});
const tile = computed(() => scene.value && {
  backgroundImage: `url("${scene.value.url}")`,
  backgroundPosition: `${scene.value.column * 100 / 3}% ${scene.value.row * 50}%`,
});
</script>

<template>
  <span class="puzzle-cover" :class="{ closeup: detail }" :style="{ '--focus': focus }" aria-hidden="true">
    <img v-if="upload" :src="upload" alt="" decoding="async" loading="lazy">
    <span v-else-if="tile" class="scene-tile" :style="tile"></span>
    <span v-else class="blank-cover"></span>
  </span>
</template>

<style scoped>
.puzzle-cover { display: block; position: relative; overflow: hidden; width: 100%; height: 100%; min-width: 0;
  container-type: size; background: #332b21; }
.puzzle-cover > span, img { position: absolute; inset: 0; width: 100%; height: 100%; }
img { display: block; object-fit: cover; }
.puzzle-cover > .scene-tile { inset: 50% auto auto 50%;
  width: max(100cqw, calc(100cqh * 1.125)); height: max(100cqh, calc(100cqw / 1.125));
  transform: translate(-50%, -50%) scale(1.035); background-size: 400% 300%; background-repeat: no-repeat; }
.closeup > img { transform: scale(1.65); transform-origin: 50% 55%; }
.closeup > .scene-tile { transform: translate(-50%, -50%) scale(1.65); transform-origin: var(--focus); }
.blank-cover { background: radial-gradient(ellipse at 55% 53%, #7e694b50, transparent 61%), #362e24; }
.blank-cover::before { content: ""; position: absolute; inset: 20% 24%; background: #ac9473; transform: rotate(-8deg);
  border-radius: 2px; border: 1px solid #6e583d; box-shadow: 3px 6px 9px #120d09b0; }
.blank-cover::after { content: ""; position: absolute; inset: 30% 24% 41%; border-bottom: 1px solid #796345;
  transform: skewY(-14deg) rotate(11deg); }
</style>
