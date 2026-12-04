<script setup lang="ts">
import { ref } from "vue";
import { request } from "../entry";
import { S, toast } from "../store";

const props = defineProps<{ round: string }>();
const rating = ref(0);
const feedback = ref("");
const saving = ref(false);
const saved = ref(false);
async function submit() {
  saving.value = true;
  try {
    await request(`/api/rounds/${props.round}/puzzle-rating`, { rating: rating.value, feedback: feedback.value }, S.token);
    saved.value = true;
  } catch (error) {
    toast(error instanceof Error ? error.message : "评价保存失败");
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <form class="panel rating" @submit.prevent="submit">
    <h3>评价这碗汤</h3>
    <div class="stars" role="group" aria-label="评分">
      <button v-for="score in 5" :key="score" type="button" class="btn" :aria-pressed="rating === score"
        @click="rating = score; saved = false">{{ score }} 分</button>
    </div>
    <textarea v-model="feedback" maxlength="400" aria-label="评价" placeholder="哪些线索好玩，哪里卡住了？" @input="saved = false"></textarea>
    <button class="btn" :disabled="!rating || saving || saved">{{ saved ? "评价已保存" : "提交评价" }}</button>
  </form>
</template>

<style scoped>
.rating { display: grid; gap: 8px; padding: 14px; }
.rating h3 { font-size: 17px; }
.stars { display: flex; flex-wrap: wrap; gap: 4px; }
.stars [aria-pressed="true"] { border-color: var(--c-paper); }
textarea { background: #111618; border: 1px solid var(--line-strong); border-radius: 5px; padding: 6px; resize: vertical; }
</style>
