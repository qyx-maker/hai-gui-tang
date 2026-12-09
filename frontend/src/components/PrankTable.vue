<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import PlayerAvatar from "./PlayerAvatar.vue";
import type { PlayerPublic, PrankCue, PrankDefense, PrankFlight, TableFlip, TableSlap } from "../types/game";

const props = defineProps<{
  visible: boolean;
  enabled: boolean;
  open: boolean;
  manage: boolean;
  players: PlayerPublic[];
  flights: PrankFlight[];
  cues: PrankCue[];
  defense?: PrankDefense | null;
  me: string;
  online: boolean;
  canPlay: boolean;
  canDefend: boolean;
  throwCost?: number | null;
  asksLeft: number | null;
  flip?: TableFlip | null;
  flipRemaining: number;
  flipNotice: string;
}>();
const emit = defineEmits<{
  toggle: [value: boolean];
  throw: [target: string, cost: number, power: number];
  reflect: [flight: string];
  slap: [cue: TableSlap];
  flip: [];
  recover: [pickUp: boolean];
}>();
const desk = ref<HTMLElement>();
const showSlaps = ref(false);
const aiming = ref(false);
const slapChoices = {
  speak: "大家静静，我要发言了",
  reset: "歪了歪了，重新理一理",
  agree: "这逻辑我服了！",
  pause: "先等等，我想捋一下",
} satisfies Record<TableSlap, string>;
const targetId = ref("");
const chargeStart = ref<number>();
const attempted = ref("");
const lastCue = ref<PrankCue>();
const impact = ref<PrankCue>();
const clock = ref(performance.now());
const sampledAt = ref(clock.value);
const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
let frame = 0;
let impactTimer = 0;
let shake: Animation | undefined;
let overturn: Animation | undefined;
let seenCue = props.cues.at(-1)?.key ?? 0;

function tick(now: number) {
  clock.value = now;
  frame = props.flights.length || chargeStart.value !== undefined ? requestAnimationFrame(tick) : 0;
}

function wake() {
  if (!frame) frame = requestAnimationFrame(tick);
}

watch(() => props.flights, () => {
  sampledAt.value = clock.value = performance.now();
  if (props.flights.length) wake();
}, { immediate: true });

watch(() => props.cues, cues => {
  for (const cue of cues) {
    if (cue.key <= seenCue) continue;
    seenCue = cue.key;
    lastCue.value = cue;
    if (cue.action === "slap") {
      shake?.cancel();
      if (!motion.matches) shake = desk.value?.animate([
        { transform: "translate(0, 0)" },
        { transform: "translate(3px, 2px) rotate(.4deg)" },
        { transform: "translate(-3px, -1px) rotate(-.35deg)" },
        { transform: "translate(1px, 1px) rotate(.14deg)" },
        { transform: "translate(0, 0)" },
      ], { duration: 330, easing: "ease-out" });
    }
    impact.value = cue;
    window.clearTimeout(impactTimer);
    impactTimer = window.setTimeout(() => (impact.value = undefined), 850);
  }
});
watch(() => props.flip, (flip, previous) => {
  if (!flip?.remaining_ms || previous) return;
  showSlaps.value = false;
  shake?.cancel();
  if (!motion.matches) overturn = desk.value?.animate([
    { transform: "perspective(700px) rotateX(0deg)" },
    { transform: "perspective(700px) translateY(-12px) rotateX(-18deg) rotate(-4deg)" },
    { transform: "perspective(700px) translateY(7px) rotateX(8deg) rotate(2deg)" },
    { transform: "perspective(700px) rotateX(0deg)" },
  ], { duration: 620, easing: "cubic-bezier(.36,.12,.32,1)" });
}, { flush: "post" });
onUnmounted(() => {
  cancelAnimationFrame(frame);
  clearTimeout(impactTimer);
  shake?.cancel();
  overturn?.cancel();
});

