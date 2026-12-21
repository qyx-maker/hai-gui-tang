<script setup lang="ts">
import { S } from '../store'
const labels: Record<string, string> = {
  pending: '等待回复',
  answered: '已回复',
  failed: '回复失败',
  cancelled: '已结束',
  retried: '已重试',
}
defineProps<{ canRetry: boolean }>()
defineEmits<{ retry: [question: any] }>()
</script>
<template>
  <details v-if="S.priv.questions?.length" class="question-log">
    <summary>
      我的提问 · {{ S.priv.questions.length }}
      <span v-if="S.priv.questions.some((q: any) => q.status === 'failed')">有失败的问题</span>
    </summary>
    <section v-for="q in [...S.priv.questions].reverse()" :key="q.id">
      <p>{{ q.text }}</p>
      <small>{{ labels[q.status] }}　{{ q.answer }}</small>
      <button v-if="q.status === 'failed' && canRetry" @click="$emit('retry', q)">带回输入框</button>
    </section>
  </details>
</template>
<style scoped>
.question-log {
  width: 100%;
  font-size: 13px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
summary,
button {
  cursor: pointer;
  color: #e4c397;
}
section {
  border-top: 1px solid #ffffff20;
  padding: 8px 0;
}
small {
  color: var(--text-dim);
}
</style>
