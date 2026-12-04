<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from "vue";
import Icon from "./Icon.vue";
import type { TheorySubmission } from "../types/game";

const props = defineProps<{
  mine: TheorySubmission[];
  shared: TheorySubmission[];
  canSubmit: boolean;
  canConclude: boolean;
  canSolve?: boolean;
  online: boolean;
}>();
const emit = defineEmits<{
  submit: [text: string, isPublic: boolean, revises?: number];
  conclude: [text: string, isPublic: boolean, revises?: number];
  solve: [];
}>();

const mode = ref<"submit" | "conclude" | null>(null);
const draft = ref("");
const isPublic = ref(false);
const revises = ref<number>();
const editor = ref<HTMLTextAreaElement | null>(null);
const warning = ref<HTMLElement | null>(null);
const tab = ref<"mine" | "shared">("mine");
const sending = ref(false);
const stale = ref(false);
let baseCount = 0;
let sendTimer: number | undefined;
const length = computed(() => Array.from(draft.value.trim()).length);
const clock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
const canSolve = computed(() => props.online && props.canSolve !== false);

function toggle(modeToOpen: "submit" | "conclude") {
  if (mode.value === modeToOpen) {
    mode.value = null;
    stale.value = false;
    return;
  }
  mode.value = modeToOpen;
  stale.value = false;
  nextTick(() => {
    if (mode.value === "conclude") warning.value?.focus();
    if (mode.value === "submit") editor.value?.focus();
  });
}

function revise(entry: TheorySubmission) {
  draft.value = entry.text;
  revises.value = entry.version;
  isPublic.value = false;
  stale.value = false;
  if (mode.value !== "submit") toggle("submit");
  else editor.value?.focus();
}

function clearSending() {
  window.clearTimeout(sendTimer);
  sending.value = false;
  stale.value = false;
}

function save() {
  if (!props.online || sending.value || length.value > 1000) return;
  const finishing = mode.value === "conclude" && props.canConclude;
  if (!finishing && !(mode.value === "submit" && props.canSubmit && length.value)) return;
  sending.value = true;
  stale.value = false;
  baseCount = props.mine.length;
  if (finishing) emit("conclude", draft.value, isPublic.value, revises.value);
  else emit("submit", draft.value, isPublic.value, revises.value);
  sendTimer = window.setTimeout(() => {
    sending.value = false;
    stale.value = true;
  }, 8000);
}

function startSolve() {
  if (!canSolve.value) return;
  emit("solve");
}

watch(() => props.mine.length, (count, previous) => {
  if (count <= previous) return;
  tab.value = "mine";
  if (count > baseCount) clearSending();
  const latest = props.mine[count - 1];
  if (latest && latest.text === draft.value.trim() && latest.public === isPublic.value) {
    draft.value = "";
    isPublic.value = false;
    revises.value = undefined;
    mode.value = null;
  }
});
watch(() => props.canConclude, (allowed) => {
  if (!allowed) {
    mode.value = null;
    clearSending();
  }
});
onUnmounted(() => window.clearTimeout(sendTimer));
</script>

