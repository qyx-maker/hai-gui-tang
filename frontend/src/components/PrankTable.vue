<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from "vue";
import PlayerAvatar from "./PlayerAvatar.vue";
import type { PlayerPublic, PrankCue, PrankDefense, PrankFlight, TableFlip, TableSlap } from "../types/game";

const props = defineProps<{
  visible: boolean;
  enabled: boolean;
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
  throw: [target: string, cost: number, power: number];
  reflect: [flight: string];
  slap: [cue: TableSlap];
  flip: [];
  recover: [pickUp: boolean];
}>();
const desk = ref<HTMLElement>();
const showSlaps = ref(false);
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
  const count = props.players.length;
  const top = Math.ceil(count / 2);
  return props.players.map((player, i) => {
    const upper = i < top;
    const index = upper ? i : count - 1 - i;
    return { player, x: 11 + 78 * (index + .5) / (upper ? top : count - top), y: upper ? 23 : 78 };
  });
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

function position(flight: PrankFlight) {
  const from = byId.value.get(flight.thrower_id) ?? { x: 22, y: 70 };
  const to = byId.value.get(flight.target_id) ?? { x: 78, y: 35 };
  const time = elapsed(flight);
  const reflected = flight.reflected_ms;
  const arc = (t: number) => ({
    x: from.x + (to.x - from.x) * t,
    y: from.y + (to.y - from.y) * t - Math.sin(Math.PI * t) * 23,
  });
  if (reflected == null) return arc(clamp(time / flight.duration_ms));
  const start = arc(clamp(reflected / flight.duration_ms));
  const back = clamp((time - reflected) / Math.max(1, flight.duration_ms - reflected));
  return { x: start.x + (from.x - start.x) * back, y: start.y + (from.y - start.y) * back - Math.sin(Math.PI * back) * 15 };
}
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
  <div ref="desk" class="desk-body">
    <section v-if="visible" class="tabletop" :class="{ fallen: flipRemaining > 0 }" aria-label="讨论桌互动">
      <div class="desk-rail">
        <h2>讨论桌</h2>
        <div class="rail-actions">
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
      <div v-if="enabled" class="flight-surface" aria-label="讨论桌座位">
        <button v-for="seat in seats" :key="seat.player.id" type="button" class="desk-seat"
          :class="{ mine: seat.player.id === me, targeted: flights.some(f => f.target_id === seat.player.id) }"
          :style="pointStyle(seat)" :aria-pressed="targetId === seat.player.id"
          :aria-label="seat.player.id === me ? '我的座位' : `选中 ${seat.player.name}`"
          :disabled="!canThrow || !online || !eligible(seat.player)" @click="targetId = seat.player.id">
          <PlayerAvatar :name="seat.player.name" :url="seat.player.avatar_url" :guest="seat.player.guest" /><span>{{ seat.player.id === me ? "我" : seat.player.name }}</span>
        </button>
        <div v-for="flight in flights" :key="flight.id" class="desk-projectile"
          :class="{ returning: flight.reflected_ms != null }" :style="pointStyle(position(flight))" aria-hidden="true">💩</div>
        <div v-if="impact" :key="impact.key" class="desk-impact" :class="impact.action" :style="pointStyle(impactSeat)" aria-hidden="true">
          {{ impact.action === "wash" ? "💧" : "" }}
        </div>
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
      <div v-if="enabled || cueText" class="desk-feedback">
        <div class="desk-controls">
          <button v-if="canThrow && !incoming" class="btn cast" type="button" :disabled="!canCharge || !online"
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
        <p v-if="incoming && remaining && !defenseText" class="arrival">{{ incoming.thrower }} 的投掷 · {{ (Math.ceil(remaining / 100) / 10).toFixed(1) }} 秒</p>
        <p v-if="defenseText" class="defense-result" role="status">{{ defenseText }}</p>
        <p v-if="cueText" class="desk-event" role="status">{{ cueText }}</p>
      </div>
    </section>
    <slot />
  </div>
</template>

<style scoped>
.desk-body { display: grid; gap: 14px; min-width: 0; }
.tabletop { min-width: 0; color: #e5d7bd; border: 1px solid #493425; border-radius: 12px; overflow: hidden;
  background: linear-gradient(175deg, #30241c, #17120f); box-shadow: inset 0 1px #65462c, 0 5px 0 #100d0b; }
.desk-rail { display: flex; justify-content: space-between; align-items: center; padding: 7px 12px; }
.rail-actions, .flip-recovery > div { display: flex; flex-wrap: wrap; gap: 6px; }
.desk-rail h2 { font: 600 15px var(--font-display); }
.desk-rail button, .desk-controls button { min-height: 40px; }
.slap-choices { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 12px 8px; }
.slap-choices button { min-height: 40px; font-size: 12px; }
.flight-surface { position: relative; isolation: isolate; min-height: 120px; margin: 0 8px;
  border: 1px solid #644b34; border-radius: 44% / 23%; overflow: hidden;
  background: radial-gradient(ellipse at 50% 22%, #77533775 0%, transparent 52%),
    repeating-linear-gradient(4deg, transparent 0 11px, #0d07081e 12px 13px), #3b2a1d;
  box-shadow: inset 0 0 24px #150d0a; }
.desk-seat, .desk-projectile, .desk-impact { position: absolute; transform: translate(-50%, -50%); }
.desk-seat { display: grid; justify-items: center; align-content: center; gap: 1px; min-width: 44px; min-height: 44px;
  width: min(15%, 86px); font-size: 10px; border: 1px solid transparent; border-radius: 9px; color: #e8dcc5; }
.desk-seat .avatar { display: grid; place-items: center; width: 23px; height: 23px; font-size: 12px; font-style: normal;
  background: #281b13; border: 1px solid #927658; border-radius: 50%; }
.desk-seat span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.desk-seat.mine i { color: #b8ebc7; border-color: #8db99b; }
.desk-seat[aria-pressed="true"] { background: #19120fc4; border-color: #e8ba75; }
.desk-seat.targeted i { border-color: #f0a16b; box-shadow: 0 0 0 3px #f0a16b55; }
.desk-seat:focus-visible { outline: 2px solid #f0bb73; }
.desk-projectile { pointer-events: none; z-index: 2; font-size: 23px; filter: drop-shadow(2px 6px 3px #100805d0); }
.desk-projectile.returning { filter: drop-shadow(0 0 7px #9ee1ad); }
.desk-impact { pointer-events: none; z-index: 1; width: 40px; height: 40px; text-align: center;
  border-radius: 50%; background: #402419; border: 4px dotted #be8553; animation: table-impact .8s ease-out both; }
.desk-impact.slap { left: 50% !important; top: 50% !important; background: transparent; border: 2px solid #dfac63aa; }
.desk-impact.reflect { border-color: #99d3a3; }
.desk-impact.wash { background: #72b9db55; border-color: #a8dce8; }
@keyframes table-impact { from { opacity: 1; scale: .4; } to { opacity: 0; scale: 2.1; } }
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
  .desk-projectile { left: 50% !important; top: 50% !important; }
  .desk-impact { animation: none; opacity: .75; }
}
</style>
