<script setup lang="ts">
import { computed, ref, watch } from "vue";
import BrandMark from "../components/BrandMark.vue";
import Icon from "../components/Icon.vue";
import HostBanter from "../components/HostBanter.vue";
import HostPersonaPicker from "../components/HostPersonaPicker.vue";
import { DEFAULT_PERSONA, personaById, type HostPersonaId } from "../components/hostPersonas";

const persona = ref<HostPersonaId>(DEFAULT_PERSONA);
const muted = ref(false);
const index = ref(0);
const at = ref("13:52");
const current = computed(() => personaById(persona.value));
const line = computed(() => current.value.banter[index.value % current.value.banter.length]);

watch(persona, () => {
  index.value = 0;
});

function trigger() {
  index.value += 1;
  at.value = new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
}
</script>

<template>
  <div class="hd-scene">
    <div class="hd-stage">
      <header class="hd-top">
        <BrandMark />
        <div class="hd-title">
          <span class="hd-kicker">HOST TONE · 前端预览</span>
          <b>主持人气质与主动插话</b>
        </div>
        <span class="hd-badge">不调用大模型</span>
      </header>

      <div class="hd-grid">
        <section class="panel hd-picker">
          <HostPersonaPicker v-model="persona" />
        </section>

        <section class="panel hd-feed">
          <header class="panel-head">
            <Icon name="chat" :size="14" /> 桌上的对话
            <span class="hd-count">演示</span>
            <label class="hd-mute">
              <input v-model="muted" type="checkbox" /> 静音插话
            </label>
          </header>

          <ul class="hd-chat">
            <li class="hd-talk">
              <span class="hd-avatar">雨</span>
              <div>
                <b>雨落书房</b>
                <p>我觉得灯是有人故意开的，为了引他回来。</p>
              </div>
            </li>
            <li class="hd-talk">
              <span class="hd-avatar">白</span>
              <div>
                <b>白瓷</b>
                <p>但刚才那个方向不是已经被否了吗？先看看时间线。</p>
              </div>
            </li>
            <li class="hd-talk">
              <span class="hd-avatar">第</span>
              <div>
                <b>第七封信</b>
                <p>先别急着结案，让汤再滚一会儿。</p>
              </div>
            </li>

            <li v-if="!muted" class="hd-banter-item">
              <HostBanter :persona="persona" :text="line" :at="at" @mute="muted = true" />
            </li>
            <li v-else class="hd-muted">
              <span>主持人插话已静音。</span>
              <button type="button" @click="muted = false">取消静音</button>
            </li>
          </ul>

          <footer class="hd-actions">
            <button type="button" class="hd-trigger" @click="trigger">模拟一次插话</button>
            <p>
              演示按钮代替服务端。真实触发：公开聊天到阈值后随机 15–25%，每 2–3 分钟最多一次，
              有待答问题时跳过，不计分。
            </p>
          </footer>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.hd-scene {
  min-height: 100vh;
  padding: 18px 24px 32px;
  color: var(--text);
  background: #07090a url("../assets/room-backdrop.png") center / cover fixed no-repeat;
}

.hd-scene::before {
  position: fixed;
  inset: 0;
  z-index: 0;
  content: "";
  pointer-events: none;
  background:
    radial-gradient(70% 55% at 40% 35%, rgba(0, 0, 0, 0.08), rgba(3, 4, 5, 0.7) 95%),
    linear-gradient(180deg, rgba(4, 5, 6, 0.25), rgba(4, 5, 6, 0.7));
}

.hd-stage {
  position: relative;
  z-index: 1;
  max-width: 1180px;
  margin: 0 auto;
}

.hd-top {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 18px;
  align-items: center;
  padding: 6px 0 18px;
}

.hd-title {
  display: grid;
  gap: 2px;
}

.hd-kicker {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 9px;
  letter-spacing: 0.22em;
}

.hd-title b {
  color: #ece2d2;
  font-family: var(--font-display);
  font-size: 19px;
  font-weight: 500;
  letter-spacing: 0.1em;
}

.hd-badge {
  margin-left: auto;
  padding: 4px 9px;
  color: var(--c-amber);
  font-size: 9.5px;
  letter-spacing: 0.08em;
  border: 1px solid rgba(217, 162, 108, 0.28);
  border-radius: 999px;
}

.hd-grid {
  display: grid;
  grid-template-columns: 460px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.hd-picker {
  padding: 14px 16px 16px;
}

.hd-feed {
  display: flex;
  flex-direction: column;
  min-height: 420px;
  max-height: calc(100vh - 110px);
  overflow: hidden;
}

.hd-count {
  color: var(--text-mute);
  font-family: var(--font-mono);
  font-size: 9px;
}

.hd-mute {
  display: flex;
  gap: 5px;
  align-items: center;
  margin-left: auto;
  color: var(--text-mute);
  font-size: 10px;
}

.hd-mute input {
  accent-color: var(--c-wine-lit);
}

.hd-chat {
  display: grid;
  gap: 4px;
  margin: 0;
  padding: 12px 14px 6px;
  overflow: auto;
  list-style: none;
}

.hd-talk {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 7px 2px;
}

.hd-avatar {
  display: grid;
  place-items: center;
  flex: none;
  width: 26px;
  height: 26px;
  color: var(--c-paper);
  font-family: var(--font-display);
  font-size: 11px;
  background: linear-gradient(160deg, #3a4048, #1b2024);
  border: 1px solid rgba(197, 181, 154, 0.2);
  border-radius: 50%;
}

.hd-talk b {
  display: block;
  margin-bottom: 2px;
  color: var(--c-paper);
  font-size: 10.5px;
  font-weight: 500;
}

.hd-talk p {
  margin: 0;
  color: var(--text-dim);
  font-size: 12px;
  line-height: 1.7;
}

.hd-banter-item {
  margin: 2px 0 4px;
}

.hd-muted {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 8px 2px;
  padding: 8px 10px;
  color: var(--text-mute);
  font-size: 10.5px;
  border: 1px dashed rgba(197, 181, 154, 0.14);
  border-radius: 4px;
}

.hd-muted button {
  padding: 0;
  color: var(--c-amber);
  font-size: 10.5px;
  background: transparent;
  border: 0;
}

.hd-actions {
  margin-top: auto;
  padding: 10px 14px 13px;
  border-top: 1px solid rgba(197, 181, 154, 0.1);
}

.hd-trigger {
  padding: 8px 12px;
  color: #f1e5d4;
  font-size: 11px;
  letter-spacing: 0.08em;
  background: #2a1212;
  border: 1px solid rgba(122, 22, 26, 0.9);
  border-radius: 3px;
}

.hd-trigger:hover {
  background: #3a1416;
}

.hd-actions p {
  margin: 8px 0 0;
  color: var(--text-mute);
  font-size: 9.5px;
  line-height: 1.65;
}

@media (max-width: 1000px) {
  .hd-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .hd-feed {
    max-height: none;
  }
}

@media (max-width: 760px) {
  .hd-scene {
    padding: 12px 12px 24px;
  }

  .hd-top {
    gap: 8px 12px;
  }

  .hd-title b {
    font-size: 16px;
  }

  .hd-badge {
    margin-left: 0;
  }

  .hd-actions p {
    font-size: 9px;
  }
}
</style>