<template>
  <section id="theory-panel" class="theory-panel" aria-label="自由推理">
    <header class="tp-head">
      <div class="tp-heading">
        <span class="tp-kicker">PRIVATE NOTES · 本局</span>
        <h2>推理记录</h2>
        <p>这里的字，默认只有你能看见。</p>
      </div>
      <span class="tp-wax" aria-hidden="true">记</span>
    </header>

    <div class="tp-entries">
      <button type="button" class="tp-entry" :class="{ on: mode === 'submit' }" :disabled="!online || !canSubmit"
        :aria-expanded="mode === 'submit'" @click="toggle('submit')">
        <span class="tp-entry-ico"><Icon name="book" :size="15" /></span>
        <span class="tp-entry-txt"><b>提交想法</b><small>写一段猜想，默认只给自己看</small></span>
        <Icon name="chevronRight" :size="14" class="tp-chev" />
      </button>
      <button type="button" class="tp-entry end" :class="{ on: mode === 'conclude' }" :disabled="!online || !canConclude"
        :aria-expanded="mode === 'conclude'" @click="toggle('conclude')">
        <span class="tp-entry-ico"><Icon name="key" :size="15" /></span>
        <span class="tp-entry-txt"><b>结束我的推理并查看真相</b><small>听作者的版本，然后留在桌边</small></span>
        <Icon name="chevronRight" :size="14" class="tp-chev" />
      </button>
      <button type="button" class="tp-entry solve" :disabled="!canSolve" @click="startSolve">
        <span class="tp-entry-ico"><Icon name="target" :size="15" /></span>
        <span class="tp-entry-txt"><b>尝试完整通关</b><small>写出一份完整推理，答全关键事实</small></span>
        <Icon name="chevronRight" :size="14" class="tp-chev" />
      </button>
    </div>

    <div class="tp-body" :class="{ split: mode }">
      <Transition name="tp-editor">
        <form v-if="mode" class="tp-editor" :class="mode" @submit.prevent="save">
          <div class="tp-editor-head">
            <span class="tp-editor-kicker">{{ mode === "conclude" ? "最后一页" : "写下一个想法" }}</span>
            <span class="tp-editor-stamp">{{ isPublic && length ? "公开" : "私密" }}</span>
          </div>

          <p v-if="mode === 'conclude'" ref="warning" class="tp-warning" tabindex="-1">
            查看汤底后，你只能旁观本局。同桌可以继续推理，你已获得的贡献会保留。
          </p>
          <p v-else class="tp-hint">允许只写一部分。想法不判对错，提交后可以继续推理。</p>

          <label class="tp-label" for="theory-text">
            {{ mode === "conclude" ? "留下最后的想法（可留空）" : "本次想法" }}
          </label>
          <p v-if="revises" class="tp-hint">修正第 {{ revises }} 版
            <button type="button" class="tp-revise" @click="revises = undefined">改为新想法</button>
          </p>
          <textarea
            id="theory-text"
            ref="editor"
            v-model="draft"
            rows="4"
            :placeholder="mode === 'conclude' ? '想留一句话再走吗？可以空着。' : '写下你此刻的猜想。可以不完整，也可以留着以后改。'"
          />

          <div class="tp-meta">
            <div class="tp-vis" role="group" aria-label="这一版给谁看">
              <button type="button" :class="{ on: !isPublic }" :aria-pressed="!isPublic" @click="isPublic = false">
                <Icon name="lock" :size="11" /> 只给自己
              </button>
              <button type="button" :class="{ on: isPublic }" :aria-pressed="isPublic" @click="isPublic = true">
                <Icon name="eye" :size="11" /> 公开给同桌
              </button>
            </div>
            <span class="tp-visibility" aria-live="polite">{{ isPublic ? "全桌可见" : "仅自己可见" }}</span>
            <span class="tp-count" :class="{ over: length > 1000 }">{{ length }} / 1000</span>
          </div>

          <p v-if="isPublic" class="tp-public-note">公开后，同桌会在「同桌」里看到这一版。</p>
          <p v-if="stale" class="tp-stale" role="status">还没收到回执，草稿还在这里，可以再试一次。</p>

          <div class="tp-editor-actions">
            <button class="tp-primary" type="submit"
              :disabled="!online || sending || length > 1000 || (mode === 'submit' && !length)">
              {{ sending ? "正在送出…" : mode === "conclude" ? "确认结束并查看汤底" : "保存这一版" }}
            </button>
            <button class="tp-ghost" type="button" @click="mode = null">取消</button>
          </div>
        </form>
      </Transition>

      <section class="tp-records" aria-label="推理记录列表">
        <div class="tp-tabs" role="tablist">
          <button type="button" role="tab" :aria-selected="tab === 'mine'" :class="{ on: tab === 'mine' }"
            @click="tab = 'mine'">我的 <span>{{ mine.length }}</span></button>
          <button type="button" role="tab" :aria-selected="tab === 'shared'" :class="{ on: tab === 'shared' }"
            @click="tab = 'shared'">同桌 <span>{{ shared.length }}</span></button>
        </div>

        <ol v-if="tab === 'mine' && mine.length" class="tp-timeline">
          <li v-for="entry in mine" :key="entry.version">
            <span class="tp-node" aria-hidden="true"></span>
            <div class="tp-record-head">
              <span class="tp-ver">v{{ entry.version }}</span>
              <span v-if="entry.revises" class="tp-vis-tag">修正 v{{ entry.revises }}</span>
              <span class="tp-time">{{ clock.format(entry.submitted_at * 1000) }}</span>
              <span class="tp-vis-tag" :class="{ open: entry.public }">{{ entry.public ? "公开" : "只给自己" }}</span>
            </div>
            <p>{{ entry.text || "（留白）" }}</p>
            <button v-if="canSubmit" type="button" class="tp-revise" @click="revise(entry)">用这版继续修改</button>
          </li>
        </ol>
        <p v-else-if="tab === 'mine'" class="tp-empty">本局还没有提交记录。</p>

        <ol v-else-if="shared.length" class="tp-timeline">
          <li v-for="entry in shared" :key="`${entry.author_id}-${entry.version}`">
            <span class="tp-node" aria-hidden="true"></span>
            <div class="tp-record-head">
              <span class="tp-ver">v{{ entry.version }}</span>
              <span v-if="entry.revises" class="tp-vis-tag">修正 v{{ entry.revises }}</span>
              <b>{{ entry.author_name }}</b>
              <span class="tp-time">{{ clock.format(entry.submitted_at * 1000) }}</span>
            </div>
            <p>{{ entry.text || "（留白）" }}</p>
          </li>
        </ol>
        <p v-else class="tp-empty">本局还没有公开的想法。</p>
      </section>
    </div>

    <p v-if="!online" class="tp-offline">连接中断，记录先留在这里。</p>
  </section>
