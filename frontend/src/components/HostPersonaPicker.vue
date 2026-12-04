<script setup lang="ts">
import { ROOM_PERSONAS, type HostPersonaId, personaById } from "./hostPersonas";

const props = withDefaults(defineProps<{
  modelValue: HostPersonaId;
  disabled?: boolean;
  compact?: boolean;
}>(), {
  disabled: false,
  compact: false,
});

const emit = defineEmits<{
  "update:modelValue": [value: HostPersonaId];
}>();

const selected = () => personaById(props.modelValue);
</script>

<template>
  <section class="persona-picker" :class="{ compact }" aria-label="主持人气质">
    <header class="pp-head">
      <div>
        <span class="pp-kicker">HOST TONE · 只改语气</span>
        <h3>主持人气质</h3>
        <p>四值判答、计分、问数和泄底规则都不变；开局后冻结。</p>
      </div>
      <span class="pp-current" :style="{ '--pp-accent': selected().accent }">
        {{ selected().name }}
      </span>
    </header>

    <div class="pp-grid" role="group" aria-label="选择主持人气质">
      <button
        v-for="persona in ROOM_PERSONAS"
        :key="persona.id"
        type="button"
        class="pp-card"
        :class="{ on: persona.id === modelValue }"
        :style="{ '--pp-accent': persona.accent }"
        :aria-pressed="persona.id === modelValue"
        :disabled="disabled"
        @click="emit('update:modelValue', persona.id)"
      >
        <span class="pp-card-head">
          <span class="pp-face" aria-hidden="true">{{ persona.emoji }}</span>
          <b>{{ persona.name }}</b>
          <span class="pp-tag">{{ persona.tag }}</span>
          <i v-if="persona.id === modelValue" class="pp-dot" aria-hidden="true"></i>
        </span>
        <span class="pp-tagline">{{ persona.tagline }}</span>
        <span class="pp-sample"><i>语气示例</i>“{{ persona.sample }}”</span>
        <span v-if="persona.note" class="pp-note">{{ persona.note }}</span>
      </button>
    </div>

    <p class="pp-foot">
      讲解师只在教程出现；损友只吐槽问法、气氛和已经公开否掉的方向，不判新猜想。
    </p>
  </section>
</template>

<style scoped>
.persona-picker {
  display: grid;
  gap: 12px;
  min-width: 0;
}

.pp-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.pp-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.22em;
}

.pp-head h3 {
  margin: 3px 0 4px;
  color: #ece2d2;
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 500;
  letter-spacing: 0.12em;
}

.pp-head p {
  margin: 0;
  color: var(--text-mute);
  font-size: 10.5px;
  line-height: 1.65;
}

.pp-current {
  flex: none;
  padding: 4px 9px;
  color: var(--pp-accent);
  font-family: var(--font-display);
  font-size: 11px;
  letter-spacing: 0.08em;
  border: 1px solid color-mix(in srgb, var(--pp-accent) 38%, transparent);
  border-radius: 999px;
  background: color-mix(in srgb, var(--pp-accent) 10%, transparent);
}

.pp-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(196px, 1fr));
  gap: 8px;
}

.pp-card {
  --pp-accent: var(--c-amber);
  display: grid;
  gap: 5px;
  min-width: 0;
  padding: 10px 11px 11px;
  text-align: left;
  background: rgba(197, 181, 154, 0.028);
  border: 1px solid rgba(197, 181, 154, 0.12);
  border-radius: 8px;
  transition: border-color 0.16s, background 0.16s, transform 0.16s;
}

.pp-card:hover:not(:disabled) {
  background: rgba(197, 181, 154, 0.06);
  border-color: rgba(197, 181, 154, 0.24);
}

.pp-card.on {
  background:
    linear-gradient(180deg, color-mix(in srgb, var(--pp-accent) 12%, transparent), transparent 70%),
    rgba(197, 181, 154, 0.03);
  border-color: color-mix(in srgb, var(--pp-accent) 55%, transparent);
  box-shadow: inset 0 -2px 0 color-mix(in srgb, var(--pp-accent) 60%, transparent);
}

.pp-card:disabled {
  opacity: 0.45;
}

.pp-card-head {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}

.pp-face {
  display: grid;
  place-items: center;
  flex: none;
  width: 24px;
  height: 24px;
  font-size: 13px;
  background: rgba(197, 181, 154, 0.06);
  border: 1px solid rgba(197, 181, 154, 0.15);
  border-radius: 50%;
}

.pp-card-head b {
  overflow: hidden;
  color: #e3d9ca;
  font-size: 11.5px;
  font-weight: 500;
  letter-spacing: 0.03em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pp-tag {
  flex: none;
  padding: 0 4px;
  color: var(--text-mute);
  font-size: 8px;
  border: 1px solid rgba(197, 181, 154, 0.16);
  border-radius: 2px;
}

.pp-dot {
  flex: none;
  width: 5px;
  height: 5px;
  margin-left: auto;
  background: var(--pp-accent);
  border-radius: 50%;
  box-shadow: 0 0 6px color-mix(in srgb, var(--pp-accent) 60%, transparent);
}

.pp-tagline {
  color: var(--text-dim);
  font-size: 9.5px;
}

.pp-sample {
  color: var(--text-mute);
  font-family: var(--font-display);
  font-size: 10.5px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.pp-sample i {
  margin-right: 4px;
  color: var(--text-mute);
  font-family: var(--font-body);
  font-size: 8px;
  font-style: normal;
  opacity: 0.65;
  border-bottom: 1px dotted rgba(197, 181, 154, 0.24);
}

.pp-note {
  color: #c98d87;
  font-size: 8.5px;
  line-height: 1.5;
}

.pp-foot {
  margin: 0;
  color: var(--text-mute);
  font-size: 9px;
  line-height: 1.6;
}

.persona-picker.compact .pp-grid {
  grid-template-columns: minmax(0, 1fr);
}

@media (max-width: 760px) {
  .pp-head {
    flex-wrap: wrap;
  }

  .pp-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .pp-card {
    padding: 10px;
  }

  .pp-sample {
    font-size: 11px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .pp-card {
    transition: none;
  }
}
</style>
