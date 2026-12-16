<script setup lang="ts">
import { computed, ref, watch, watchEffect } from "vue";
import { S } from "../store";
import { drawFrame } from "../lib/nightScenes";
import { hasCover } from "../lib/puzzleCovers";

const props = defineProps<{ card?: { id: string; title?: string; cover_url?: string | null } | null; detail?: string; frame?: number; resolution?: number }>();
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
const art = ref<HTMLCanvasElement>();
watchEffect(() => {
  const id = props.card?.id;
  if (art.value && id) drawFrame(art.value, id, props.frame ?? 0, props.resolution ?? 480);
}, { flush: "post" });
const focus = computed(() => {
  if (props.card?.id === "three_dry_alarms" && props.detail?.includes("纸")) return "68% 110%";
  if (props.card?.id === "three_dry_alarms" && props.detail?.includes("钟")) return "12% 30%";
  return "50% 63%";
});
</script>

<template>
  <span class="puzzle-cover" :class="{ closeup: detail }" :style="{ '--focus': focus }" aria-hidden="true">
    <img v-if="upload" :src="upload" alt="" decoding="async" loading="lazy">
    <canvas v-else-if="hasCover(card?.id)" ref="art"></canvas>
    <span v-else class="blank-cover"></span>
  </span>
</template>

<style scoped>
.puzzle-cover { display: block; position: relative; overflow: hidden; width: 100%; height: 100%; min-width: 0;
  container-type: size; background: #332b21; }
.puzzle-cover > span, img, canvas { position: absolute; inset: 0; width: 100%; height: 100%; }
img, canvas { display: block; object-fit: cover; }
.closeup > img, .closeup > canvas { transform: scale(1.45); transform-origin: var(--focus); }
.blank-cover { background: radial-gradient(ellipse at 55% 53%, #7e694b50, transparent 61%), #362e24; }
.blank-cover::before { content: ""; position: absolute; inset: 20% 24%; background: #ac9473; transform: rotate(-8deg);
  border-radius: 2px; border: 1px solid #6e583d; box-shadow: 3px 6px 9px #120d09b0; }
.blank-cover::after { content: ""; position: absolute; inset: 30% 24% 41%; border-bottom: 1px solid #796345;
  transform: skewY(-14deg) rotate(11deg); }
</style>
