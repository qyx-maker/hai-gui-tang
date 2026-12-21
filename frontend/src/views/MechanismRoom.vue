<script setup lang="ts">
import { computed, ref } from "vue";
import PuzzleCover from "../components/PuzzleCover.vue";
import PlayerAvatar from "../components/PlayerAvatar.vue";
import BrandMark from "../components/BrandMark.vue";
import SoupVote from "../components/SoupVote.vue";
import CausalReview from "../components/CausalReview.vue";
import RoundAwardsReview from "../components/RoundAwardsReview.vue";
import PreviousRoundReview from "../components/PreviousRoundReview.vue";
import RoomChat from "../components/RoomChat.vue";
import { chatColor } from "../lib/chatColor";
import DeductionTable from "./DeductionTable.vue";
import type { GameState, MechanismState, PreviousRoundPrivate } from "../types/game";
import { openDesk } from "../lib/desk";
import MyQuestions from '../components/MyQuestions.vue'
import { S, toast, reviewAnswer, setGuestsAllowed, copyInvite, send, setDeductionTable } from "../store";

const props = defineProps<{
  state: GameState & { mechanism: MechanismState };
  evidence: Array<{ id: string; label: string; text: string }>;
  followed: number[];
  me: string;
  online: boolean;
  votedFor?: string | null;
  previousMine?: PreviousRoundPrivate | null;
}>();
const emit = defineEmits<{ leave: [] }>();
const scene = computed(() => props.state.mechanism);
const host = computed(() => props.state.host === props.me);
const playing = computed(() => props.state.phase === "playing");
const canAct = computed(() => playing.value && props.online);
const caseId = ref(scene.value.cases[0]?.id ?? "");
const chosen = computed(() => scene.value.cases.find(item => item.id === caseId.value));
const onlineCount = computed(() => props.state.players.filter(player => player.online).length);
const timeline = ref([...scene.value.timeline]);
const draft = ref("");
const retry=ref<any>()
function restoreQuestion(q:any){
 if(draft.value.trim())return toast("请先处理输入框里的草稿")
 retry.value=q
 reference.value=q.reply||undefined
 draft.value=q.text
}
const reference = ref<{ seq: number; text: string }>();
const waiting = computed(() => scene.value.pending.includes(props.me));
const tableOpen = computed(() => props.state.table?.members.includes(props.me) ?? false);
const history = computed(() => props.state.history.filter(item =>
  (!item.to || item.to === props.me) && (item.kind === "mechanism_line" || item.kind === "system")));

function action(name: string, extra = {}) {
  return send({ type: "mechanism_" + name, round_id: props.state.round_id, ...extra });
}

function submit(name: "ask" | "talk" | "submit") {
  const text = draft.value.trim();
  if ((!text && (name !== "submit" || scene.value.explain_ending)) || text.length > (name === "submit" ? 650 : 400)) return;
  if (action(name, { text, reply_to: reference.value?.seq, retry_id:name==="ask"&&retry.value?.text===text?retry.value.id:undefined })) {
    retry.value=undefined
    draft.value = "";
    reference.value = undefined;
  }
}

function move(index: number, by: number) {
  const steps = timeline.value;
  [steps[index], steps[index + by]] = [steps[index + by], steps[index]];
}
</script>

