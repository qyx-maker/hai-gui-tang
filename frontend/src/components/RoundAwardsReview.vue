<script setup lang="ts">
import { computed } from "vue";
import Icon from "./Icon.vue";
import type { RoundAwards } from "../types/game";

const props = defineProps<{
  awards: RoundAwards;
}>();

const items = computed(() => props.awards?.awards ?? []);
const status = computed(() => props.awards?.status ?? "");
const isPending = computed(() => ["queued", "pending", "evaluating", "running"].includes(status.value));
const isUnavailable = computed(() => ["unavailable", "failed", "error"].includes(status.value));
const isEmpty = computed(() => !isPending.value && !isUnavailable.value && items.value.length === 0);
</script>

<template>
  <section class="round-awards" aria-label="本局颁奖">
    <header class="ra-head">
      <div class="ra-heading">
        <span class="ra-kicker">TABLE AWARDS · 全桌可见</span>
        <h2>本局颁奖</h2>
        <p>{{ awards.title || "这一桌留下的名字" }}</p>
      </div>
      <span class="ra-badge">全桌可见</span>
    </header>

    <div v-if="isPending" class="ra-state pending" role="status">
      <span class="ra-medal ghost"><Icon name="trophy" :size="15" /></span>
      <div>
        <b>正在评…</b>
        <p>主持人在看这桌的公开记录，结果会自己长出来。</p>
      </div>
    </div>

    <div v-else-if="isUnavailable" class="ra-state">
      <span class="ra-medal ghost"><Icon name="trophy" :size="15" /></span>
      <div>
        <b>这局没有评出颁奖</b>
        <p>不影响桌上的记录和你们的复盘。</p>
      </div>
    </div>

    <div v-else-if="isEmpty" class="ra-state">
      <span class="ra-medal ghost"><Icon name="trophy" :size="15" /></span>
      <div>
        <b>这一桌没有颁奖</b>
        <p>没有合适的奖项，也正常。</p>
      </div>
    </div>

    <ul v-else class="ra-list">
      <li v-for="(item, index) in items" :key="`${item.category}-${item.winner}-${index}`">
        <span class="ra-medal"><Icon name="trophy" :size="15" /></span>
        <div class="ra-body">
          <div class="ra-item-head">
            <span class="ra-name">{{ item.name || item.category }}</span>
            <b class="ra-winner">{{ item.winner }}</b>
          </div>
          <p class="ra-reason">{{ item.reason }}</p>
          <blockquote v-if="item.evidence">{{ item.evidence }}</blockquote>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.round-awards {
  position: relative;
  display: grid;
  gap: 12px;
  padding: 15px 17px 16px;
  overflow: hidden;
  background:
    radial-gradient(ellipse at 8% 0%, rgba(217, 162, 108, 0.08), transparent 46%),
    linear-gradient(165deg, rgba(25, 21, 18, 0.9), rgba(11, 10, 9, 0.94));
  border: 1px solid rgba(197, 181, 154, 0.17);
  border-radius: 14px;
  box-shadow: 0 16px 40px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.round-awards::before {
  content: "";
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: linear-gradient(90deg, transparent, rgba(217, 162, 108, 0.45), transparent);
  pointer-events: none;
}

.ra-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.ra-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 8.5px;
  letter-spacing: 0.2em;
}

.ra-heading h2 {
  margin: 3px 0 3px;
  color: #ece2d2;
  font-family: var(--font-display);
  font-size: 20px;
  font-weight: 500;
  letter-spacing: 0.14em;
}

.ra-heading p {
  margin: 0;
  color: var(--text-mute);
  font-size: 10.5px;
}

.ra-badge {
  flex: none;
  padding: 3px 7px;
  color: var(--c-paper);
  font-size: 9px;
  letter-spacing: 0.06em;
  border: 1px solid rgba(197, 181, 154, 0.18);
  border-radius: 999px;
}

.ra-state {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 10px 11px;
  background: rgba(197, 181, 154, 0.03);
  border: 1px dashed rgba(197, 181, 154, 0.16);
  border-radius: 7px;
}

.ra-state b {
  display: block;
  margin-bottom: 2px;
  color: var(--c-paper);
  font-size: 11.5px;
  font-weight: 500;
}

.ra-state p {
  margin: 0;
  color: var(--text-mute);
  font-size: 10px;
  line-height: 1.6;
}

.ra-list {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.ra-list li {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  padding: 10px 10px 11px;
  background:
    linear-gradient(90deg, rgba(217, 162, 108, 0.06), transparent 52%),
    rgba(197, 181, 154, 0.025);
  border: 1px solid rgba(197, 181, 154, 0.1);
  border-radius: 7px;
}

.ra-medal {
  display: grid;
  place-items: center;
  flex: none;
  width: 30px;
  height: 30px;
  color: var(--c-amber);
  background: rgba(217, 162, 108, 0.08);
  border: 1px solid rgba(217, 162, 108, 0.26);
  border-radius: 50%;
}

.ra-medal.ghost {
  color: var(--text-mute);
  background: transparent;
  border-color: rgba(197, 181, 154, 0.18);
}

.ra-body {
  min-width: 0;
}

.ra-item-head {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: baseline;
}

.ra-name {
  color: var(--c-amber);
  font-family: var(--font-display);
  font-size: 13px;
  letter-spacing: 0.04em;
}

.ra-winner {
  color: #e3d9ca;
  font-size: 11px;
  font-weight: 500;
}

.ra-reason {
  margin: 4px 0 0;
  color: var(--text-dim);
  font-size: 11px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.ra-list blockquote {
  margin: 6px 0 0;
  padding: 5px 8px;
  color: var(--text-mute);
  font-size: 10px;
  line-height: 1.6;
  overflow-wrap: anywhere;
  background: rgba(11, 13, 15, 0.38);
  border-left: 1px solid rgba(217, 162, 108, 0.3);
  border-radius: 0 3px 3px 0;
}

@media (max-width: 420px) {
  .round-awards {
    padding: 13px 14px 14px;
  }

  .ra-list li {
    padding: 9px;
  }

  .ra-medal {
    width: 26px;
    height: 26px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .round-awards * {
    animation: none !important;
    transition: none !important;
  }
}
</style>
