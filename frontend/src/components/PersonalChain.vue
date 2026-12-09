<script setup lang="ts">
import { ref, watch } from "vue";
import { causalStages } from "../types/game";

const props = defineProps<{ round: string; room: string; player?: string }>();
const notes = ref<string[]>([]);
const storageKey = () => `hgt.personal-chain.${props.room}.${props.player ?? "seat"}`;
watch(() => [props.round, props.room, props.player], () => {
  notes.value = causalStages.map(() => "");
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey()) ?? "null");
    if (saved?.round === props.round && Array.isArray(saved.notes)) {
      notes.value = causalStages.map((_, index) => typeof saved.notes[index] === "string" ? saved.notes[index] : "");
    }
  } catch { /* A fresh sheet is available even when storage is disabled. */ }
}, { immediate: true });

function remember(index: number, event: Event) {
  notes.value[index] = (event.target as HTMLTextAreaElement).value;
  try {
    localStorage.setItem(storageKey(), JSON.stringify({ round: props.round, notes: notes.value }));
  } catch { /* In-memory notes remain usable. */ }
}
</script>

<template>
  <section class="private-chain" aria-label="我的推理链">
    <header><h3>我的推理链</h3><small>只保存在此浏览器</small></header>
    <ol>
      <li v-for="(stage, index) in causalStages" :key="stage.key">
        <label>{{ stage.name }}<textarea :value="notes[index]" maxlength="280" rows="2" @input="remember(index, $event)"></textarea></label>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.private-chain { padding: 12px; color: #302519; background: #e3d3b4; border: 1px solid #b29a73; border-radius: 3px; }
header { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: baseline; gap: 4px; margin-bottom: 9px; }
h3 { font-size: 15px; }
small { color: #65523c; }
ol { list-style: none; display: grid; grid-template-columns: repeat(auto-fit, minmax(min(130px, 100%), 1fr)); gap: 8px; padding: 0; }
label { display: grid; gap: 4px; font-weight: 600; font-size: 13px; }
textarea { resize: vertical; min-width: 0; width: 100%; color: #2c241c; background: #f2e5cb; border: 1px solid #a58e69;
  border-radius: 2px; padding: 6px; }
</style>
