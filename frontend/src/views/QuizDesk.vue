<script setup lang="ts">
import { computed } from "vue";
import Icon from "../components/Icon.vue";
import BrandMark from "../components/BrandMark.vue";
import CoverArt from "../components/CoverArt.vue";
import type { GameState, Me } from "../types/game";

const props = defineProps<{
  state: GameState;
  me: Me;
  qa: Array<{ name: string; self: boolean; time: string; q: string; a: string }>;
  clues: Array<{ text: string; found: boolean }>;
}>();

const progress = 42;
const found = computed(() => props.clues.filter((c) => c.found).length);
const total = computed(() => props.clues.length);
const percent = computed(() => Math.round((found.value / total.value) * 100));

const checks = [
  { label: "关键信息", done: 3, all: 5 },
  { label: "核心动机", done: 0, all: 1 },
  { label: "事件顺序", done: 0, all: 1 },
  { label: "最终真相", done: 0, all: 1 },
];

const ring = computed(() => `conic-gradient(#c0453c 0 ${progress}%, rgba(197,181,154,.14) ${progress}% 100%)`);

const playerProgress: Record<string, number> = { u1: 42, u2: 38, u3: 27, u4: 40 };
</script>

<template>
  <div class="scene">
    <div class="vignette"></div>

    <div class="stage">
      <header class="topbar">
        <BrandMark />
        <nav class="nav">
          <button><Icon name="door" :size="15" /> 大厅</button>
          <button class="on"><Icon name="target" :size="15" /> 推理对局</button>
          <button><Icon name="archive" :size="15" /> 案件库</button>
          <button><Icon name="trophy" :size="15" /> 成就</button>
          <button><Icon name="gear" :size="15" /> 设置</button>
        </nav>
        <div class="meta">
          <button class="ico"><Icon name="bell" :size="16" /><span class="dot"></span></button>
          <div class="me">
            <div class="avatar">{{ me.name.slice(0, 1) }}</div>
            <div class="me-txt">
              <b>{{ me.name }}</b>
              <span>Lv.{{ me.level }}</span>
            </div>
          </div>
        </div>
      </header>

      <div class="grid">
        <!-- 左 -->
        <aside class="col-left">
          <section class="panel roomcard">
            <div class="rc-head">
              <span>推理对局 · 房间 #{{ state.room }}</span>
              <button class="ico"><Icon name="gear" :size="13" /></button>
            </div>
            <h2>经典海龟汤 · {{ state.players.length }}人局</h2>
            <div class="badges">
              <span class="tag wine"><i class="live"></i> 进行中</span>
              <span class="tag mute">第 2 / 3 轮</span>
              <span class="tag mute"><Icon name="clock" :size="11" /> 26:17</span>
            </div>
            <ol class="steps">
              <li class="done"><i><Icon name="check" :size="10" /></i>热身汤</li>
              <li class="now"><i>2</i>本轮汤面</li>
              <li><i>3</i>最终推理</li>
            </ol>
          </section>

          <section class="panel roster">
            <div class="panel-head"><Icon name="users" :size="14" /> 玩家 <span class="count">4/4</span></div>
            <ul>
              <li v-for="p in state.players" :key="p.id">
                <div class="avatar">{{ p.name.slice(0, 1) }}</div>
                <div class="p-body">
                  <div class="p-head">
                    <b>{{ p.name }}</b>
                    <span v-if="p.id === state.host" class="tag wine">房主</span>
                    <span v-if="p.id === me.id" class="me-flag">（我）</span>
                    <span class="dot-state" :class="{ off: !p.online }"></span>
                  </div>
                  <div class="p-bar"><span :style="{ width: (playerProgress[p.id] ?? 20) + '%' }"></span></div>
                  <small>推理进度 {{ playerProgress[p.id] ?? 20 }}%</small>
                </div>
                <button class="ico more">⋯</button>
              </li>
            </ul>
          </section>

          <section class="panel info">
            <div class="panel-head"><Icon name="help" :size="13" /> 本局信息</div>
            <dl>
              <div><dt>汤面难度</dt><dd><span class="tag wine">困难</span></dd></div>
              <div><dt>题材标签</dt><dd>{{ state.card?.flavor }}</dd></div>
              <div><dt>预计时长</dt><dd>30 - 45 分钟</dd></div>
            </dl>
          </section>
        </aside>

        <!-- 中：汤面纸 -->
        <main class="mid">
          <article class="sheet">
            <span class="clip"></span>
            <div class="sheet-inner">
              <span class="kicker">汤面</span>
              <h1>{{ state.card?.title }}</h1>
              <p class="body-text">{{ state.card?.surface }}</p>
              <p class="goal">
                <b>【目标】</b>通过提问获得「是 / 否 / 无关」等回答，还原事件的真实经过，揭开「汤底」。
              </p>
            </div>
            <figure class="polaroid">
              <CoverArt :tone="state.card?.tone" :seed="9" />
            </figure>
            <div class="draft">
              <span class="draft-label">推理草稿</span>
              <p class="draft-lines">
                浴缸、微笑、不敢回头 —— 这三件事之间一定有因果。<br />
                先把「为什么微笑」和「为什么活着」分开问。
              </p>
            </div>
            <span class="seal">汤<br />面</span>
            <div class="stains"></div>
          </article>

          <footer class="ask-bar">
            <div class="field big">
              <Icon name="chat" :size="15" class="dim" />
              <input placeholder="请输入你的问题（建议使用是 / 否问句，简洁明确）" />
              <span class="counter">0 / 100</span>
            </div>
            <div class="ask-actions">
              <button class="btn primary"><Icon name="help" :size="14" /> 提问 <kbd>Enter</kbd></button>
              <button class="btn"><Icon name="refresh" :size="14" /> 追问 <kbd>Shift + Enter</kbd></button>
              <button class="btn"><Icon name="bulb" :size="14" /> 使用提示（剩余 2 次）</button>
              <button class="btn primary submit">提交推理 <Icon name="chevronRight" :size="15" /></button>
            </div>
          </footer>
        </main>

        <!-- 右 -->
        <aside class="col-right">
          <section class="panel qa">
            <div class="tabs">
              <button class="on"><Icon name="chat" :size="13" /> 问答记录</button>
              <button><Icon name="users" :size="13" /> 玩家推理（0）</button>
            </div>
            <ul class="qalist">
              <li v-for="(item, i) in qa" :key="i">
                <div class="avatar">{{ item.name.slice(0, 1) }}</div>
                <div class="q-body">
                  <div class="q-head">
                    <b>{{ item.name }}</b>
                    <span v-if="item.self" class="self">我</span>
                    <span class="t">{{ item.time }}</span>
                  </div>
                  <p class="q">{{ item.q }}</p>
                  <div class="a-row">
                    <span class="judge"><Icon name="crown" :size="10" /> 主持人（AI 裁决）</span>
                    <span class="t">{{ item.time }}</span>
                  </div>
                  <span class="verdict" :class="item.a === '不是。' ? 'no' : item.a === '是。' ? 'yes' : 'mid'">{{ item.a }}</span>
                </div>
              </li>
            </ul>
          </section>

          <section class="panel progress">
            <div class="panel-head"><Icon name="target" :size="14" /> 我的推理进度</div>
            <div class="prog-body">
              <div class="ring" :style="{ background: ring }">
                <div class="ring-in"><b>{{ progress }}%</b></div>
              </div>
              <ul class="checks">
                <li v-for="c in checks" :key="c.label" :class="{ on: c.done > 0 }">
                  <i><Icon v-if="c.done > 0" name="check" :size="9" /></i>
                  {{ c.label }}（{{ c.done }}/{{ c.all }}）
                </li>
              </ul>
            </div>
            <div class="clue-head">
              <span><Icon name="key" :size="12" /> 线索发现</span>
              <span class="n">{{ found }} / {{ total }}</span>
            </div>
            <ul class="clues">
              <li v-for="(c, i) in clues" :key="i" :class="{ off: !c.found }">
                <Icon :name="c.found ? 'check' : 'lock'" :size="11" /> {{ c.text }}
              </li>
              <li class="more" v-if="percent < 100">…… 还有 {{ total - found }} 条未发现</li>
            </ul>
          </section>

          <section class="panel hintbox">
            <div class="panel-head"><Icon name="bulb" :size="13" /> 提示（剩余 2 次）<span class="spacer"></span><Icon name="help" :size="12" class="dim" /></div>
            <p>获取一个方向性提示，帮助你缩小推理范围。</p>
            <button class="btn wide">使用提示</button>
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
  background: radial-gradient(85% 68% at 45% 30%, rgba(0,0,0,.10), rgba(3,4,5,.66) 95%);
  pointer-events: none;
}
.stage {
  position: relative; z-index: 1;
  height: 100vh; max-width: 1660px; margin: 0 auto;
  padding: 0 24px 16px;
  display: flex; flex-direction: column;
}