</template>

<style scoped>
.theory-panel {
  position: relative;
  display: grid;
  gap: 14px;
  padding: 16px 18px 18px;
  overflow: hidden;
  border: 1px solid rgba(197, 181, 154, 0.18);
  border-radius: 14px;
  background:
    radial-gradient(ellipse at 88% 0%, rgba(122, 22, 26, 0.15), transparent 52%),
    linear-gradient(165deg, rgba(24, 19, 16, 0.86), rgba(12, 10, 9, 0.9));
  box-shadow: 0 18px 44px rgba(0, 0, 0, 0.36), inset 0 1px 0 rgba(255, 255, 255, 0.045);
}

.theory-panel::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(217, 162, 108, 0.55), transparent);
  pointer-events: none;
}

.tp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.tp-heading h2 {
  margin: 3px 0 4px;
  color: #ece2d2;
  font-family: var(--font-display);
  font-size: 21px;
  font-weight: 500;
  letter-spacing: 0.14em;
}

.tp-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.24em;
}

.tp-heading p {
  margin: 0;
  color: var(--text-mute);
  font-size: 11.5px;
}

.tp-wax {
  display: grid;
  place-items: center;
  flex: none;
  width: 36px;
  height: 36px;
  color: #e8c9a8;
  font-family: var(--font-display);
  font-size: 14px;
  background: radial-gradient(circle at 35% 30%, #a62a2f, #5e1013 72%);
  border-radius: 50%;
  box-shadow: inset 0 2px 3px rgba(255, 200, 180, 0.24), 0 3px 10px rgba(0, 0, 0, 0.62);
  transform: rotate(-8deg);
}

.tp-entries {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  padding: 10px 0;
  border-top: 1px solid rgba(197, 181, 154, 0.1);
  border-bottom: 1px solid rgba(197, 181, 154, 0.1);
}

.tp-entry {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr) auto;
  gap: 9px;
  align-items: center;
  min-width: 0;
  padding: 8px 9px;
  text-align: left;
  background: rgba(197, 181, 154, 0.025);
  border: 1px solid transparent;
  border-radius: 8px;
}