const seats = computed(() => {
  const own = props.players.find(player => player.id === props.me);
  const others = props.players.filter(player => player.id !== props.me);
  if (own && others.length === 1) {
    return [{ player: others[0]!, x: 69, y: 26 }, { player: own, x: 31, y: 74 }];
  }
  const far = others.slice(0, Math.ceil(others.length / 2));
  const near = others.slice(far.length);
  if (own) near.splice(Math.floor(near.length / 2), 0, own);
  const row = (players: PlayerPublic[], y: number) => players.map((player, i) =>
    ({ player, x: 8 + 84 * (i + .5) / players.length, y }));
  return [...row(far, 25), ...row(near, 75)];
});
const byId = computed(() => new Map(seats.value.map(seat => [seat.player.id, seat])));
const clamp = (value: number) => Math.max(0, Math.min(1, value));
const power = computed(() => chargeStart.value === undefined ? 0 : Math.round(clamp((clock.value - chargeStart.value) / 900) * 100));
const target = computed(() => byId.value.get(targetId.value)?.player);
const canThrow = computed(() => props.enabled && props.canPlay && !!props.throwCost
  && (props.asksLeft === null || props.asksLeft >= props.throwCost));
function eligible(player: PlayerPublic) {
  return player.id !== props.me && player.online && !player.solved && !player.gave_up && !player.watching
    && !props.flights.some(flight => flight.target_id === player.id);
}
const canCharge = computed(() => canThrow.value && !!target.value && eligible(target.value));
watch(canCharge, allowed => { if (!allowed) chargeStart.value = undefined; });
watch(() => props.enabled, enabled => {
  if (!enabled) {
    aiming.value = false;
    targetId.value = "";
  }
});
function aim() {
  aiming.value = !aiming.value;
  if (!aiming.value) targetId.value = "";
  if (aiming.value && !target.value) {
    const available = props.players.filter(eligible);
    if (available.length === 1) targetId.value = available[0]!.id;
  }
}