/* topbar */
.topbar { height: 64px; display: flex; align-items: center; gap: 30px; flex: none; }
.nav { display: flex; gap: 2px; }
.nav button { display: flex; align-items: center; gap: 6px; padding: 8px 12px; border-radius: 8px; font-size: 13px; color: var(--text-dim); }
.nav button:hover { color: var(--text); background: rgba(197,181,154,.06); }
.nav button.on { color: #f0e6d6; background: rgba(122,22,26,.26); box-shadow: inset 0 -2px 0 var(--c-wine-lit); }
.meta { margin-left: auto; display: flex; align-items: center; gap: 16px; }
.ico { position: relative; color: var(--text-dim); padding: 6px; border-radius: 6px; }
.ico:hover { color: var(--text); background: rgba(197,181,154,.07); }
.dot { position: absolute; right: 5px; top: 5px; width: 5px; height: 5px; border-radius: 50%; background: #c0453c; }
.me { display: flex; align-items: center; gap: 9px; padding-left: 16px; border-left: 1px solid var(--line); }
.me .avatar { width: 32px; height: 32px; font-size: 12px; }
.me-txt { display: flex; flex-direction: column; line-height: 1.3; }
.me-txt b { font-size: 12px; font-weight: 500; color: #ded5c5; max-width: 96px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.me-txt span { font-size: 10px; color: var(--c-paper); }

.grid { flex: 1; min-height: 0; display: grid; grid-template-columns: 288px minmax(0,1fr) 332px; gap: 18px; }
.col-left, .col-right { display: flex; flex-direction: column; gap: 14px; min-height: 0; overflow: hidden; }

/* 左 */
.roomcard { padding: 12px 16px 14px; }
.rc-head { display: flex; align-items: center; justify-content: space-between; font-size: 11px; color: var(--c-paper); letter-spacing: .08em; }
.roomcard h2 { font-size: 18px; letter-spacing: .08em; color: #f0e6d6; margin: 8px 0 10px; }
.badges { display: flex; gap: 6px; flex-wrap: wrap; }
.tag .live { width: 5px; height: 5px; border-radius: 50%; background: #e0705f; box-shadow: 0 0 6px #e0705f; }
.steps { display: flex; align-items: center; margin-top: 14px; position: relative; }
.steps::before { content: ""; position: absolute; left: 12px; right: 34%; top: 11px; height: 1px; background: rgba(197,181,154,.2); }
.steps li { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 5px; font-size: 10.5px; color: var(--text-mute); position: relative; z-index: 1; }
.steps i {
  width: 22px; height: 22px; border-radius: 50%;
  display: grid; place-items: center;
  font-family: var(--font-mono); font-size: 10px; font-style: normal;
  background: #0e1214; border: 1px solid rgba(197,181,154,.25); color: var(--text-mute);
}
.steps li.done i { color: #9ed4b3; border-color: rgba(78,155,107,.5); }
.steps li.now { color: #f0e6d6; }
.steps li.now i { background: linear-gradient(180deg, var(--c-wine-lit), var(--c-wine)); border-color: rgba(217,162,108,.6); color: #f6ece0; box-shadow: 0 0 14px rgba(166,42,47,.5); }

.roster { flex: none; }
.roster ul { padding: 6px 10px 10px; }
.roster li { display: flex; align-items: flex-start; gap: 9px; padding: 7px 6px; border-radius: 9px; }
.roster li:hover { background: rgba(197,181,154,.05); }
.roster .avatar { width: 32px; height: 32px; font-size: 12px; margin-top: 2px; }
.p-body { flex: 1; min-width: 0; }
.p-head { display: flex; align-items: center; gap: 5px; }
.p-head b { font-size: 12.5px; font-weight: 500; color: #ded5c5; }
.p-head .tag { font-size: 9.5px; padding: 0 4px; }
.me-flag { font-size: 10px; color: var(--text-mute); }
.dot-state { width: 5px; height: 5px; border-radius: 50%; background: #6fbf8b; margin-left: auto; }
.dot-state.off { background: #6b665c; }
.p-bar { height: 2px; border-radius: 1px; background: rgba(197,181,154,.14); margin: 6px 0 3px; overflow: hidden; }
.p-bar span { display: block; height: 100%; background: linear-gradient(90deg, rgba(166,42,47,.6), #c0453c); }
.p-body small { font-size: 10px; color: var(--text-mute); }
.ico.more { color: var(--text-mute); font-size: 12px; letter-spacing: 1px; }

.info dl { padding: 8px 16px 12px; display: flex; flex-direction: column; gap: 7px; }
.info dl > div { display: flex; align-items: center; justify-content: space-between; font-size: 11px; }
.info dt { color: var(--text-mute); }
.info dd { margin: 0; color: #c6beb0; text-align: right; }

/* 中：汤面纸 */
.mid { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.sheet {
  position: relative;
  flex: 1; min-height: 0;
  padding: 34px 52px 40px 44px;
  border-radius: 4px;
  background:
    radial-gradient(120% 80% at 20% 0%, rgba(255,246,225,.08), transparent 55%),
    linear-gradient(168deg, #cdc0a2 0%, #bcae8e 45%, #a3947a 100%);
  box-shadow: 0 30px 70px rgba(0,0,0,.65), inset 0 0 0 1px rgba(120,100,70,.3), inset 0 0 80px rgba(120,96,60,.25);
  overflow: hidden;
  transform: rotate(-.15deg);
}
.draft {
  position: absolute; left: 44px; right: 268px; bottom: 40px;
  padding: 14px 18px; border: 1px dashed rgba(90,70,40,.4); border-radius: 3px;
}
.draft-label { font-size: 10.5px; letter-spacing: .28em; color: #8c2f28; }
.draft-lines { margin-top: 8px; font-size: 12.5px; line-height: 2; color: #5c4a33; font-family: var(--font-display); }
.seal {
  position: absolute; right: 262px; bottom: 44px;
  width: 54px; height: 54px;
  display: grid; place-items: center; text-align: center;
  font-family: var(--font-display); font-size: 15px; line-height: 1.25; letter-spacing: 0;
  color: rgba(150, 30, 30, .78);
  border: 2px solid rgba(150, 30, 30, .6);
  border-radius: 4px; transform: rotate(-8deg);
  opacity: .8;
}
.stains {
  position: absolute; inset: 0; pointer-events: none;
  background:
    radial-gradient(28% 22% at 12% 88%, rgba(122,44,28,.14), transparent 70%),
    radial-gradient(18% 14% at 78% 12%, rgba(122,80,30,.12), transparent 70%),
    repeating-linear-gradient(0deg, rgba(90,70,40,.03) 0 2px, transparent 2px 4px);
}
.clip {
  position: absolute; left: 50%; top: -8px; width: 74px; height: 26px; margin-left: -37px;
  border-radius: 3px;
  background: linear-gradient(180deg, #6b6b6b, #3a3a3a);
  box-shadow: 0 3px 8px rgba(0,0,0,.5);
}
.clip::after {
  content: ""; position: absolute; left: 8px; right: 8px; top: 9px; height: 2px;
  background: rgba(255,255,255,.25); border-radius: 1px;
}
.sheet-inner { position: relative; z-index: 1; max-width: 74%; }
.kicker {
  display: inline-block; padding: 1px 8px; margin-bottom: 8px;
  font-size: 10.5px; letter-spacing: .3em; color: #f3e6d6;
  background: rgba(140,26,30,.85); border-radius: 2px;
}
.sheet h1 { font-size: 38px; letter-spacing: .1em; color: #1d170e; margin-bottom: 18px; text-shadow: 0 1px 0 rgba(255,250,235,.5); }
.body-text { font-size: 14.5px; line-height: 2.15; color: #2e2517; letter-spacing: .02em; white-space: pre-line; }
.goal { margin-top: 22px; padding-top: 14px; border-top: 1px dashed rgba(90,70,40,.35); font-size: 12.5px; line-height: 1.9; color: #5a4630; }
.goal b { color: #8c2f28; }
.polaroid {
  position: absolute; right: 34px; top: 74px; margin: 0;
  width: 200px; aspect-ratio: 4/4.6;
  padding: 7px 7px 26px;
  background: linear-gradient(165deg, #e6dcc4, #cdbfa0);
  box-shadow: 0 14px 30px rgba(0,0,0,.5);
  transform: rotate(2.2deg);
  z-index: 2;
}

/* 底部提问条 */
.ask-bar { flex: none; display: flex; flex-direction: column; gap: 10px; }
.field.big { padding: 11px 14px; }
.counter { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-mute); }
.ask-actions { display: flex; gap: 10px; }
.ask-actions .btn { flex: 1; padding: 10px 10px; font-size: 12.5px; white-space: nowrap; }
.ask-actions kbd {
  font-family: var(--font-mono); font-size: 9.5px; padding: 1px 5px;
  border-radius: 3px; border: 1px solid rgba(255,255,255,.18); opacity: .7;
}
.btn.submit { flex: 1.2; letter-spacing: .08em; }

/* 右 */
.qa { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.tabs { display: flex; gap: 16px; padding: 0 14px; border-bottom: 1px solid var(--line); }
.tabs button { display: flex; align-items: center; gap: 5px; padding: 10px 0; font-size: 11.5px; color: var(--text-mute); border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tabs button.on { color: #f0e6d6; border-color: var(--c-wine-lit); }
.qalist { flex: 1; overflow: auto; padding: 10px 14px; display: flex; flex-direction: column; gap: 12px; }
.qalist li { display: flex; gap: 8px; }
.qalist .avatar { width: 26px; height: 26px; font-size: 10.5px; }
.q-body { min-width: 0; flex: 1; }
.q-head { display: flex; align-items: center; gap: 5px; margin-bottom: 4px; }
.q-head b { font-size: 11px; color: #cfc7b8; font-weight: 500; }
.q-head .self { font-size: 9.5px; padding: 0 4px; border-radius: 3px; background: rgba(122,22,26,.4); color: #e6b0ac; }
.q-head .t { margin-left: auto; font-family: var(--font-mono); font-size: 9.5px; color: var(--text-mute); }
.q { font-size: 11.5px; line-height: 1.65; color: #b3aca0; }
.a-row { display: flex; align-items: center; gap: 6px; margin: 7px 0 4px; }
.judge { display: flex; align-items: center; gap: 3px; font-size: 10px; color: #a9987d; }
.a-row .t { font-family: var(--font-mono); font-size: 9.5px; color: var(--text-mute); }
.verdict {
  display: inline-block; padding: 2px 10px; border-radius: 4px;
  font-size: 11.5px; letter-spacing: .06em;
  background: rgba(197,181,154,.08); border: 1px solid rgba(197,181,154,.2); color: #cdc5b6;
}
.verdict.yes { color: #9ed4b3; border-color: rgba(78,155,107,.42); background: rgba(78,155,107,.12); }
.verdict.no { color: #e39b95; border-color: rgba(184,72,72,.42); background: rgba(184,72,72,.12); }

.progress { flex: none; }
.prog-body { display: flex; align-items: center; gap: 16px; padding: 12px 16px 8px; }
.ring { width: 78px; height: 78px; border-radius: 50%; display: grid; place-items: center; flex: none; }
.ring-in {
  width: 62px; height: 62px; border-radius: 50%;
  background: #0d1113; display: grid; place-items: center;
  font-family: var(--font-mono); font-size: 17px; color: #f0dcc0;
}
.checks { display: flex; flex-direction: column; gap: 6px; font-size: 10.5px; color: var(--text-mute); }
.checks li { display: flex; align-items: center; gap: 6px; }
.checks li i {
  width: 13px; height: 13px; border-radius: 3px; flex: none;
  border: 1px solid rgba(197,181,154,.25); display: grid; place-items: center;
}
.checks li.on { color: #b8b1a3; }
.checks li.on i { background: rgba(78,155,107,.2); border-color: rgba(78,155,107,.5); color: #9ed4b3; }
.clue-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 16px 6px; border-top: 1px dashed rgba(197,181,154,.12);
  font-size: 11px; color: var(--c-paper);
}
.clue-head span { display: flex; align-items: center; gap: 5px; }
.clue-head .n { font-family: var(--font-mono); color: var(--text-mute); }
.clues { padding: 0 16px 12px; display: flex; flex-direction: column; gap: 4px; font-size: 11px; }
.clues li { display: flex; align-items: center; gap: 6px; color: #b8b1a3; }
.clues li.off { color: #5f5a52; }
.clues li.more { color: var(--text-mute); font-style: italic; }

.hintbox { flex: none; padding-bottom: 12px; }
.hintbox p { padding: 8px 16px 10px; font-size: 11px; line-height: 1.7; color: var(--text-mute); }
.btn.wide { margin: 0 16px; padding: 9px; font-size: 12px; }
</style>