.tp-entry:hover:not(:disabled) {
  background: rgba(197, 181, 154, 0.065);
  border-color: rgba(197, 181, 154, 0.14);
}

.tp-entry.on {
  background: rgba(122, 22, 26, 0.16);
  border-color: rgba(166, 42, 47, 0.34);
}

.tp-entry:disabled {
  opacity: 0.38;
}

.tp-entry-ico {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  color: var(--c-paper);
  border: 1px solid rgba(197, 181, 154, 0.2);
  border-radius: 50%;
}

.tp-entry.end .tp-entry-ico {
  color: #d7a0a0;
  border-color: rgba(166, 42, 47, 0.32);
}

.tp-entry.solve .tp-entry-ico {
  color: var(--c-amber);
  border-color: rgba(217, 162, 108, 0.32);
}

.tp-entry-txt {
  min-width: 0;
}

.tp-entry-txt b {
  display: -webkit-box;
  overflow: hidden;
  color: #e3d9ca;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.35;
  letter-spacing: 0.01em;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.tp-entry-txt small {
  display: block;
  margin-top: 2px;
  overflow: hidden;
  color: var(--text-mute);
  font-size: 10.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tp-chev {
  color: var(--text-mute);
  opacity: 0.55;
}

.tp-body {
  display: grid;
  gap: 16px;
  min-width: 0;
}

.tp-body.split {
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
  align-items: start;
}

.tp-editor {
  position: relative;
  min-width: 0;
  padding: 14px 16px 12px;
  border-radius: 4px;
}

.tp-editor.submit {
  color: #241c15;
  background: linear-gradient(165deg, #ddd1bd, #cfc0a8);
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.38), inset 0 0 0 1px rgba(110, 82, 52, 0.24);
}

.tp-editor.submit::before {
  content: "";
  position: absolute;
  top: -5px;
  left: 22px;
  width: 52px;
  height: 12px;
  background: rgba(197, 181, 154, 0.38);
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.18);
  transform: rotate(-1.4deg);
}

.tp-editor.conclude {
  color: var(--text);
  background: linear-gradient(160deg, #1d1512, #120f0d);
  border: 1px solid rgba(166, 42, 47, 0.34);
  box-shadow: 0 14px 32px rgba(0, 0, 0, 0.42), inset 0 0 0 1px rgba(255, 255, 255, 0.03);
}

.tp-editor.conclude::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(166, 42, 47, 0.8), transparent);
}

.tp-editor-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 8px;
}

.tp-editor-kicker {
  color: #6b5a45;
  font-size: 11px;
  letter-spacing: 0.12em;
}

.tp-editor.conclude .tp-editor-kicker {
  color: var(--c-amber);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.22em;
}

.tp-editor-stamp {
  padding: 2px 7px;
  color: #6b5a45;
  font-family: var(--font-display);
  font-size: 10px;
  letter-spacing: 0.16em;
  border: 1px solid rgba(107, 90, 69, 0.38);
  border-radius: 2px;
  transform: rotate(-1deg);
}

.tp-editor.conclude .tp-editor-stamp {
  color: #d7a0a0;
  border-color: rgba(166, 42, 47, 0.4);
}

.tp-hint,
.tp-warning {
  margin: 0 0 8px;
  font-size: 10.5px;
  line-height: 1.65;
}

.tp-hint {
  color: #6b5a45;
}

.tp-warning {
  padding: 7px 9px;
  color: #e0b8ae;
  background: rgba(122, 22, 26, 0.16);
  border-left: 2px solid rgba(166, 42, 47, 0.62);
}