function startCharge() {
  if (!canCharge.value || chargeStart.value !== undefined) return;
  chargeStart.value = clock.value = performance.now();
  wake();
}
function press(event: PointerEvent) {
  if (event.button !== 0 || !canCharge.value) return;
  (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
  startCharge();
}
function release() {
  const start = chargeStart.value;
  chargeStart.value = undefined;
  if (start === undefined || !canCharge.value || !props.throwCost) return;
  emit("throw", targetId.value, props.throwCost, Math.round(clamp((performance.now() - start) / 900) * 100));
}

function elapsed(flight: PrankFlight) {
  return flight.duration_ms - flight.remaining_ms + Math.max(0, clock.value - sampledAt.value);
}
const incoming = computed(() => props.flights.find(flight => flight.target_id === props.me));
const green = computed(() => {
  if (!incoming.value || incoming.value.reflected_ms != null) return false;
  const time = elapsed(incoming.value);
  return time >= incoming.value.opens_ms && time < incoming.value.opens_ms + incoming.value.window_ms;
});
const remaining = computed(() => incoming.value ? Math.max(0, incoming.value.duration_ms - elapsed(incoming.value)) : 0);
const shellLabel = computed(() => green.value ? "绿灯 · 缩壳！"
  : incoming.value && elapsed(incoming.value) >= incoming.value.opens_ms + incoming.value.window_ms
    ? "绿灯已熄 · 缩壳" : "缩壳 · 等绿灯");
function defend() {
  if (!incoming.value || !props.canDefend || !remaining.value || attempted.value === incoming.value.id) return;
  attempted.value = incoming.value.id;
  emit("reflect", attempted.value);
}
const defenseText = computed(() => {
  if (incoming.value?.reflected_ms != null) return "缩壳成功，已经反弹";
  if (!props.defense || (incoming.value && props.defense.flight_id !== incoming.value.id)) return "";
  return { early: "缩壳早了，绿灯还没亮", late: "缩壳晚了，绿灯已熄灭", reflected: "缩壳成功，已经反弹" }[props.defense.result];
});

function trajectory(flight: PrankFlight) {
  const from = byId.value.get(flight.thrower_id) ?? { x: 22, y: 70 };
  const to = byId.value.get(flight.target_id) ?? { x: 78, y: 35 };
  const place = (a: typeof from, b: typeof to, t: number) => ({
    x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t,
  });
  const time = elapsed(flight);
  const turn = flight.reflected_ms;
  const outward = clamp((turn ?? time) / flight.duration_ms);
  const contact = place(from, to, outward);
  const height = 19 * 4 * outward * (1 - outward);
  if (turn == null) return { ground: contact, height, spin: 200 * outward };
  const back = clamp((time - turn) / Math.max(1, flight.duration_ms - turn));
  return { ground: place(contact, from, back), height: height * (1 - back) + 12 * 4 * back * (1 - back),
    spin: 200 * outward - 225 * back };
}
const projectiles = computed(() => props.flights.map(flight => {
  const { ground, height, spin } = trajectory(flight);
  return { flight, shadow: { ...pointStyle(ground), opacity: 1 - height / 30 },
    body: { ...pointStyle({ x: ground.x, y: ground.y - height }), "--spin": spin + "deg", "--scale": 1 + height / 70 } };
}));
const impactSeat = computed(() => byId.value.get(impact.value?.target_id ?? "") ?? { x: 50, y: 53 });
const pointStyle = (value: { x: number; y: number }) => ({ left: `${value.x}%`, top: `${value.y}%` });
const cueText = computed(() => {
  const cue = lastCue.value;
  if (!cue) return "";
  if (cue.action === "slap") return cue.phrase ? `${cue.target} · 「${cue.phrase}」` : `${cue.target} 拍了一下桌`;
  if (cue.action === "wash") return `${cue.target} 清洗了桌面`;
  if (cue.action === "reflect") return `${cue.thrower} 反弹命中 ${cue.target}`;
  return `${cue.thrower} 投掷命中 ${cue.target}`;
});
</script>

<template>
  <div ref="desk" class="desk-body" :class="{ workbench: open, playing: visible }">
    <section v-if="visible" class="tabletop" :class="{ fallen: flipRemaining > 0 }" aria-label="讨论桌互动">
      <div class="desk-rail">
        <h2>{{ open ? "推理桌" : "桌边互动" }}</h2>
        <div class="rail-actions">
          <button v-if="enabled" class="btn desk-aim" type="button" :aria-pressed="aiming"
            :disabled="!canThrow || !online" @click="aim">{{ aiming ? "收起投掷" : "丢大便" }}</button>
          <button v-if="manage && !enabled" class="btn desk-aim" type="button" :disabled="!online"
            @click="emit('toggle', true)">开启丢大便</button>
          <button v-if="manage && enabled" class="btn quiet-control" type="button" :disabled="!online"
            @click="emit('toggle', false)">关闭投掷</button>
          <button class="btn desk-slap" type="button" :disabled="!canPlay || !online"
            :aria-expanded="showSlaps" @click="showSlaps = !showSlaps">拍桌</button>
          <button v-if="!flip" class="btn desk-flip" type="button" :disabled="!canPlay || !online"
            title="仅影响你的桌面，冷静 8 秒" @click="emit('flip')">掀我的桌</button>
        </div>
      </div>
      <div v-if="showSlaps && canPlay" class="slap-choices" role="group" aria-label="拍桌快捷发言">
        <button v-for="(text, cue) in slapChoices" :key="cue" type="button" class="btn" :disabled="!online"
          @click="emit('slap', cue); showSlaps = false">{{ text }}</button>
      </div>
      <div v-if="open || enabled" class="flight-surface" :class="{ aiming }" aria-label="讨论桌座位">
        <button v-for="seat in seats" :key="seat.player.id" type="button" class="desk-seat"
          :class="{ mine: seat.player.id === me, selectable: aiming && eligible(seat.player), targeted: flights.some(f => f.target_id === seat.player.id) }"
          :style="pointStyle(seat)" :aria-pressed="targetId === seat.player.id"
          :aria-label="seat.player.id === me ? '我的座位' : `选中 ${seat.player.name}`"
          :disabled="!aiming || !canThrow || !online || !eligible(seat.player)" @click="targetId = seat.player.id">
          <PlayerAvatar :name="seat.player.name" :url="seat.player.avatar_url" :guest="seat.player.guest" /><span>{{ seat.player.id === me ? "我" : seat.player.name }}</span>
        </button>
        <template v-for="{ flight, shadow, body } in projectiles" :key="flight.id">
          <div class="flight-shadow" :style="shadow" aria-hidden="true"></div>
          <div class="desk-projectile" :class="{ returning: flight.reflected_ms != null }" :style="body" aria-hidden="true">
            <span class="thrown-clump"><i></i><i></i><i></i></span>
          </div>
        </template>
        <div v-if="impact && impact.action !== 'slap'" :key="impact.key" class="desk-impact" :class="impact.action"
          :style="pointStyle(impactSeat)" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
      </div>
      <div v-if="flipRemaining > 0" class="flip-interlude">
        <span class="scattered-cards" aria-hidden="true"><i></i><i></i><i></i></span>
        <p><strong>先冷静一下</strong> <span aria-live="off">{{ Math.ceil(flipRemaining / 1000) }} 秒</span></p>
      </div>
      <div v-else-if="flip && flip.picked_up === null" class="flip-recovery">
        <p>桌面已经扶好，要捡回你的 {{ flip.card_count }} 张私人想法卡吗？</p>
        <div>
          <button class="btn" type="button" :disabled="!canPlay || !online" @click="emit('recover', true)">捡回</button>
          <button class="btn" type="button" :disabled="!canPlay || !online" @click="emit('recover', false)">不捡了</button>
        </div>
      </div>
      <p v-if="flipNotice" class="desk-event flip-notice" role="status">{{ flipNotice }}</p>
      <div v-if="open || enabled || cueText" class="desk-feedback">
        <div class="desk-controls">
          <button v-if="aiming && canThrow && !incoming" class="btn cast" type="button" :disabled="!canCharge || !online"
            :style="{ '--charge': power + '%' }" @pointerdown="press" @pointerup="release"
            @pointercancel="chargeStart = undefined" @lostpointercapture="chargeStart = undefined" @blur="chargeStart = undefined"
            @keydown.space.prevent="startCharge" @keyup.space.prevent="release"
            @keydown.enter.prevent="startCharge" @keyup.enter.prevent="release"
            @click="event => { if (!event.detail && canCharge && throwCost && chargeStart === undefined) emit('throw', targetId, throwCost, 0) }">
            {{ chargeStart !== undefined ? `松手投出 · ${power}%` : target ? `按住丢向 ${target.name}（${throwCost} 问）` : "点击座位选择投掷目标" }}
          </button>
          <button v-if="incoming && canDefend" type="button" class="btn shell-window" :class="{ green }"
            :disabled="!online || !remaining || attempted === incoming.id" @click="defend">
            <i aria-hidden="true"></i>{{ shellLabel }}
          </button>
        </div>
        <p v-if="!enabled && open && !manage">本房间的投掷由房主开启。</p>
        <p v-else-if="enabled && !canThrow && canPlay && !incoming">{{ throwCost ? "剩余问数不足以投掷。" : "已用完本局投掷次数。" }}</p>
        <p v-else-if="aiming && !incoming && !players.some(eligible)">还没有可选的同桌座位。</p>
        <p v-if="incoming && remaining && !defenseText" class="arrival">{{ incoming.thrower }} 的投掷 · {{ (Math.ceil(remaining / 100) / 10).toFixed(1) }} 秒</p>
        <p v-if="defenseText" class="defense-result" role="status">{{ defenseText }}</p>
        <p v-if="cueText" class="desk-event" role="status">{{ cueText }}</p>
      </div>
    </section>
    <div class="desk-work"><slot /></div>
  </div>
</template>

<style scoped>
 .desk-body { display: grid; gap: 12px; min-width: 0; }
.desk-work { display: grid; gap: 12px; min-width: 0; }
.workbench.playing {
  gap: 0;
  border: 1px solid #665140;
  border-radius: 14px;
  overflow: clip;
  background: radial-gradient(ellipse at 33% 8%, #3e4a3b, transparent 70%), #202821;
  box-shadow: 0 10px 24px #0d0b0799;
}
.workbench.playing .desk-work { padding: clamp(10px, 2.4vw, 22px); }
.tabletop { min-width: 0; color: #e5d7bd; border: 1px solid #624831; border-radius: 10px;
  background: radial-gradient(ellipse at 22% 0%, #70513a, transparent 68%),
    repeating-linear-gradient(3deg, #0000 0 9px, #2d1d1180 10px 11px, #0000 12px 17px), #3c291e;
  box-shadow: inset 0 1px #816248, inset 0 -3px #241810; }
.workbench.playing .tabletop { border-width: 0 0 1px; border-radius: 0; }
.desk-rail { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 7px 12px; padding: 8px 12px; }
.rail-actions, .flip-recovery > div { display: flex; flex-wrap: wrap; gap: 6px; }
.desk-rail h2 { font: 600 17px var(--font-display); }
.desk-rail button, .desk-controls button, .slap-choices button { min-height: 44px; }
.desk-aim { border-color: #d4b48b; background: #e4ccab; color: #352419; }
.desk-aim[aria-pressed="true"] { background: #fff1d4; color: #2b2018; }
.quiet-control { color: #dfc39c; }
.slap-choices { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 12px 8px; }
.slap-choices button { font-size: 12px; }
.flight-surface {
  position: relative; isolation: isolate; min-height: 143px; margin: 0 9px 8px; border: 2px solid #6b513b;
  border-radius: 32px / 27px; overflow: hidden;
  background: radial-gradient(ellipse at 36% 30%, #51605066, transparent 76%),
    repeating-conic-gradient(from 15deg, #ffffff09 0% 25%, transparent 0% 50%) 0 0 / 3px 3px, #29362b;
  box-shadow: inset 0 0 0 3px #1c261c, inset 0 1px 17px #111913, 0 3px 0 #24170e; }
.flight-surface::before { position: absolute; inset: 7px; border: 1px solid #93836848; border-radius: inherit;
  pointer-events: none; content: ""; }
.desk-seat, .desk-projectile, .desk-impact, .flight-shadow { position: absolute; transform: translate(-50%, -50%); }
.desk-seat { display: grid; justify-items: center; align-content: center; gap: 3px; min-width: 44px; min-height: 48px;
  width: min(15%, 86px); font-size: 11px; border: 1px solid transparent; border-radius: 8px; color: #f4e6ce; }
.desk-seat:disabled { opacity: 1; }
.desk-seat .avatar { width: 29px; height: 29px; font-size: 13px; background: #252218; border: 1px solid #a28a6b; }
.desk-seat > span:not(.avatar) { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; background: #1d271d;
  border-radius: 3px; padding-inline: 4px; }
.desk-seat.mine .avatar { color: #c8e4ca; border-color: #a7c2a6; }
.desk-seat.selectable .avatar { outline: 1px dashed #d8bf9a; outline-offset: 3px; }
.desk-seat[aria-pressed="true"] { background: #171b16cf; border-color: #eece96; }
.desk-seat.targeted .avatar { border-color: #f0a16b; }
.desk-seat:focus-visible { outline: 2px solid #f0bb73; }
.flight-shadow { z-index: 2; width: 24px; height: 9px; border-radius: 50%; background: #100c08bd; filter: blur(3px); pointer-events: none; }
.desk-projectile { pointer-events: none; z-index: 3; transform: translate(-50%, -50%) rotate(var(--spin)) scale(var(--scale)); }
.thrown-clump { position: relative; display: block; width: 24px; height: 17px; filter: drop-shadow(0 1px 1px #17100a); }
.thrown-clump i { position: absolute; border-radius: 47% 53% 41% 48%; background:
  radial-gradient(ellipse at 32% 22%, #886443, #67452e 38%, #3c271a 83%); }
.thrown-clump i:nth-child(1) { inset: 6px 0 0; }
.thrown-clump i:nth-child(2) { inset: 3px 4px 4px 5px; transform: rotate(-12deg); }
.thrown-clump i:nth-child(3) { inset: 0 5px 7px 10px; transform: rotate(17deg); }
.desk-impact { pointer-events: none; z-index: 2; width: 34px; height: 23px; border-radius: 55% 39% 65% 38%;
  background: radial-gradient(at 35% 24%, #88614a, #49311f 62%, #36261b); animation: table-impact .84s ease-out both; }
.desk-impact i { position: absolute; width: 6px; height: 5px; border-radius: 40%; background: inherit; }
.desk-impact i:nth-child(1) { left: -7px; top: 5px; }.desk-impact i:nth-child(2) { right: -4px; top: 2px; }
.desk-impact i:nth-child(3) { left: 6px; bottom: -6px; }.desk-impact i:nth-child(4) { right: 0; bottom: -3px; }
.desk-impact.wash { background: #a2cbd04c; border: 1px solid #c1e9e0a0; }
@keyframes table-impact { 0% { opacity: .9; scale: .32; } 20% { opacity: 1; scale: 1.15 .9; } 56% { opacity: .84; scale: 1; } 100% { opacity: 0; scale: 1; } }
.desk-feedback { padding: 6px 12px 9px; display: flex; align-items: center; flex-wrap: wrap; gap: 4px 10px; }
.desk-controls { display: flex; gap: 6px; }
.desk-feedback p { margin: 0; font-size: 12px; color: #ddc4a3; }
.desk-feedback .defense-result { color: #ffde9f; }
.flip-notice { margin: 0 8px 8px; padding: 6px 10px; font-size: 13px; color: #edc9a4; }
.flip-interlude, .flip-recovery { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 8px; margin: 0 8px 8px; padding: 8px 12px; border: 1px solid #8e6952; border-radius: 8px; background: #18100e; }
.flip-interlude { justify-content: flex-start; }
.flip-interlude p, .flip-recovery p { margin: 0; font-size: 13px; }
.flip-interlude p span { margin-left: 6px; color: #e4b27a; }
.scattered-cards { position: relative; width: 50px; height: 30px; }
.scattered-cards i { position: absolute; top: 5px; left: 14px; width: 16px; height: 21px;
  border-radius: 2px; background: repeating-linear-gradient(0deg, #bfa47d 0 3px, #cbb48c 4px 6px); transform: rotate(-24deg); }
.scattered-cards i:nth-child(2) { left: 26px; top: 6px; transform: rotate(27deg); }
.scattered-cards i:nth-child(3) { left: 4px; top: 9px; transform: rotate(-58deg); }
.tabletop.fallen .flight-surface { opacity: .48; }
.cast { touch-action: none; user-select: none; background: linear-gradient(90deg, #9f693a88 var(--charge), transparent var(--charge)); }
.shell-window i { display: inline-block; width: 8px; height: 8px; margin-right: 5px; border-radius: 50%; background: #c39551; }
.shell-window.green { color: #d2f4dc; border-color: #87d69a; background: #315e40; }
.shell-window.green i { background: #c1ffce; box-shadow: 0 0 8px #b9f5bf; }
@media (pointer: coarse) { .desk-rail button, .desk-controls button, .slap-choices button { min-height: 44px; } }
@media (prefers-reduced-motion: reduce) {
  .desk-projectile, .flight-shadow { display: none; }
  .desk-impact { animation: none; opacity: .75; }
}
</style>