<template>
  <div class="mechanism">
    <header class="top">
      <BrandMark />
      <span>房间 {{ state.room }} · 机制汤</span>
      <button v-if="state.phase !== 'lobby'" class="btn" :aria-pressed="tableOpen" :disabled="!online"
        @click="setDeductionTable(!tableOpen)">
        {{ tableOpen ? "收起推理桌" : "推理桌" }}
      </button>
      <button class="btn" v-if="state.phase==='lobby'&&S.room?.can_manage" @click="openDesk('机制创作')">机制创作</button>
      <template v-if="S.room?.can_manage && state.phase==='lobby'">
        <button class="btn" @click="setGuestsAllowed(!S.guestsAllowed)">{{S.guestsAllowed?'关闭访客':'允许访客'}}</button>
        <button class="btn" @click="copyInvite">复制邀请</button>
      </template>
      <button class="btn" @click="emit('leave')">退出房间</button>
      <p class="mechanism-seats">
        <span v-for="player in state.players.filter(player => player.online)" :key="player.id">
          <PlayerAvatar :name="player.name" :url="player.avatar_url" :guest="player.guest" />{{ player.name }}
        </span>
      </p>
    </header>

    <div v-if="state.phase === 'lobby'" class="stack lobby">
      <section class="panel card">
        <h1>选择机制汤</h1>
        <label v-if="host">场景
          <select v-model="caseId"><option v-for="item in scene.cases" :key="item.id" :value="item.id">{{ item.title }}</option></select>
        </label>
        <PuzzleCover v-if="chosen" class="case-cover" :card="chosen" />
        <p v-if="chosen && host">{{ chosen.summary }} · {{ onlineCount }}/{{ chosen.min_players }} 人在线</p>
        <button v-if="host" class="btn primary" :disabled="!online || !chosen || onlineCount < chosen.min_players"
          @click="action('start', { case_id: caseId })">开始调查</button>
        <p v-else>等待房主选择场景。</p>
      </section>

      <RoomChat :messages="state.room_chat ?? []" :me="me" :online="online" />
      <PreviousRoundReview v-if="state.previous_round" :previous="state.previous_round"
        :mine="previousMine" :online="online" />
      <CausalReview v-else :chain="state.causal_review" />
    </div>

    <main v-else class="layout">
      <div class="stack">
        <section class="panel card">
          <h1>{{ scene.title }}</h1>
          <PuzzleCover v-if="scene.case_id" class="case-cover" :card="{ id: scene.case_id, title: scene.title }" />
          <p>{{ Array.isArray(scene.surface) ? scene.surface.join("\n") : scene.surface }}</p>

        </section>

        <DeductionTable v-if="tableOpen" :state="state" :followed="followed" :me="me" :can-quote="canAct" :can-follow="canAct"
          @quote="card => reference = { seq: card.seq, text: card.q }" @follow="(seq, follow) => action('follow', { seq, follow })" />

        <section v-if="playing && scene.roles.length" class="panel card">
          <h2>{{ scene.role_label }}</h2>
          <div class="controls">
            <button v-for="role in scene.roles" :key="role.id" class="btn"
              :disabled="!canAct || Object.values(scene.holders).includes(role.id)" @click="action('role', { role: role.id })">
              {{ role.label }}<template v-if="Object.values(scene.holders).includes(role.id)">
                · {{ state.players.find(player => scene.holders[player.id] === role.id)?.name }}
              </template>
            </button>
            <button v-if="scene.holders[me]" class="btn" :disabled="!canAct" @click="action('role', { role: null })">交还凭证</button>
          </div>
        </section>

        <section v-if="scene.objects.length" class="panel card">
          <h2>场景物件</h2>
          <div v-for="object in scene.objects" :key="object.id" class="object">
            <strong>{{ object.label }}</strong>
            <p v-if="object.text">{{ object.text }}</p>
            <button v-else-if="playing && !evidence.some(item => item.id === object.id)" class="btn" :disabled="!canAct"
              @click="action('inspect', { target: object.id })">查看</button>
          </div>
        </section>

        <section v-if="playing && evidence.length" class="panel card">
          <h2>我的发现</h2>
          <article v-for="item in evidence" :key="item.id" class="object">
            <strong>{{ item.label }}</strong><p>{{ item.text }}</p>
            <button class="btn" :disabled="!canAct" @click="action('share', { target: item.id })">分享给队友</button>
          </article>
        </section>

        <section v-if="playing && timeline.length" class="panel card">
          <h2>事件顺序</h2>
          <ol>
            <li v-for="(step, index) in timeline" :key="step.id">
              <span>{{ index + 1 }}. {{ step.label }}</span>
              <button class="btn" :disabled="!canAct || index === 0" @click="move(index, -1)">上移</button>
              <button class="btn" :disabled="!canAct || index === timeline.length - 1" @click="move(index, 1)">下移</button>
            </li>
          </ol>
          <button class="btn primary" :disabled="!canAct" @click="action('timeline', { order: timeline.map(step => step.id) })">
            {{ scene.ending_button }}
          </button>
        </section>

        <SoupVote v-if="state.phase === 'revealed'" :state="state" :online="online" :voted-for="votedFor" next />

        <CausalReview v-if="state.phase === 'revealed' && !tableOpen" :chain="state.causal_chain" />

        <section v-if="state.phase === 'revealed'" class="panel card">
          <h2>{{ scene.outcome === "solved" ? "全队通关" : "本局揭底" }}</h2>
          <p>{{ scene.reveal }}</p>
          <button v-if="host" class="btn" :disabled="!online" @click="action('reset')">回到房间</button>
        </section>
        <RoundAwardsReview v-if="state.phase === 'revealed' && state.round_awards" :awards="state.round_awards" />
        <PreviousRoundReview v-if="state.previous_round" :previous="state.previous_round"
          :mine="previousMine" :online="online" />
      </div>

      <section class="panel card discussion">
        <h2>调查记录</h2>
        <MyQuestions :can-retry="canAct" @retry="restoreQuestion"/>
        <ul class="feed">
          <li v-for="item in history" :key="item.seq" :class="{ 'chat-bubble': !!item.pid, own: item.pid === me }"
            :style="chatColor(item.chat_color)">
            <b>{{ item.name || "系统" }}</b><p>{{ item.text }}</p>
            <button v-if="canAct && item.reviewable && (!item.review||item.review==='failed')" class="btn" @click="reviewAnswer(item.seq)">复核</button>
            <button v-if="canAct && item.kind === 'mechanism_line'" class="btn"
              @click="reference = { seq: item.seq, text: item.text ?? '' }">引用</button>
          </li>
        </ul>
        <div v-if="playing" class="stack">
          <p v-if="waiting" role="status">{{ scene.host_name }}正在回应你。</p>
          <button v-if="reference" class="btn" @click="reference = undefined">移除引用「{{ reference.text.slice(0, 32) }}」</button>
          <textarea v-model="draft" maxlength="650" aria-label="调查发言" placeholder="输入你想说的话"></textarea>
          <div class="controls">
            <button class="btn primary" :disabled="!canAct || waiting || !draft.trim() || draft.trim().length > 400"
              @click="submit('ask')">对{{ scene.host_name }}说</button>
            <button class="btn" :disabled="!canAct || !draft.trim() || draft.trim().length > 400" @click="submit('talk')">发言</button>
            <button v-if="!timeline.length" class="btn" :disabled="!canAct || waiting || (scene.explain_ending && !draft.trim())"
              @click="submit('submit')">{{ scene.ending_button }}</button>
            <button v-if="host" class="btn" :disabled="!canAct" @click="action('abandon')">结束调查并揭底</button>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<style scoped>
