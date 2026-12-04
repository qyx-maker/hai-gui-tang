<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { requestAnswerFit } from "../store";
import type { AnswerFit, RoundAwards, TheorySubmission } from "../types/game";

const props = defineProps<{
  fit?: AnswerFit | null;
  theories?: TheorySubmission[];
  awards?: RoundAwards | null;
  online?: boolean;
}>();

const source = ref<number | null>(null);
const versions = computed(() => (props.theories ?? []).slice().reverse());
watch([() => props.fit?.round_id, () => versions.value[0]?.version], () => {
  source.value = versions.value[0]?.version ?? null;
}, { immediate: true });

function evaluate() {
  if (props.fit?.can_request && props.online !== false) {
    requestAnswerFit(props.fit.round_id, source.value);
  }
}
</script>

<template>
  <section v-if="fit" class="panel settlement" aria-label="我的答案贴合度">
    <h2>我的答案贴合度</h2>
    <div v-if="fit.can_request" class="fit-actions">
      <label>
        选择一份推理
        <select v-model="source">
          <option v-for="theory in versions" :key="theory.version" :value="theory.version">
            想法第 {{ theory.version }} 版 · {{ theory.text.slice(0, 36) }}
          </option>
          <option v-if="fit.has_guess" :value="null">我最近一次正式交答</option>
        </select>
      </label>
      <button type="button" class="btn" :disabled="online === false" @click="evaluate">AI 分析贴合度</button>
      <p class="dim">所选内容会交给 AI，按事件和因果含义评估。结果仅自己可见。</p>
    </div>
    <div aria-live="polite">
      <p v-if="fit.result?.status === 'pending'" class="dim">正在对照你的推理与汤底…</p>
      <p v-else-if="fit.result?.status === 'unavailable'" class="dim">暂未评出贴合度。</p>
      <p v-else-if="fit.result?.status === 'complete'" class="fit-score">
        <strong>{{ fit.result.percent }}%</strong>
        {{ fit.result.version === null ? "最近一次正式交答" : `想法第 ${fit.result.version} 版` }}
      </p>
    </div>
  </section>

  <section v-if="awards" class="panel settlement" aria-label="本桌颁奖">
    <h2>本桌颁奖</h2>
    <p v-if="awards.status === 'queued' || awards.status === 'pending'" class="dim" role="status">正在查看公开推理记录…</p>
    <p v-else-if="awards.status === 'unavailable'" class="dim">颁奖暂不可用。</p>
    <p v-else-if="!awards.awards.length" class="dim">本桌暂无获奖记录。</p>
    <ul v-else class="award-list">
      <li v-for="award in awards.awards" :key="award.category">
        <h3>{{ award.name }} <span>{{ award.winner }}</span></h3>
        <blockquote>{{ award.evidence }}</blockquote>
        <p>{{ award.reason }}</p>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.settlement { display: grid; gap: 9px; padding: 15px 18px; overflow-wrap: anywhere; }
.settlement h2, .settlement h3, .settlement p, .settlement blockquote { margin: 0; }
.settlement h2 { font-size: 16px; }
.settlement p, .fit-actions label { font-size: 13px; }
.fit-actions { display: flex; flex-wrap: wrap; align-items: end; gap: 8px; }
.fit-actions label { display: grid; flex: 1 1 200px; min-width: 0; gap: 4px; }
.fit-actions select { width: 100%; min-height: 44px; }
.fit-actions button { min-height: 44px; }
.fit-actions p { width: 100%; }
.fit-score { display: flex; align-items: baseline; flex-wrap: wrap; gap: 8px; }
.fit-score strong { color: #e3b780; font-size: 28px; }
.award-list { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(180px, 100%), 1fr)); gap: 8px; margin: 0; padding: 0; list-style: none; }
.award-list li { display: grid; gap: 5px; padding: 10px; border: 1px solid rgba(226, 185, 135, .25); border-radius: 8px; }
.award-list h3 { font-size: 14px; color: #e3b780; }
.award-list h3 span { color: inherit; margin-inline-start: 4px; }
.award-list blockquote { font-size: 13px; opacity: .8; }
</style>
