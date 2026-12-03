<script setup lang="ts">
import { computed } from "vue";
import Icon from "../components/Icon.vue";
import BrandMark from "../components/BrandMark.vue";
import CoverArt from "../components/CoverArt.vue";
import type { ClueRow, GameState } from "../types/game";
import { surfaceText } from "../lib/format";

const props = defineProps<{
  state: GameState;
  talk: Array<{ id: string; name: string; time: string; text: string }>;
}>();

const emit = defineEmits<{ (e: "open-clues" | "end" | "vote" | "speak"): void }>();

const cards = computed(() => props.state.table?.cards ?? { confirmed: [], excluded: [], pending: [] });
const seated = computed(() =>
  (props.state.table?.members ?? []).map((id) => props.state.players.find((p) => p.id === id)).filter(Boolean)
);

const columns = [
  { key: "confirmed" as const, title: "已确认", icon: "check", tone: "ok" },
  { key: "excluded" as const, title: "已排除", icon: "x", tone: "danger" },
  { key: "pending" as const, title: "待验证", icon: "help", tone: "warn" },
];

const countdown = "28:37";
const progress = 62;

const shortLabel = (c: ClueRow) => (c.label || c.q).slice(0, 18);
</script>

<template>
  <div class="scene">
    <div class="vignette"></div>

    <div class="stage">
      <header class="topbar">
        <BrandMark />
        <nav class="nav">
          <button><Icon name="home" :size="15" /> 大厅</button>
          <button class="on"><Icon name="table" :size="15" /> 推理桌</button>
          <button><Icon name="archive" :size="15" /> 档案</button>
          <button><Icon name="gear" :size="15" /> 设置</button>
        </nav>
        <div class="meta">
          <span class="tag wine">18+</span>
          <span>心理惊悚 / 联机推理</span>
        </div>
        <div class="acts">
          <button class="ico"><Icon name="bell" :size="16" /></button>
          <button class="ico"><Icon name="users" :size="16" /></button>
          <button class="ico"><Icon name="door" :size="16" /></button>
        </div>
      </header>

      <div class="grid">
        <!-- 左 -->
        <aside class="col-left">
          <section class="panel brief">
            <div class="brief-head">
              <span class="eyebrow">当前汤题</span>
              <span class="no">No.{{ state.round_id.replace('r-', '') }}</span>
            </div>
            <h2>{{ state.card?.title }}</h2>
            <p class="surface">{{ surfaceText(state.card) }}</p>
            <dl class="attrs">
              <div>
                <dt><Icon name="star" :size="12" /> 难度</dt>
                <dd class="stars"><i v-for="n in 5" :key="n" :class="{ lit: n <= (state.card?.difficulty ?? 0) }"></i></dd>
              </div>
              <div>
                <dt><Icon name="key" :size="12" /> 标签</dt>
                <dd>{{ state.card?.flavor }}</dd>
              </div>
            </dl>
          </section>

          <section class="panel timer">
            <div class="timer-label">讨论倒计时</div>
            <div class="timer-value">{{ countdown }}</div>
            <div class="bar"><span :style="{ width: progress + '%' }"></span></div>
          </section>

          <section class="panel flow">
            <div class="panel-head"><Icon name="sliders" :size="14" /> 阶段流程</div>
            <ol>
              <li class="now"><i></i>自由讨论（当前）</li>
              <li><i></i>投票推理</li>
              <li><i></i>公布真相</li>
            </ol>
          </section>
        </aside>

        <!-- 中：桌面 -->
        <main class="desk">
          <ul class="seats-top">
            <li v-for="p in seated" :key="p!.id" :class="{ host: p!.id === state.host }">
              <div class="avatar">{{ p!.name.slice(0, 1) }}</div>
              <span class="plate"><Icon v-if="p!.id === state.host" name="crown" :size="10" /> {{ p!.name }}</span>
            </li>
          </ul>

          <div class="board">
            <section v-for="c in columns" :key="c.key" class="col" :class="c.key">
              <header>
                <Icon :name="c.icon" :size="13" />
                {{ c.title }}
                <span class="n">{{ cards[c.key].length }}</span>
              </header>
              <ul class="cardlist">
                <li v-for="card in cards[c.key]" :key="card.seq" class="paper">
                  <div class="thumb"><CoverArt :tone="state.card?.tone" :seed="card.seq" /></div>
                  <p>{{ shortLabel(card) }}</p>
                  <span v-if="c.key === 'excluded'" class="strike"></span>
                </li>
              </ul>
            </section>
          </div>

          <footer class="desk-actions">
            <button class="btn primary" @click="emit('speak')"><Icon name="mic" :size="15" /> 发言</button>
            <button class="btn" @click="emit('vote')"><Icon name="vote" :size="15" /> 投票</button>
            <button class="btn" @click="emit('open-clues')"><Icon name="search" :size="15" /> 查看线索</button>
            <button class="btn danger" @click="emit('end')"><Icon name="door" :size="15" /> 结束讨论</button>
          </footer>
        </main>

        <!-- 右 -->
        <aside class="col-right">
          <section class="panel log">
            <div class="tabs">
              <button class="on"><Icon name="chat" :size="13" /> 讨论记录</button>
              <button><Icon name="users" :size="13" /> 发言队列（{{ state.players.length }}）</button>
            </div>
            <ul class="talks">
              <li v-for="(t, i) in talk" :key="i" :class="{ host: t.name === '主持人' }">
                <div class="avatar">{{ t.name.slice(0, 1) }}</div>
                <div class="body">
                  <div class="head">
                    <b>{{ t.name }}</b>
                    <Icon v-if="t.name === '主持人'" name="crown" :size="10" class="crown" />
                    <span class="t">{{ t.time }}</span>
                  </div>
                  <p>{{ t.text }}</p>
                </div>
              </li>
            </ul>
            <div class="composer">
              <div class="field">
                <Icon name="smile" :size="14" class="dim" />
                <input placeholder="输入讨论内容…" />
                <button class="send"><Icon name="send" :size="13" /></button>
              </div>
            </div>
          </section>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.scene {
  position: relative;
  min-height: 100vh;
  background: #07090a url("../assets/room-backdrop.png") center / cover no-repeat;
  overflow: hidden;
}
/* 台灯暖光：浮在最上层但不挡交互，给整屏一点"桌面被照亮"的温度 */
.scene::after {
  content: "";
  position: absolute; inset: 0;
  pointer-events: none;
  z-index: 2;
  background: radial-gradient(44% 40% at 46% 66%, rgba(222, 166, 108, 0.13), rgba(140, 90, 50, 0.04) 55%, transparent 78%);
  mix-blend-mode: screen;
}
.vignette {
  position: absolute; inset: 0;
  background: radial-gradient(88% 72% at 50% 32%, rgba(0,0,0,.10), rgba(3,4,5,.64) 95%);
  pointer-events: none;
}
.stage {
  position: relative; z-index: 1;
  height: 100vh; max-width: 1640px; margin: 0 auto;
  padding: 0 24px 16px;
  display: flex; flex-direction: column;
}

