<script setup lang="ts">
import { computed } from "vue";
import { personaById, type HostPersonaId } from "./hostPersonas";

const props = withDefaults(defineProps<{
  persona: HostPersonaId;
  text: string;
  at?: string;
  muted?: boolean;
}>(), {
  at: "",
  muted: false,
});

const emit = defineEmits<{
  mute: [];
}>();

const person = computed(() => personaById(props.persona));
</script>

<template>
  <article
    v-if="!muted"
    class="host-banter"
    :style="{ '--hb-accent': person.accent }"
    aria-label="主持人插话"
  >
    <span class="hb-avatar" aria-hidden="true">{{ person.emoji }}</span>
    <div class="hb-body">
      <header class="hb-head">
        <b>{{ person.name }}</b>
        <span class="hb-kind">主持人插话</span>
        <time v-if="at">{{ at }}</time>
        <button type="button" class="hb-mute" @click="emit('mute')">静音</button>
      </header>
      <p>{{ text }}</p>
    </div>
  </article>
</template>

<style scoped>
.host-banter {
  --hb-accent: var(--c-amber);
  display: flex;
  gap: 9px;
  align-items: flex-start;
  margin: 8px 0;
  padding: 9px 11px 10px;
  background:
    linear-gradient(90deg, color-mix(in srgb, var(--hb-accent) 9%, transparent), transparent 42%),
    rgba(197, 181, 154, 0.028);
  border: 1px solid rgba(197, 181, 154, 0.1);
  border-left: 2px solid color-mix(in srgb, var(--hb-accent) 65%, transparent);
  border-radius: 0 7px 7px 0;
  animation: hb-in 0.28s ease both;
}

.hb-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 26px;
  height: 26px;
  font-size: 14px;
  background: rgba(11, 13, 15, 0.42);
  border: 1px solid color-mix(in srgb, var(--hb-accent) 30%, transparent);
  border-radius: 50%;
}

.hb-body {
  min-width: 0;
}

.hb-head {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
  color: var(--text-mute);
  font-size: 9.5px;
}

.hb-head b {
  color: color-mix(in srgb, var(--hb-accent) 72%, #f0e6d6);
  font-size: 10.5px;
  font-weight: 500;
  letter-spacing: 0.04em;
}

.hb-kind {
  padding: 0 4px;
  font-size: 8px;
  border: 1px solid rgba(197, 181, 154, 0.14);
  border-radius: 2px;
}

.hb-head time {
  font-family: var(--font-mono);
  font-size: 8.5px;
}

.hb-mute {
  margin-left: auto;
  padding: 1px 0;
  color: var(--text-mute);
  font-size: 8.5px;
  background: transparent;
  border: 0;
  opacity: 0.65;
}

.hb-mute:hover {
  color: var(--text);
  opacity: 1;
}

.hb-body p {
  margin: 4px 0 0;
  color: #ded7c8;
  font-family: var(--font-body);
  font-size: 12.5px;
  line-height: 1.7;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

@keyframes hb-in {
  from {
    opacity: 0;
    transform: translateY(3px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@media (prefers-reduced-motion: reduce) {
  .host-banter {
    animation: none;
  }
}
</style>