.tp-warning:focus {
  outline: none;
}

.tp-label {
  display: block;
  margin-bottom: 4px;
  color: #6b5a45;
  font-size: 10.5px;
  letter-spacing: 0.08em;
}

.tp-editor.conclude .tp-label {
  color: var(--text-dim);
}

.tp-editor textarea {
  display: block;
  width: 100%;
  min-height: 108px;
  padding: 0;
  color: #241c15;
  font-family: var(--font-body);
  font-size: 13px;
  line-height: 27px;
  background: repeating-linear-gradient(180deg, transparent 0 26px, rgba(80, 60, 40, 0.14) 26px 27px);
  border: 0;
  border-radius: 0;
  outline: none;
  resize: vertical;
}

.tp-editor textarea::placeholder {
  color: #8a7860;
}

.tp-editor.conclude textarea {
  min-height: 70px;
  padding: 8px 10px;
  color: var(--text);
  line-height: 1.7;
  background: rgba(11, 13, 15, 0.5);
  border: 1px solid rgba(197, 181, 154, 0.16);
  border-radius: 4px;
}

.tp-editor.conclude textarea::placeholder {
  color: var(--text-mute);
}

.tp-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  margin-top: 8px;
}

.tp-vis {
  display: flex;
  gap: 5px;
}

.tp-vis button {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  padding: 4px 8px;
  color: #6b5a45;
  font-size: 10.5px;
  background: transparent;
  border: 1px solid rgba(107, 90, 69, 0.26);
  border-radius: 3px;
}

.tp-vis button.on {
  color: #7a161a;
  background: rgba(122, 22, 26, 0.08);
  border-color: rgba(122, 22, 26, 0.46);
}

.tp-editor.conclude .tp-vis button {
  color: var(--text-dim);
  border-color: rgba(197, 181, 154, 0.18);
}

.tp-editor.conclude .tp-vis button.on {
  color: #e6b0ac;
  background: rgba(122, 22, 26, 0.2);
  border-color: rgba(166, 42, 47, 0.46);
}

.tp-visibility {
  color: #6b5a45;
  font-size: 10px;
}

.tp-editor.conclude .tp-visibility {
  color: var(--text-mute);
}

.tp-count {
  margin-left: auto;
  color: #8a7860;
  font-family: var(--font-mono);
  font-size: 9px;
}

.tp-count.over {
  color: var(--c-danger);
}

.tp-editor.conclude .tp-count {
  color: var(--text-mute);
}

.tp-public-note,
.tp-stale {
  margin: 7px 0 0;
  color: #6b5a45;
  font-size: 10px;
  line-height: 1.6;
}

.tp-stale {
  color: #7a161a;
}

.tp-editor.conclude .tp-stale {
  color: var(--c-warn);
}

.tp-editor.conclude .tp-public-note {
  color: var(--text-mute);
}

.tp-editor-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 10px;
}

.tp-primary {
  padding: 8px 12px;
  color: #efe1cb;
  font-size: 11.5px;
  letter-spacing: 0.1em;
  background: #2a1212;
  border: 1px solid rgba(122, 22, 26, 0.9);
  border-radius: 3px;
}

.tp-primary:hover:not(:disabled) {
  background: #3a1416;
}

.tp-primary:disabled {
  opacity: 0.42;
}

