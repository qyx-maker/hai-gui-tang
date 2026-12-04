<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import type { TheorySubmission } from "../types/game";

const props = defineProps<{
  mine: TheorySubmission[];
  shared: TheorySubmission[];
  canSubmit: boolean;
  canConclude: boolean;
  online: boolean;
}>();
const emit = defineEmits<{
  submit: [text: string, isPublic: boolean];
  conclude: [text: string, isPublic: boolean];
}>();

const mode = ref<"submit" | "conclude" | null>(null);
const draft = ref("");
const isPublic = ref(false);
const editor = ref<HTMLTextAreaElement | null>(null);
const warning = ref<HTMLElement | null>(null);
const recordOpen = ref(false);
const length = computed(() => Array.from(draft.value.trim()).length);
const clock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });

function toggle(modeToOpen: "submit" | "conclude") {
  mode.value = mode.value === modeToOpen ? null : modeToOpen;
  nextTick(() => {
    if (mode.value === "conclude") warning.value?.focus();
    if (mode.value === "submit") editor.value?.focus();
  });
}

function revise(entry: TheorySubmission) {
  draft.value = entry.text;
  isPublic.value = false;
  if (mode.value !== "submit") toggle("submit");
  else editor.value?.focus();
}

function save() {
  if (!props.online || length.value > 1000) return;
  if (mode.value === "conclude" && props.canConclude) {
    emit("conclude", draft.value, isPublic.value);
  } else if (mode.value === "submit" && props.canSubmit && length.value) {
    emit("submit", draft.value, isPublic.value);
  }
}

watch(() => props.mine.length, (count, previous) => {
  if (count <= previous) return;
  recordOpen.value = true;
  const latest = props.mine[count - 1];
  if (latest && latest.text === draft.value.trim() && latest.public === isPublic.value) {
    draft.value = "";
    isPublic.value = false;
    mode.value = null;
  }
});
watch(() => props.canConclude, (allowed) => {
  if (!allowed) mode.value = null;
});
</script>

<template>
  <section class="panel theory-panel" aria-label="自由推理">
    <div v-if="canSubmit || canConclude" class="theory-actions">
      <button v-if="canSubmit" type="button" class="btn" :aria-expanded="mode === 'submit'"
        @click="toggle('submit')">提交想法</button>
      <button v-if="canConclude" type="button" class="btn" :aria-expanded="mode === 'conclude'"
        @click="toggle('conclude')">结束我的推理并查看真相</button>
    </div>

    <form v-if="mode" class="theory-editor" @submit.prevent="save">
      <p v-if="mode === 'conclude'" ref="warning" class="warning" tabindex="-1">
        查看汤底后，你只能旁观本局。同桌可以继续推理，你已获得的贡献会保留。
      </p>
      <p v-else class="dim">允许只写一部分。想法不判对错，提交后可以继续推理。</p>
      <label for="theory-text">{{ mode === 'conclude' ? '留下最后的想法（可留空）' : '本次想法' }}</label>
      <textarea id="theory-text" ref="editor" v-model="draft" rows="3" />
      <div class="editor-meta">
        <label><input v-model="isPublic" type="checkbox" /> 向全桌公开本版</label>
        <span aria-live="polite">{{ isPublic && length ? '全桌可见' : '仅自己可见' }}</span>
        <span :class="{ warning: length > 1000 }">{{ length }} / 1000 字</span>
      </div>
      <div class="theory-actions">
        <button class="btn primary" type="submit" :disabled="!online || length > 1000 || (mode === 'submit' && !length)">
          {{ mode === 'conclude' ? '确认结束并查看汤底' : '保存这一版' }}
        </button>
        <button type="button" class="btn" @click="mode = null">取消</button>
      </div>
    </form>

    <details :open="recordOpen" @toggle="recordOpen = ($event.currentTarget as HTMLDetailsElement).open">
      <summary>我的推理记录 <span class="dim">{{ mine.length }} 版</span></summary>
      <p v-if="!mine.length" class="dim empty">本局还没有提交记录。</p>
      <ol v-else>
        <li v-for="entry in mine" :key="entry.version">
          <div class="record-meta">
            <strong>第 {{ entry.version }} 版</strong>
            <time :datetime="new Date(entry.submitted_at * 1000).toISOString()">{{ clock.format(entry.submitted_at * 1000) }}</time>
            <span>{{ entry.public ? '公开' : '仅自己可见' }}</span>
          </div>
          <p class="theory-text">{{ entry.text }}</p>
          <button v-if="canSubmit" type="button" class="edit-link" @click="revise(entry)">用这版继续修改</button>
        </li>
      </ol>
    </details>
    <details>
      <summary>全桌公开想法 <span class="dim">{{ shared.length }} 条</span></summary>
      <p v-if="!shared.length" class="dim empty">本局还没有公开的想法。</p>
      <ol v-else>
        <li v-for="entry in shared" :key="`${entry.author_id}-${entry.version}`">
          <div class="record-meta">
            <strong>{{ entry.author_name }}</strong>
            <span>第 {{ entry.version }} 版</span>
            <time :datetime="new Date(entry.submitted_at * 1000).toISOString()">{{ clock.format(entry.submitted_at * 1000) }}</time>
          </div>
          <p class="theory-text">{{ entry.text }}</p>
        </li>
      </ol>
    </details>
  </section>
</template>

<style scoped>
.theory-panel { padding: 12px 16px; display: grid; gap: 8px; }
.theory-actions, .editor-meta, .record-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
.theory-actions .btn { min-height: 40px; }
.theory-editor { padding: 12px 0; display: grid; gap: 8px; border-block: 1px solid var(--line); }
textarea { width: 100%; min-height: 84px; resize: vertical; padding: 8px; border: 1px solid var(--line-strong); border-radius: 8px; color: var(--text); background: var(--bg-sunken); font: inherit; }
textarea:focus-visible, button:focus-visible, summary:focus-visible { outline: 2px solid var(--c-amber); outline-offset: 2px; }
.editor-meta { justify-content: space-between; }
.editor-meta, .record-meta, .empty { color: var(--text-dim); font-size: 12px; }
.warning { color: var(--c-amber); }
summary { cursor: pointer; padding: 5px 0; }
summary span { margin-left: 4px; font-size: 12px; }
ol { list-style: none; padding: 0 0 0 12px; margin: 8px 0 0; border-left: 1px solid var(--line-strong); max-height: 18rem; overflow: auto; }
li + li { border-top: 1px solid var(--line); padding-top: 8px; margin-top: 8px; }
.record-meta strong { color: var(--c-paper); }
.theory-text { margin: 4px 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.edit-link { padding: 4px 0; color: var(--c-amber); font-size: 12px; }
@media (pointer: coarse) {
  .theory-actions .btn, summary { min-height: 44px; }
  summary { padding-block: 12px; }
  textarea { font-size: 16px; }
}
</style>