.case-cover { height: 140px !important; border-radius: 5px; margin-block: 5px; }
.mechanism-seats { display: flex; flex: 0 0 100%; flex-wrap: wrap; gap: 8px 12px; }
.mechanism-seats > span { display: inline-flex; align-items: center; gap: 5px; }
.mechanism-seats .avatar { width: 24px; height: 24px; }
.mechanism { min-height: 100vh; padding: 0 clamp(12px, 4vw, 48px) 24px; background: var(--room-light); }
.top { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; padding: 12px 0; }
.top > span { flex: 1; color: var(--text-dim); }
.layout { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr); gap: 16px; }
.card { display: grid; gap: 10px; padding: 16px; align-content: start; }
.card h1 { font-size: 23px; }
.card h2 { font-size: 16px; }
.card p { white-space: pre-line; overflow-wrap: anywhere; line-height: 1.65; }
.stack { display: grid; gap: 10px; align-content: start; min-width: 0; }
.controls, ol li { display: flex; flex-wrap: wrap; align-items: center; gap: 7px; }
ol li + li { margin-top: 8px; }
.object, .feed li { border-top: 1px solid var(--line); padding-top: 8px; }
.discussion { align-self: start; }
.feed { display: grid; gap: 10px; max-height: 55vh; overflow: auto; }
.lobby { max-width: 540px; }
select, textarea { background: #0e1214; border: 1px solid var(--line); color: var(--text); border-radius: 5px; padding: 8px; }
textarea { resize: vertical; min-height: 64px; }
@media (max-width: 760px) { .layout { grid-template-columns: minmax(0, 1fr); } }
</style>