.tp-editor.conclude .tp-primary {
  color: #f4e8da;
  background: linear-gradient(180deg, #8c2024, #6c1216);
  border-color: rgba(217, 162, 108, 0.3);
}

.tp-ghost {
  padding: 8px 10px;
  color: #6b5a45;
  font-size: 11px;
  background: transparent;
  border: 1px solid rgba(107, 90, 69, 0.28);
  border-radius: 3px;
}

.tp-editor.conclude .tp-ghost {
  color: var(--text-dim);
  border-color: rgba(197, 181, 154, 0.18);
}

.tp-records {
  min-width: 0;
}

.tp-tabs {
  display: flex;
  gap: 18px;
  border-bottom: 1px solid rgba(197, 181, 154, 0.1);
}

.tp-tabs button {
  position: relative;
  padding: 6px 0 9px;
  color: var(--text-mute);
  font-size: 11.5px;
  letter-spacing: 0.06em;
  background: transparent;
  border: 0;
}

.tp-tabs button span {
  margin-left: 4px;
  font-family: var(--font-mono);
  font-size: 9px;
  opacity: 0.7;
}

.tp-tabs button.on {
  color: var(--c-amber);
}

.tp-tabs button.on::after {
  content: "";
  position: absolute;
  right: 0;
  bottom: -1px;
  left: 0;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--c-amber), transparent);
}

.tp-timeline {
  position: relative;
  display: grid;
  gap: 14px;
  max-height: 18rem;
  margin: 10px 0 0;
  padding: 0 0 0 16px;
  overflow: auto;
  list-style: none;
}

.tp-timeline::before {
  content: "";
  position: absolute;
  top: 4px;
  bottom: 4px;
  left: 3px;
  width: 1px;
  background: linear-gradient(180deg, rgba(122, 22, 26, 0.75), rgba(197, 181, 154, 0.07));
}

.tp-timeline li {
  position: relative;
}

.tp-node {
  position: absolute;
  top: 5px;
  left: -16px;
  width: 6px;
  height: 6px;
  background: #7a161a;
  border-radius: 50%;
  box-shadow: 0 0 0 3px rgba(122, 22, 26, 0.12);
}

.tp-record-head {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  color: var(--text-mute);
  font-size: 10px;
}

.tp-record-head b {
  color: var(--text);
  font-size: 11px;
  font-weight: 500;
}

.tp-ver {
  padding: 0 4px;
  color: var(--c-amber);
  font-family: var(--font-mono);
  font-size: 9px;
  border: 1px solid rgba(217, 162, 108, 0.24);
  border-radius: 2px;
}

.tp-time {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 9px;
}

.tp-vis-tag {
  color: var(--text-mute);
  font-size: 9.5px;
}

.tp-vis-tag.open {
  color: #c98d87;
}

.tp-timeline p {
  margin: 5px 0 0;
  color: #ded7c8;
  font-size: 12px;
  line-height: 1.72;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.tp-revise {
  margin-top: 4px;
  padding: 2px 0;
  color: var(--c-amber);
  font-size: 10px;
  background: transparent;
  border: 0;
}

.tp-empty {
  margin: 12px 0 0;
  padding: 16px 10px;
  color: var(--text-mute);
  font-size: 11px;
  text-align: center;
  border: 1px dashed rgba(197, 181, 154, 0.14);
  border-radius: 4px;
}

.tp-offline {
  margin: 0;
  color: var(--c-warn);
  font-size: 10.5px;
}

.tp-editor-enter-active,
.tp-editor-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.tp-editor-enter-from,
.tp-editor-leave-to {
  opacity: 0;
  transform: translateY(4px);
}

@media (max-width: 1100px) {
  .tp-entries {
    grid-template-columns: 1fr;
    gap: 2px;
    padding: 6px 0;
  }

  .tp-body.split {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 760px) {
  .theory-panel {
    padding: 14px;
  }

  .tp-entries {
    grid-template-columns: 1fr;
  }

  .tp-entry {
    padding: 9px 7px;
  }

  .tp-editor textarea {
    font-size: 16px;
    line-height: 30px;
    background: repeating-linear-gradient(180deg, transparent 0 29px, rgba(80, 60, 40, 0.14) 29px 30px);
  }

  .tp-timeline {
    max-height: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .tp-editor-enter-active,
  .tp-editor-leave-active {
    transition: none;
  }
}
</style>
