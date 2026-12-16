<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { send } from "../store";
import { filmSound } from "../lib/filmSound";
import type { FilmState, PuzzleCard } from "../types/game";
import Icon from "./Icon.vue";
import PuzzleCover from "./PuzzleCover.vue";

const props = defineProps<{ film: FilmState; card: PuzzleCard; round: string; canPlay: boolean; canAsk: boolean }>();
const emit = defineEmits<{ ask: [text: string] }>();
const screen = ref<HTMLDialogElement>();
const opened = ref(false);
const frame = ref(0);
const saved = ref<number | null>(null);
const split = ref(50);
const step = computed(() => props.film.found.length);
const sound = ref(false);
const supported = typeof AudioContext !== "undefined";
let fx: ReturnType<typeof filmSound> | undefined;
function mute() {
  fx?.close();
  fx = undefined;
  sound.value = false;
}
onBeforeUnmount(mute);
function toggleSound() {
  if (sound.value) return mute();
  fx = filmSound(props.card.id);
  sound.value = true;
  fx.play(frame.value);
}
function move(n: number) {
  frame.value = n;
  fx?.play(n);
}
function pick(picks: number[]) {
  if (props.canPlay) send({ type: "inspect_film", round_id: props.round, step: step.value, picks });
}
const comparing = computed(() => saved.value !== null && saved.value !== frame.value);
const pair = computed(() => [saved.value ?? -1, frame.value].sort((a,b) => a-b));
const missed = computed(() => props.film.missed.find(m => m.picks.join() === pair.value.join()));
function pin() {
  if (comparing.value) pick(pair.value);
  else saved.value = saved.value === null ? frame.value : null;
}
watch(step, () => {
  saved.value = null;
  split.value = 50;
  if (step.value === 3) frame.value = 3;
  fx?.play(frame.value, true);
});
function ask() {
  screen.value?.close();
  emit("ask", props.film.question);
}
</script>

<template>
  <button type="button" class="still" @click="opened = true; screen?.showModal()" aria-label="打开现场回放">
    <PuzzleCover :card="card" :resolution="960" :frame="step === 3 ? 3 : 0" />
    <span class="caption"><span><Icon name="eye" /> 现场回放</span>
      <b>{{ step === 3 ? '查看发现' : step ? '接着查' : '对照底片' }} · {{ step }}/3 <Icon name="chevronRight" /></b>
    </span>
  </button>
  <dialog ref="screen" aria-label="现场回放" @close="mute(); opened = false" @click.self="screen?.close()">
    <section v-if="opened">
      <header>
        <h2>{{ card.title }}</h2>
        <small>现场回放 · {{ step }}/3</small>
        <button v-if="supported" type="button" class="sound" :aria-pressed="sound" @click="toggleSound">
          <Icon name="bell" :size="15" />{{ sound ? "关闭声音" : "听现场" }}
        </button>
        <button type="button" class="close" aria-label="关闭回放" @click="screen?.close()"><Icon name="x" /></button>
      </header>
      <div class="viewer">
        <div class="screen">
          <PuzzleCover :card="card" :resolution="1120" :frame="frame"/>
          <template v-if="comparing && saved !== null">
            <PuzzleCover class="overlay" :card="card" :resolution="1120" :frame="saved"
              :style="{ clipPath: 'inset(0 ' + (100-split) + '% 0 0)' }" />
            <div class="divider" :style="{left: split+'%'}"><b>‹ ›</b></div>
            <input v-model.number="split" type="range" min="0" max="100" aria-label="拖动对照两格底片"/>
            <span class="left">{{ film.frames[saved] }}</span>
          </template>
          <span class="right">{{ film.frames[frame] }}</span>
        </div>
        <nav aria-label="底片">
          <button v-for="(label, i) in film.frames" :key="i" :aria-pressed="frame === i" :class="{ pinned: saved === i }"
            @click="move(i)" :aria-label="label + (saved === i ? '，已夹住' : '')">
            <PuzzleCover :card="card" :resolution="224" :frame="i" />
            <span><Icon v-if="saved === i" name="paperclip" :size="14" />{{ label }}</span>
          </button>
        </nav>
        <p class="description" aria-live="polite">{{ film.descriptions[frame] }}</p>
      </div>
      <div class="task" aria-live="polite">
        <h3>{{ film.task || "回放结束，回桌验证你的推断" }}</h3>
        <template v-if="step < 2">
          <p v-if="missed" class="mistake">{{ missed.note }}</p>
          <p v-else>{{ comparing ? '左右滑动画面，核对两格的差别。' : saved === null ? '选一格夹住，再翻到另一格。全桌共享发现，不扣问数。' : '点另一格底片，叠在一起看。' }}</p>
          <div v-if="canPlay" class="actions">
            <button v-if="comparing" class="btn" @click="saved = null; split = 50">松开夹子</button>
            <button class="btn btn-primary" :disabled="!!missed" @click="pin">
              <Icon :name="comparing ? 'search' : 'paperclip'" :size="16" />
              {{ comparing ? (missed ? '已排除' : '核对这两格') : saved === null ? '夹住这一格' : '松开夹子' }}
            </button>
          </div>
        </template>
        <template v-if="step === 2">
          <p class="mistake" v-if="film.missed.length">{{ film.missed.at(-1)?.note }}</p>
          <div class="actions">
            <button v-for="(label,i) in film.choices" :key="label" type="button" class="btn"
              :disabled="!canPlay || film.missed.some(m => m.picks[0] === i)" @click="pick([i])">{{ label }}</button>
          </div>
        </template>
        <p v-if="!canPlay && step < 3">当前只能翻看，无法提交。</p>
        <ol>
          <li v-for="(item,i) in film.found" :key="i">
            <strong>{{ item.name }}</strong> {{ item.note }}
          </li>
        </ol>
        <div v-if="step === 3 && canAsk" class="follow">
          <span>{{ film.question }}</span>
          <button class="btn btn-primary" @click="ask">填入提问框</button>
        </div>
      </div>
    </section>
  </dialog>
