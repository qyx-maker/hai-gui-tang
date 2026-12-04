<script setup lang="ts">
import { nextTick, onUnmounted, ref, watch } from "vue";
import Icon from "./Icon.vue";
import { chatColor } from "../lib/chatColor";
import { sendRoomTalk } from "../store";
import type { RoomChatMessage } from "../types/game";

const props = defineProps<{ messages: RoomChatMessage[]; me: string; online: boolean }>();
const draft = ref("");
const feed = ref<HTMLUListElement>();
const pending = ref("");
let retryTimer: number | undefined;
let acknowledgedSequence = props.messages.slice(-1)[0]?.seq ?? 0;

function submit() {
  const text = draft.value.trim();
  if (!props.online || !text || pending.value || !sendRoomTalk(text)) return;
  pending.value = text;
  retryTimer = window.setTimeout(() => (pending.value = ""), 2000);
}

watch(() => props.messages.slice(-1)[0]?.seq, async () => {
  const list = feed.value;
  const atBottom = !list || list.scrollHeight - list.scrollTop - list.clientHeight < 32;
  const last = props.messages.slice(-1)[0];
  const acknowledged = pending.value && props.messages.some(row =>
    row.seq > acknowledgedSequence && row.pid === props.me && row.text === pending.value);
  if (acknowledged) {
    if (draft.value.trim() === pending.value) draft.value = "";
    pending.value = "";
    window.clearTimeout(retryTimer);
  }
  acknowledgedSequence = last?.seq ?? 0;
  if (atBottom || acknowledged) {
    await nextTick();
    if (feed.value) feed.value.scrollTop = feed.value.scrollHeight;
  }
}, { immediate: true });
onUnmounted(() => window.clearTimeout(retryTimer));
</script>

<template>
  <section class="panel room-chat" aria-label="房间聊天">
    <header><Icon name="chat" :size="15" /><h2>房间聊天</h2></header>
    <ul ref="feed" class="room-feed" aria-live="polite">
      <li v-if="!messages.length" class="dim">可以先和同桌商量想玩哪一碗。</li>
      <li v-for="entry in messages" :key="entry.seq" class="chat-bubble" :class="{ own: entry.pid === me }"
        :style="chatColor(entry.chat_color)">
        <strong>{{ entry.pid === me ? "我" : entry.name }}</strong>
        <p>{{ entry.text }}</p>
      </li>
    </ul>
    <form class="room-chat-form" @submit.prevent="submit">
      <label class="field">
        <input v-model="draft" aria-label="房间聊天消息" maxlength="200"
          :placeholder="online ? '和同桌聊聊想选的汤' : '正在重连…'" :disabled="!online" />
      </label>
      <button type="submit" class="btn primary" :disabled="!online || !draft.trim() || !!pending">发送</button>
    </form>
  </section>
</template>

<style scoped>
.room-chat { min-width: 0; display: flex; flex-direction: column; }
header { display: flex; align-items: center; gap: 7px; padding: 12px 14px; border-bottom: 1px solid var(--line); }
h2 { font-size: 14px; }
.room-feed { list-style: none; display: grid; align-content: start; gap: 8px; min-height: 120px; max-height: 230px;
  overflow-y: auto; margin: 0; padding: 12px 14px; }
.chat-bubble { padding: 7px 10px; }
.chat-bubble strong { font-size: 11px; color: var(--c-paper); }
.chat-bubble p { white-space: pre-wrap; }
.room-chat-form { display: flex; gap: 8px; padding: 0 14px 14px; }
.room-chat-form .field { display: flex; flex: 1; min-width: 0; padding: 0 8px; }
.room-chat-form input { width: 100%; min-width: 0; color: var(--text); font: inherit; }
.room-chat-form button { min-height: 44px; }
@media (pointer: coarse) {
  .room-chat-form input { font-size: 16px; }
}
</style>