.topbar { height: 64px; display: flex; align-items: center; gap: 30px; flex: none; }
.nav { display: flex; gap: 2px; }
.nav button {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 12px; border-radius: 8px; font-size: 13px; color: var(--text-dim);
}
.nav button:hover { color: var(--text); background: rgba(197,181,154,.06); }
.nav button.on { color: #f0e6d6; background: rgba(122,22,26,.28); box-shadow: inset 0 -2px 0 var(--c-wine-lit); }
.meta { margin-left: auto; display: flex; align-items: center; gap: 8px; font-size: 11px; color: var(--text-mute); letter-spacing: .06em; }
.acts { display: flex; gap: 2px; padding-left: 14px; border-left: 1px solid var(--line); }
.ico { color: var(--text-dim); padding: 6px; border-radius: 6px; }
.ico:hover { color: var(--text); background: rgba(197,181,154,.07); }

.grid {
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: 300px minmax(0,1fr) 344px; gap: 18px;
}
.col-left, .col-right { display: flex; flex-direction: column; gap: 14px; min-height: 0; }

/* ---- 左栏 ---- */
.brief { padding: 16px 18px 14px; }
.brief-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px; }
.eyebrow { font-size: 11px; color: var(--c-paper); letter-spacing: .18em; }
.no { font-family: var(--font-mono); font-size: 11px; color: var(--text-mute); }
.brief h2 { font-size: 24px; letter-spacing: .1em; color: #f2e8d8; margin-bottom: 10px; }
.surface {
  font-size: 12px; line-height: 1.9; color: #a9a294;
  display: -webkit-box; -webkit-line-clamp: 5; -webkit-box-orient: vertical; overflow: hidden;
}
.attrs { margin: 12px 0 0; padding-top: 10px; border-top: 1px dashed rgba(197,181,154,.12); display: flex; flex-direction: column; gap: 8px; }
.attrs > div { display: flex; align-items: center; gap: 12px; }
.attrs dt { display: flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-mute); width: 48px; flex: none; }
.attrs dd { margin: 0; font-size: 11.5px; color: #c6beb0; }
.stars { display: flex; gap: 3px; }
.stars i { width: 7px; height: 7px; border-radius: 50%; background: rgba(197,181,154,.2); }
.stars i.lit { background: var(--c-wine-lit); box-shadow: 0 0 6px rgba(166,42,47,.85); }

.timer { padding: 14px 18px 16px; text-align: left; }
.timer-label { font-size: 11px; color: var(--text-mute); letter-spacing: .14em; }
.timer-value {
  font-family: var(--font-mono); font-size: 40px; letter-spacing: .04em;
  color: #e0a3a0; text-shadow: 0 0 24px rgba(184,72,72,.5);
  line-height: 1.15;
}
.bar { height: 3px; border-radius: 2px; background: rgba(197,181,154,.14); overflow: hidden; margin-top: 6px; }
.bar span { display: block; height: 100%; background: linear-gradient(90deg, rgba(166,42,47,.5), #c0453c); }

.flow ol { padding: 10px 18px 14px; display: flex; flex-direction: column; gap: 10px; }
.flow li { display: flex; align-items: center; gap: 9px; font-size: 12px; color: var(--text-mute); }
.flow li i { width: 8px; height: 8px; border-radius: 50%; border: 1px solid rgba(197,181,154,.35); flex: none; }
.flow li.now { color: #f0e6d6; }
.flow li.now i { background: var(--c-wine-lit); border-color: #c0453c; box-shadow: 0 0 10px rgba(192,69,60,.9); }

/* ---- 中：桌面 ---- */
.desk { display: flex; flex-direction: column; min-height: 0; }
.seats-top { display: flex; justify-content: center; gap: 26px; padding: 0 0 10px; flex: none; }
.seats-top li { display: flex; flex-direction: column; align-items: center; gap: 5px; }
.seats-top .avatar {
  width: 44px; height: 44px; font-size: 14px;
  box-shadow: 0 6px 18px rgba(0,0,0,.6);
  filter: brightness(.75) contrast(1.05);
}
.seats-top .plate {
  display: flex; align-items: center; gap: 4px;
  padding: 1px 9px; border-radius: 4px;
  font-size: 10.5px; color: #cfc7b8;
  background: rgba(11,13,15,.8); border: 1px solid var(--line);
  white-space: nowrap;
}
.seats-top li.host .plate { border-color: rgba(217,162,108,.5); color: #efd9ae; background: rgba(122,22,26,.55); }

.board {
  flex: 1; min-height: 0;
  display: grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap: 14px;
  padding: 16px;
  border-radius: var(--r-lg);
  background:
    radial-gradient(120% 90% at 50% 0%, rgba(120,86,52,.18), transparent 60%),
    linear-gradient(180deg, rgba(30,26,20,.55), rgba(10,9,8,.72));
  border: 1px solid rgba(197,181,154,.12);
  box-shadow: inset 0 0 90px rgba(0,0,0,.7), 0 30px 60px rgba(0,0,0,.5);
  position: relative;
}
.board::before {
  content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
  background: repeating-linear-gradient(90deg, rgba(197,181,154,.03) 0 1px, transparent 1px 46px);
  opacity: .5;
}
.col { display: flex; flex-direction: column; min-height: 0; }
.col > header {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 4px 9px; font-size: 12.5px; letter-spacing: .08em;
  border-bottom: 1px solid rgba(197,181,154,.14); margin-bottom: 10px;
}
.col.confirmed > header { color: #9ed4b3; }
.col.excluded > header { color: #e39b95; }
.col.pending > header { color: #e8c98d; }
.col > header .n { margin-left: auto; font-family: var(--font-mono); font-size: 10.5px; opacity: .7; }
.cardlist { flex: 1; overflow: auto; display: flex; flex-direction: column; justify-content: center; gap: 11px; padding: 4px 2px 4px 0; }
.paper {
  position: relative;
  display: grid; grid-template-columns: 62px minmax(0,1fr); gap: 10px;
  padding: 8px;
  border-radius: 3px;
  background: linear-gradient(165deg, #d4c8ad 0%, #c2b393 55%, #ab9c80 100%);
  box-shadow: 0 6px 16px rgba(0,0,0,.55), inset 0 0 0 1px rgba(120,100,70,.25);
  color: #2b241a;
  transform: rotate(-.5deg);
  transition: transform .18s, box-shadow .18s;
}
.paper:nth-child(2n) { transform: rotate(.7deg); }
.paper:hover { transform: rotate(0) translateY(-2px); box-shadow: 0 10px 24px rgba(0,0,0,.6); }
.paper .thumb { border-radius: 2px; overflow: hidden; aspect-ratio: 1; background: #0d1113; filter: brightness(1.35); }
.paper p { font-size: 12px; line-height: 1.55; align-self: center; color: #2f271c; }
.paper .strike {
  position: absolute; left: 78px; right: 10px; top: 50%; height: 1.5px;
  background: rgba(150,26,30,.75); transform: rotate(-3deg);
  box-shadow: 0 0 4px rgba(150,26,30,.5);
}

.desk-actions { display: flex; gap: 12px; padding-top: 14px; flex: none; }
.desk-actions .btn { flex: 1; padding: 11px; font-size: 13px; letter-spacing: .06em; }
.btn.danger { border-color: rgba(184,72,72,.45); color: #e39b95; background: rgba(122,22,26,.2); }
.btn.danger:hover { background: rgba(122,22,26,.32); border-color: rgba(184,72,72,.7); }

/* ---- 右：讨论 ---- */
.log { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.tabs { display: flex; gap: 18px; padding: 0 16px; border-bottom: 1px solid var(--line); }
.tabs button { display: flex; align-items: center; gap: 5px; padding: 11px 0; font-size: 12px; color: var(--text-mute); border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tabs button.on { color: #f0e6d6; border-color: var(--c-wine-lit); }
.talks { flex: 1; overflow: auto; padding: 12px 14px; display: flex; flex-direction: column; gap: 14px; }
.talks li { display: flex; gap: 9px; }
.talks .avatar { width: 28px; height: 28px; font-size: 11px; }
.talks li.host .avatar { border-color: rgba(217,162,108,.55); }
.talks .body { min-width: 0; }
.talks .head { display: flex; align-items: center; gap: 6px; margin-bottom: 3px; }
.talks .head b { font-size: 11.5px; color: #cfc7b8; font-weight: 500; }
.talks .crown { color: #e0c48c; }
.talks .t { margin-left: auto; font-family: var(--font-mono); font-size: 10px; color: var(--text-mute); }
.talks p {
  font-size: 12px; line-height: 1.75; color: #a9a294;
  padding: 8px 11px; border-radius: 3px 10px 10px 10px;
  background: rgba(43,50,56,.45); border: 1px solid rgba(197,181,154,.09);
}
.talks li.host p { background: rgba(122,22,26,.22); border-color: rgba(166,42,47,.35); color: #d8c6bb; }
.composer { padding: 8px 14px 14px; border-top: 1px solid var(--line); }
.composer .field { padding: 6px 10px; }
.send {
  width: 26px; height: 26px; border-radius: 6px; flex: none;
  display: grid; place-items: center;
  background: linear-gradient(180deg, var(--c-wine-lit), var(--c-wine));
  color: #f6ece0; border: 1px solid rgba(217,162,108,.35);
}
</style>