</template>

<style scoped>
.still { position: relative; width: 100%; height: clamp(153px, 23vh, 245px); padding: 0; border: 1px solid var(--line-strong); border-radius: 3px; overflow: hidden; }
.caption, .caption > *, header, .sound, .close, nav span, .actions, .follow { display: flex; align-items: center; gap: 8px; }
.caption { position: absolute; inset: auto 0 0; justify-content: space-between; color: var(--text); background: linear-gradient(transparent, var(--c-ink)); padding: 42px 16px 12px; }
.caption > span { font: 600 18px var(--font-display); letter-spacing: .12em; }
.caption b { font-size: 12px; color: var(--c-paper); }
.still:hover b { color: var(--c-amber); }
button:focus-visible, input:focus-visible { outline: 2px solid var(--c-amber); outline-offset: -3px; }
dialog { padding: 0; border: 1px solid var(--line-strong); max-height: 95dvh; width: min(720px,96vw); max-width: 96vw; overscroll-behavior: contain; background: var(--c-ink); color: var(--text); box-shadow: var(--shadow-panel); border-radius: 5px; }
dialog:not([open]) { display: none; }
dialog::backdrop { background: rgba(3,5,7,.89); }
header { padding-left: 16px; min-height: 52px; }
header h2 { font-size: 19px; letter-spacing: .1em; }
header small { margin-left: 6px; color: var(--c-paper); margin-right: auto; }
header button { font-size: 12px; min-height: 44px; }
.close { width: 44px; justify-content: center; }
.sound[aria-pressed=true] { color: var(--c-amber); }
.viewer { margin: 0 auto; width: min(100%, 79vh); }
.screen { position: relative; aspect-ratio: 2; overflow: hidden; }
.screen .overlay, .screen input { position: absolute; inset: 0; }
.screen input { cursor: ew-resize; margin: 0; opacity: 0; width: 100%; height: 100%; appearance:none; touch-action: pan-y; }
.screen input::-webkit-slider-thumb { appearance: none; width: 4px; height: 100%; }
.screen:has(input:focus-visible) { outline: 2px solid var(--c-amber); outline-offset: -3px; }
.divider { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--c-paper); }
.divider b { position: absolute; width: 33px; top: 50%; transform: translate(-50%,-50%); text-align: center; border-radius: 50%; border: 1px solid var(--c-paper); background: var(--c-ink); font-size: 19px; }
.left, .right { position: absolute; top: 8px; font: 12px var(--font-mono); background: var(--bg-sunken); padding: 4px 7px; pointer-events: none; }
.left {left: 10px;} .right {right: 10px;}
nav { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px; padding: 11px 10px; background: repeating-linear-gradient(to right, var(--c-stone) 0 7px, transparent 7px 15px) 0 3px / auto 4px repeat-x; }
nav button { position: relative; min-width: 0; width: 100%; border: 1px solid var(--line); height: clamp(56px, 8vh, 78px); padding: 0; }
nav span { justify-content: center; position: absolute; inset: auto 0 0; height: 23px; background: var(--bg-sunken); font: 12px var(--font-mono); }
nav [aria-pressed=true] { border-color: var(--c-amber); }
nav [aria-pressed=true] span { color: var(--c-amber); }
nav .pinned span { background: var(--c-wine); }
.description { color: var(--c-paper); text-align: center; font-size: 13px; padding: 0 10px 10px; }
.task { padding: 15px 22px 18px; background: var(--c-soot); border-top: 1px solid var(--line); }
.task h3 { font-size: 17px; }
.task > p { margin-top: 5px; font-size: 13px; color: var(--c-paper); }
.task .mistake { color: var(--c-amber); }
.actions, .follow { margin-top: 12px; flex-wrap: wrap; }
.actions button, .follow button { min-height: 44px; flex: auto; justify-content: center; }
li { font-family: var(--font-display); margin-top: 10px; padding: 8px 0 0; border-top: 1px solid var(--line); }
li strong { font: 12px var(--font-body); color: var(--c-amber); margin-right: 6px; }
@media (max-width: 520px) {
  .task { padding: 14px; } header h2 { font-size: 16px; }
  .actions button { padding-inline: 8px; font-size: 13px; }
  header { gap: 4px; padding-left: 10px; } header small { font-size: 11px; }
}
</style>
