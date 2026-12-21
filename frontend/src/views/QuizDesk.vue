<script setup lang="ts">
import { defineAsyncComponent, computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from "vue";
import PlayerAvatar from "../components/PlayerAvatar.vue";
import Icon from "../components/Icon.vue";
import BrandMark from "../components/BrandMark.vue";
import SoupVote from "../components/SoupVote.vue";
import SoupRating from "../components/SoupRating.vue";
import CausalReview from "../components/CausalReview.vue";
import ExplorationReview from "../components/ExplorationReview.vue";
import Afterdark from "../components/Afterdark.vue";
import Investigation from "../components/Investigation.vue";
import FilmViewer from "../components/FilmViewer.vue";
import { hasCover } from "../lib/puzzleCovers";
import PuzzleCover from "../components/PuzzleCover.vue";
import TheoryPanel from "../components/TheoryPanel.vue";
import HostBanter from "../components/HostBanter.vue";

import AnswerFitReview from "../components/AnswerFitReview.vue";
import RoundAwardsReview from "../components/RoundAwardsReview.vue";
import PreviousRoundReview from "../components/PreviousRoundReview.vue";
import MyQuestions from '../components/MyQuestions.vue'
import { toast } from '../store'
import { openDesk } from "../lib/desk";
import { S, send, followClue, requestAnswerFit } from "../store";
import { DEFAULT_PERSONA, personaById } from "../components/hostPersonas";
import type { GameState, Me, PlayerPublic, TableFlip } from "../types/game";
import { surfaceLines } from "../lib/format";
import { chatColor } from "../lib/chatColor";

const Ward = defineAsyncComponent(() => import("../components/Ward.vue"));
const props = defineProps<{
  state: GameState;
  practice?: boolean;
  online?: boolean;
  priv: any;
  me: Me;
  qa: Array<{ seq: number; pid?: string; name: string; self: boolean; chat_color?: number; q: string; a: string; split?: string; aside?: string; comment?: string; review?: string | null; corrected?: boolean; original?: string }>;
}>();

const emit = defineEmits<{
  (e: "ask", text: string, extra?: { reply_to?: number; surface_quote?: object; retry_id?: string; discussion_refs?: number[] }): void;
  (e: "talk", text: string, extra?: { reply_to?: number; surface_quote?: object; retry_id?: string; discussion_refs?: number[] }): void;
  (e: "judge-talk", text: string): void;
  (e: "guess", text: string, teammates?: string[]): void;
  (e: "hint"): void;
  (e: "end"): void;
  (e: "leave"): void;
  (e: "review", seq: number): void;
  (e: "submit-theory", text: string, isPublic: boolean, revises?: number): void;
  (e: "conclude-theory", text: string, isPublic: boolean, revises?: number): void;
  (e: "wash"): void;
  (e: "watch"): void;
  (e: "unwatch"): void;
  (e: "group-reply", id: string, accept: boolean): void;
  (e: "guided", action: "advance" | "reveal" | "continue", puzzleId?: string): void;
}>();

const mode = ref<"ask" | "talk" | "guess">("ask");
const drafts = {ask:ref(""), talk:ref(""), guess:ref("")};
const draft = computed({ get:()=>drafts[mode.value].value, set:(value:string)=>{drafts[mode.value].value=value} });
const chatDraft = drafts.talk;
const plain = computed(()=>live.value && !props.state.scene);
const folded = ref(false), hiddenRoster = ref(false);
const chatInput = ref<HTMLInputElement>(), feed = ref<HTMLUListElement>();
const corner = ref<(typeof discussions.value)[number]>();
let cornerTimer = 0;
const unread=ref(0), query=ref("")
const results=computed(()=>props.qa.filter(a=>[a.name,a.q,a.a,a.comment,a.aside].join(" ").includes(query.value.trim())).reverse())
function bottom(){if(feed.value){feed.value.scrollTop=feed.value.scrollHeight;unread.value=0}}
function scrolled(){const f=feed.value;if(f&&f.scrollHeight-f.clientHeight-f.scrollTop<35)unread.value=0}
function finish(){
 if(revealed.value||window.confirm("结束本轮将中断所有人的推理，确认结束？"))emit("end")
}
function giveUp(){
 if(window.confirm("确认结束自己的推理并查看汤底？本局不能再参与作答。"))send({type:"give_up"})
}
function sendChat(){
  if(!canInput.value || !chatDraft.value.trim())return;
  emit("talk", chatDraft.value.trim());
  chatDraft.value="";
}
function focusTalk(){
  if(!canInput.value)return;
  if(!plain.value){tab.value="notes";activity.value="talk";writing.value=false;nextTick(()=>feed.value?.scrollTo(0,feed.value.scrollHeight))}
  nextTick(()=>chatInput.value?.focus());
}

const hinting = ref(false);
const replyTo = ref<{ seq: number; name: string; q: string } | null>(null);
const surfaceQuote = ref<{ line: number; text: string } | null>(null);
const activity = ref<"qa" | "talk">("qa");
const banterMuteKey = "hgt.banterMuted";
const banterMuted = ref(localStorage.getItem(banterMuteKey) === "1");
const banterClock = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });
function setBanterMuted(muted: boolean) {
  banterMuted.value = muted;
  localStorage.setItem(banterMuteKey, muted ? "1" : "0");
}
function banterTime(at?: number) {
  return at ? banterClock.format(at * 1000) : "";
}
const input = ref<HTMLInputElement | null>(null);
const groupExpired = ref(false);

watch(() => props.priv?.group_answer?.expires_at, (expiresAt, _, onCleanup) => {
  const remaining = (expiresAt ?? 0) * 1000 - Date.now();
  groupExpired.value = remaining <= 0;
  if (remaining <= 0) return;
  const timer = window.setTimeout(() => (groupExpired.value = true), remaining);
  onCleanup(() => window.clearTimeout(timer));
}, { immediate: true });

function jumpTheory() {
  folded.value=false;
  tab.value = "story";
  nextTick(() => document.getElementById("theory-panel")?.scrollIntoView({ behavior: "smooth", block: "start" }));
}

function startSolve() {
  openWriter("guess");
  nextTick(() => input.value?.focus({ preventScroll: true }));
}
const teammates = ref<Set<string>>(new Set());

const isHost = computed(() => (props.state as any)?.host === props.me.id);
const roundIndex = computed(() => (props.state as any)?.round_index ?? 0);

const confirmed = computed(() => props.state?.board?.confirmed?.length ?? 0);
const totalFacts = computed(() => props.state?.board?.total ?? 0);
const revealed = computed(() => props.state?.phase === "revealed");
const tableFlip = computed<TableFlip | null>(() => props.priv?.table_flip ?? null);
const flipRemaining = ref(0);
watch(tableFlip, (flip, _, onCleanup) => {
  const milliseconds = flip?.remaining_ms ?? 0;
  const deadline = performance.now() + milliseconds;
  flipRemaining.value = milliseconds;
  if (!milliseconds) return;
  const timer = window.setInterval(() => {
    flipRemaining.value = Math.max(0, deadline - performance.now());
    if (!flipRemaining.value) window.clearInterval(timer);
  }, 80);
  onCleanup(() => window.clearInterval(timer));
}, { immediate: true });
const asksUsed = computed(() => props.state?.asks_used ?? 0);
const budget = computed(() => props.state?.budget ?? null);
const asksLeft = computed(() => props.priv?.asks_available ?? null);
const lines = computed(() => surfaceLines(props.state?.card));
const hints = computed(() => props.state.board?.openers.filter(Boolean) ?? []);
const discussions = computed(() => props.state.history.filter(item =>
  item.kind === "talk" || item.kind === "system"
  || (item.kind === "banter" && !banterMuted.value)));
const latestBanter = computed(() => discussions.value.filter(item => item.kind === "banter").slice(-1)[0]);
const hintLimit = computed(() => Math.min(props.state.settings?.hints_per_round ?? 3, props.state.board?.openers.length ?? 0));
const hintExhausted = computed(() => hints.value.length >= hintLimit.value);

const seats = computed(() => new Map(props.state.players.map(player => [player.id, player])));
const myseat = computed(() => seats.value.get(props.me.id) ?? { name: props.me.name, id: props.me.id, watching: false, solved: false, gave_up: false, avatar_url: null, guest: props.me.id.startsWith("u-") });
const pranks = computed(() => props.priv?.pranks ?? null);
const uncovered = computed(() => !!pranks.value && (pranks.value.unlock_ms ?? 0) > 0);
const peers = computed(() =>
  (props.state?.players ?? []).filter(
    (p: any) => p.id !== props.me.id && p.online && !p.solved && !p.gave_up && !p.watching
  )
);

const nocturne = computed(() => props.state.card?.tone !== "清汤" && hasCover(props.state.card?.id));
const canPlay = computed(() => !revealed.value && !myseat.value.watching && !myseat.value.solved && !myseat.value.gave_up
  && flipRemaining.value === 0);
const theoryCount = computed(() => props.priv?.theories?.length ?? 0);
const canInput = computed(() => canPlay.value && !uncovered.value && props.online !== false);
const groupProposal = computed(() => canPlay.value && !groupExpired.value ? props.priv?.group_answer : null);

function playerNote(p: PlayerPublic) {
  if (p.solved) return "已通关";
  if (p.concluded || p.gave_up) return "已结束推理 · 旁观中";
  if (p.watching) return "旁观中";
  if (revealed.value) return "本局已结束";
  if (p.theory_submitted || (p.id === props.me.id && props.priv?.theory_submitted)) return "已提交想法 · 继续推理";
  if (props.state.exploration) return "推理中";
  return `推理中 · ${p.asks} 问 · ${p.hits} 钉住`;
}

const retry=ref<any>()
const quotes=ref<{seq:number;text:string}[]>([])
function restoreQuestion(q:any){
  if(drafts.ask.value.trim())return toast("请先处理提问框里的草稿")
  retry.value=q
  replyTo.value=q.reply?{seq:q.reply.seq,name:q.reply.name||'玩家',q:q.reply.q||q.reply.text||''}:null
  surfaceQuote.value=q.surface_quote||null
  quotes.value=q.discussion_refs||[]
  drafts.ask.value=q.text
  openWriter("ask")
}
function quoteChat(seq:number,text:string){
  if(quotes.value.some(q=>q.seq===seq))quotes.value=quotes.value.filter(q=>q.seq!==seq)
  else if(quotes.value.length===3)return toast("每个问题最多引用三条讨论")
  else quotes.value.push({seq,text})
  openWriter("ask")
}
function submit() {
  const text = draft.value.trim();
  if (!text || !canInput.value || (mode.value === "ask" && asksLeft.value === 0)) return;
  const extra: { reply_to?: number; surface_quote?: object } = {};
  if (replyTo.value) extra.reply_to = replyTo.value.seq;
  if (surfaceQuote.value) extra.surface_quote = surfaceQuote.value;
  if (mode.value === "guess") {
    emit("guess", text, peers.value.filter(player => teammates.value.has(player.id)).map(player => player.id));
    teammates.value = new Set();
  } else if (mode.value === "talk") {
    emit("talk", text, extra);
    activity.value = "talk";
  } else {
    activity.value = "qa";
    emit("ask", text, {...extra,retry_id:retry.value?.text===text?retry.value.id:undefined,discussion_refs:quotes.value.map(q=>q.seq)});
    retry.value=undefined;quotes.value=[]
  }
  message.value = "";
  draft.value = "";
  replyTo.value = null;
  surfaceQuote.value = null;
  if (mode.value === "guess") mode.value = "ask";
  writing.value = false;
  if(plain.value)nextTick(()=>input.value?.focus());else input.value?.blur();
}

function useFinding(question: string) {
  if (!canInput.value || draft.value.trim()) return;
  openWriter("ask");
  replyTo.value = null;
  surfaceQuote.value = null;
  draft.value = question;
  nextTick(() => input.value?.focus());
}

function quoteAnswer(item: any) {
  if (!canInput.value || props.practice) return;
  replyTo.value = replyTo.value?.seq === item.seq ? null : { seq: item.seq, name: item.name || "玩家", q: item.q };
  openWriter("ask");
  nextTick(() => input.value?.focus({ preventScroll: true }));
}

function quoteLine(index: number, text: string) {
  const same = surfaceQuote.value?.line === index;
  surfaceQuote.value = same ? null : { line: index, text };
  openWriter("ask");
}

function toggleTeammate(id: string) {
  const next = new Set(teammates.value);
  next.has(id) ? next.delete(id) : next.add(id);
  teammates.value = next;
}

function hint() {
  if (hinting.value) return;
  hinting.value = true;
  emit("hint");
  window.setTimeout(() => (hinting.value = false), 1600);
}

const verdictClass = (a: string) =>
  a === "是" || a === "是。" ? "yes" : a === "否" || a === "否。" || a === "不是。" ? "no" : "neutral";

const reviewLabel = (r?: string | null) => {
  if (r === "pending") return "复核中…";
  if (r === "confirmed") return "已确认";
  if (r === "corrected") return "已改判";
  if (r === "failed") return "复核失败";
  return "";
};
type Tab = "story" | "notes" | "people";
const live = computed(() => !revealed.value && !props.practice && !props.priv?.reveal);
const tab = ref<Tab | null>(props.state.scene ? "story" : null);
const writing = ref(false);
const selected = ref("");
const hostName = computed(() => personaById(props.state.settings.persona).name);
const findings = computed(() => props.state.findings ?? props.state.scene?.found ?? props.state.film?.found ?? []);
const message = ref("");
const replyText = (item: (typeof props.qa)[number]) => {
  const details = [item.split, item.aside || item.comment].filter(Boolean).join(" ");
  if (details || props.practice || props.state.guided || item.corrected || item.a !== "无关。") return details;
  // 有明确判断就直答。无关时按口吻提醒换方向，绝不额外解释剧情。
  const lines: Record<string, string> = {
    relaxed: "这条先放一放吧。",
    archivist: "标为无关，不作反证。",
    storyteller: "这一笔，暂且略过。",
    roaster: "这条岔路，咱就别逛了。",
    whale: "唔，这里捞不到东西。",
    doubao: "这事儿挨不着，换个问法。",
  };
  return lines[props.state.settings.persona || DEFAULT_PERSONA] || "";
};
let timer = 0;
function flash(text: string) {
  clearTimeout(timer);
  message.value = text;
  timer = window.setTimeout(() => message.value = "", 6800);
}
watch(() => props.state.scene?.revision, () => {
  const event = props.state.scene?.last;
  if (event?.note) flash(event.name + "　" + event.note);
});
watch(() => props.qa.at(-1)?.seq, () => {
  const a = props.qa.at(-1);
  if (a) flash(a.name + "　" + a.q + "\n" + hostName.value + "　" + a.a + replyText(a));
});
watch(() => discussions.value.at(-1)?.seq, () => {
  const d = discussions.value.at(-1);
  const list=feed.value
  if(!list || list.scrollHeight-list.clientHeight-list.scrollTop<35 || d?.pid===props.me.id)
    nextTick(bottom)
  else if (d?.kind==="talk")unread.value++
  if (d?.text && d.kind==="talk" && !plain.value) {
    corner.value=d;clearTimeout(cornerTimer);cornerTimer=window.setTimeout(()=>corner.value=undefined,5000)
  }
});
watch(() => props.priv?.guess_feedback, text => { if (text) flash(text); });
watch(() => props.priv?.ask_error, text => { if (text) flash(text); });
watch(() => hints.value.length, () => { if (hints.value.length) tab.value = "notes"; });
watch(() => groupProposal.value?.id, async id => {
  if (!id) return;
  folded.value=false;
  tab.value = "story";
  await nextTick();
  document.getElementById("proposal")?.scrollIntoView({block:"center"});
}, { immediate: true });
function pointTo(label: string) {
  selected.value = label;
  if (props.state.scene && tab.value !== "notes") tab.value = null;
}
function toggle(next: Tab) {
  if (plain.value) {
    if(next==="people")hiddenRoster.value=!hiddenRoster.value
    if(next==="story" || next==="notes")folded.value=!folded.value
    return
  }
  if (next === "story") document.querySelector(".mid")?.scrollTo({ top: 0 });
  if (!props.state.scene && next === "story") tab.value = null;
  else tab.value = tab.value === next ? null : next;
}
function openWriter(next: typeof mode.value) {
  if (!canInput.value) return;
  if(!plain.value)tab.value=null;
  writing.value = true;
  mode.value = next;
  nextTick(() => input.value?.focus({preventScroll: true}));
}
let tabbing = false;
function pointer() { tabbing = false; }
function shortcut(e: KeyboardEvent) {
  if (e.key === "Tab") tabbing = true;
  if (e.defaultPrevented || !live.value || e.isComposing || e.ctrlKey || e.altKey || e.metaKey || e.repeat || document.querySelector("dialog[open]")) return;
  if (e.key === "Escape") {
    if(plain.value && mode.value==="guess"){mode.value="ask";return}
    if (tab.value==="notes" && !plain.value)tab.value=null
    else if (writing.value) writing.value = false;
    else tab.value = null;
    return;
  }
  if ((e.target as HTMLElement)?.closest("input,textarea,select,[contenteditable=true]")) return;
  if(e.key.toLowerCase()==="t"){e.preventDefault();focusTalk();return}
  if (e.key.toLowerCase() === "j") {activity.value="qa";toggle("notes");}
  if (e.key === "Enter" && !(tabbing && (e.target as HTMLElement)?.closest("button"))) {
    e.preventDefault();
    openWriter("ask");
  }
}
onMounted(() => {
  if(feed.value)feed.value.scrollTop=feed.value.scrollHeight;
  window.addEventListener("keydown", shortcut);
  window.addEventListener("pointerdown", pointer);
});
onBeforeUnmount(() => {
  clearTimeout(timer);clearTimeout(cornerTimer);
  window.removeEventListener("pointerdown", pointer);
  window.removeEventListener("keydown", shortcut);
});

</script>

<template>
  <div class="scene" :class="{ nocturne, plain, folded:plain && folded, narrow:plain && hiddenRoster, playing: live && !plain, immersive: live && state.scene }">
    <Ward v-if="live && state.scene?.ward" :key="state.round_id" :scene="state.scene"
      :round="state.round_id" :me="me.id" :active="!tab && !writing && !uncovered && online!==false"
      :can-play="canInput" @select="pointTo" />
    <component :is="state.card.adult ? Afterdark : Investigation" v-else-if="live && state.scene && state.card" :key="state.round_id" :scene="state.scene" :id="state.card.id"
      :round="state.round_id" :can-play="canInput" @select="pointTo" />
    <div class="vignette"></div>

    <div class="stage">
      <header class="topbar">
        <BrandMark />
        <nav class="nav">
          <button @click="emit('leave')"><Icon name="door" :size="15" /> 退出房间</button>
          <button v-if="!S.guest&&!state.scene" @click="openDesk('账号与反馈')">反馈</button>
          <button v-if="priv.can_give_up && !state.guided && !state.theories" @click="giveUp">个人揭底</button>
          <template v-if="live">
            <button :class="{on:tab==='story'}" @click="toggle('story')">{{ state.card?.title }} · 汤面</button>
            <button v-if="!plain" :class="{on:tab==='notes'}" @click="toggle('notes')">调查记录　J</button>
            <button :class="{on:tab==='people'}" @click="toggle('people')">{{ state.players.length }} 人{{ plain ? hiddenRoster?" · 展开":" · 收起" : "" }}</button>
          </template>
          <button v-if="state.theories && (!live || plain)" type="button" @click="jumpTheory">
            <Icon name="book" :size="15" /> 我的猜想
            <span v-if="theoryCount" class="nav-badge">{{ theoryCount }}</span>
          </button>
        </nav>
        <div class="meta">
          <span class="tag mute">房间 {{ state.room }}</span>
          <span class="tag mute">第 {{ state.guided?.step ?? roundIndex }}<template v-if="state.guided">/{{ state.guided.total }}</template> 碗</span>
          <span class="tag mute">{{ asksUsed }} 问{{ budget ? ` / ${budget}` : "" }}</span>
          <button v-if="isHost && !state.guided && !practice" class="end-round" :disabled="!!state.vote" @click="finish">
            <Icon name="door" :size="13" /> {{ revealed ? "回到房间" : "结束本轮" }}
          </button>
          <button v-if="isHost && state.guided && !revealed" class="end-round"
            @click="emit('guided', 'reveal')">全桌揭底</button>
          <button v-if="isHost && state.guided && revealed" class="end-round"
            @click="state.guided.step < state.guided.total ? emit('guided', 'advance') : emit('guided', 'continue', state.guided.recommendation?.id)">
            {{ state.guided.step < state.guided.total ? "下一碗" : state.guided.recommendation ? "开推荐中汤" : "进入普通选汤" }}
          </button>
          <div class="me">
            <PlayerAvatar :name="myseat.name" :url="myseat.avatar_url" :guest="myseat.guest" />
            <div class="me-txt">
              <b>{{ myseat.name }}</b>
              <span>{{ revealed ? "本局已揭底" : "推理中" }}</span>
            </div>
          </div>
        </div>
      </header>

      <div class="grid" :class="{ composing: canPlay }">
        <aside class="col-left" v-show="!live || (plain ? !hiddenRoster : tab==='people')">
          <section class="panel roomcard">
            <div class="rc-head"><span>推理对局 · 房间 #{{ state.room }}</span></div>
            <h2>{{ state.players?.length || 0 }} 人局</h2>
            <div class="badges">
              <span class="tag wine"><i class="live"></i> {{ revealed ? "已揭底" : "进行中" }}</span>
              <span v-if="plain && budget" class="tag mute">全队余 {{ Math.max(0,budget-asksUsed) }} 问</span>
              <span v-if="asksLeft !== null" class="tag mute">我可问 {{ asksLeft }} 次</span>

            </div>
          </section>

          <section class="panel roster">
            <div class="panel-head"><Icon name="users" :size="14" /> 玩家 <span class="count">{{ state.players?.length || 0 }}</span></div>
            <ul>
              <li v-for="p in state.players" :key="p.id">
                <PlayerAvatar :name="p.name" :url="p.avatar_url" :guest="p.guest" />
                <div class="p-body">
                  <div class="p-head">
                    <button v-if="!p.guest&&!S.guest" @click="openDesk('玩家档案',p)">{{p.name}}</button><b v-else>{{p.name}}</b>

                    <span v-if="p.id === state.host" class="tag wine">房主</span>
                    <span v-if="p.id === myseat.id" class="me-flag">（我）</span>
                    <span class="dot-state" :class="{ off: !p.online }"></span>
                  </div>
                  <small>{{ playerNote(p) }}</small>
                </div>
              </li>
            </ul>
          </section>

          <section class="panel info">
            <div class="panel-head"><Icon name="help" :size="13" /> 本局信息</div>
            <dl>
              <div><dt>汤面难度</dt><dd><span class="tag wine">{{ state.card?.difficulty ?? "—" }}</span></dd></div>
              <div><dt>题材标签</dt><dd>{{ state.card?.flavor }}</dd></div>
              <div><dt>{{ state.exploration ? "全桌确认" : "已钉事实" }}</dt>
                <dd>{{ state.exploration ? `${state.exploration.totals.found} 条` : `${confirmed} / ${totalFacts}` }}</dd></div>
            </dl>
          </section>

          <section class="panel watchbox" v-if="!revealed && myseat.watching && !myseat.solved && !myseat.gave_up">
            <div class="panel-head"><Icon name="eye" :size="13" /> 你在旁观</div>
            <p>可以继续看别人推理，随时回到现场。</p>
            <button class="btn wide" @click="emit('unwatch')">回到现场</button>
          </section>
        </aside>

        <button class="reopen panel" v-if="plain && folded" @click="folded=false">{{state.card?.title}}　·　展开汤面 ↓</button>
        <main class="mid" v-show="!live || (plain ? !folded : tab==='story')">
            <button v-if="plain" class="btn fold-action" @click="folded=true">收起汤面 ↑</button>
            <button v-if="live && state.scene" class="dismiss" @click="tab=null">收起汤面　×</button>
            <FilmViewer v-if="state.film && state.card" :card="state.card" :film="state.film"
              :round="state.round_id" :can-play="canInput" :can-ask="canInput && !draft.trim() && asksLeft !== 0"
              @ask="useFinding" />
            <div v-else-if="state.card && hasCover(state.card.id)" class="engraving">
              <PuzzleCover :card="state.card" :resolution="960" />
            </div>
            <article class="sheet">
              <span class="clip"></span>
              <div class="sheet-inner">
                <figure v-if="!hasCover(state.card?.id)" class="polaroid"><PuzzleCover :card="state.card" /></figure>
                <span class="kicker">汤面</span>
                <h1>{{ state.card?.title }}</h1>
                <div class="body-text">
                  <p
                    v-for="(line, i) in lines" :key="i"
                    class="q-line" :class="{ quoted: surfaceQuote?.line === i }"
                  ><button v-if="canInput && !practice" type="button" :aria-pressed="surfaceQuote?.line === i"
                      @click="quoteLine(i, line)">{{ line }}</button><template v-else>{{ line }}</template></p>
                </div>
              </div>
              <div class="stains"></div>
            </article>

          <button v-if="live && state.scene" class="enter btn btn-primary" @click="tab=null">进入现场</button>

          <PreviousRoundReview v-if="state.previous_round" :previous="state.previous_round"
            :mine="priv?.previous_round" :online="online" />
          <SoupVote v-if="revealed && !practice && !state.guided" :state="state" :online="online" :voted-for="priv.voted_for" next />
          <SoupRating v-if="revealed && priv.can_rate" :round="state.round_id" />

          <ExplorationReview v-if="revealed && state.exploration"
            :summary="state.exploration" :chain="state.causal_chain" />
          <CausalReview v-else-if="revealed" :chain="state.causal_chain" :tone="state.card?.tone" />

          <section v-if="priv?.reveal" class="panel reveal">
            <h2>{{ revealed ? "汤底" : "汤底 · 仅自己可见" }}</h2>
            <p>{{ priv.reveal.truth }}</p>
            <p v-if="priv.reveal.core && priv.reveal.core !== priv.reveal.truth" class="dim">{{ priv.reveal.core }}</p>
          </section>
          <AnswerFitReview v-if="priv?.reveal && priv?.answer_fit" :fit="priv.answer_fit" :theories="priv.theories"
            :round-id="state.round_id" :online="online" @analyze="version => requestAnswerFit(state.round_id, version)" />
          <RoundAwardsReview v-if="revealed && state.round_awards" :awards="state.round_awards" />

          <section id="proposal" v-if="groupProposal" class="panel reveal">
            <h2>{{ groupProposal.author }} 发起共同交答</h2>
            <p>{{ groupProposal.text }}</p>
            <p class="dim">{{ groupProposal.members.join("、") }} · {{ groupProposal.confirmed }}/{{ groupProposal.members.length }} 人已确认</p>
            <div class="group-actions">
              <button v-if="!groupProposal.accepted" class="btn primary" @click="emit('group-reply', groupProposal.id, true)">确认答案</button>
              <button class="btn" @click="emit('group-reply', groupProposal.id, false)">{{ groupProposal.accepted ? "撤回确认" : "不参与" }}</button>
            </div>
          </section>

          <p v-if="priv?.guess_feedback" class="feedback">
            <Icon name="crown" :size="12" /> {{ priv.guess_feedback }}
          </p>

          <TheoryPanel
            v-if="state.theories"
            :mine="priv.theories ?? []"
            :shared="state.theories"
            :can-submit="canPlay && priv.can_submit_theory === true"
            :can-conclude="canPlay && priv.can_conclude === true"
            :can-solve="canInput"
            :online="online !== false"
            @submit="(text, isPublic, revises) => emit('submit-theory', text, isPublic, revises)"
            @conclude="(text, isPublic, revises) => emit('conclude-theory', text, isPublic, revises)"
            @solve="startSolve"
          />

          <HostBanter v-if="!live && !revealed && activity === 'qa' && latestBanter"
            :key="latestBanter.seq" :persona="latestBanter.persona ?? DEFAULT_PERSONA"
            :text="latestBanter.text ?? ''" :at="banterTime(latestBanter.created_at)"
            @mute="setBanterMuted(true)" />
          <button v-if="!revealed && banterMuted && state.settings.banter_enabled && !practice && !state.guided"
            class="banter-restore" type="button" @click="setBanterMuted(false)">恢复主持人插话</button>

        </main>

          <div v-if="!plain && live && corner && tab!=='notes'" :style="chatColor(corner.chat_color)" class="corner chat-bubble">{{corner.name}}　{{corner.text}}　[T]</div>
          <div v-if="live && !plain && !writing && !uncovered" class="dock">
            <div aria-live="polite" class="subtitle" v-if="tab!=='notes' && (message || priv.pending_asks)">
              {{ message || '主持人正在判答…' }}
            </div>
            <div class="tools" v-if="canPlay">
              <button class="primary-action" @click="openWriter('ask')">问{{ hostName }}　↵</button>
              <button @click="focusTalk">发言 T</button>
              <button @click="openWriter('guess')">还原真相</button>
              <button v-if="state.theories" @click="jumpTheory">记下猜想</button>
              <small v-if="asksLeft!==null">余 {{ asksLeft }} 问</small>
            </div>
            <button v-else-if="myseat.watching && !myseat.solved && !myseat.gave_up" class="btn" @click="emit('unwatch')">回到现场</button>
          </div>
          <footer v-if="canPlay && (!live || writing || uncovered || plain)" class="ask-bar" :class="{ stained: uncovered }">
            <p class="dim" v-if="plain && (priv.ask_error || priv.pending_asks)">{{priv.ask_error || '主持人正在判答…'}}</p>
            <button v-if="live && !plain" class="dismiss" @click="writing=false">收起　Esc</button>
            <div v-if="uncovered" class="prank-cover">
              <span class="stain-label">输入框被糊住了</span>
              <button class="btn" @click="emit('wash')">清水清洗（{{ pranks.wash_cost }} 问）</button>
            </div>

            <button v-if="selected && mode==='ask' && !draft.startsWith(selected)" class="btn" @click="draft=selected+'，'+draft; input?.focus()">带入物件 · {{ selected }}</button>
            <div v-if="mode==='ask' && quotes.length" class="draft-chip">
              <button v-for="q in quotes" :key="q.seq" @click="quoteChat(q.seq,q.text)">{{q.text.slice(0,16)}} ×</button>
            </div>
            <div v-if="replyTo && mode !== 'guess'" class="draft-chip">
              <Icon name="chat" :size="12" />
              引用 {{ replyTo.name }}「{{ replyTo.q.slice(0, 22) }}…」
              <button @click="replyTo = null"><Icon name="x" :size="11" /></button>
            </div>
            <div v-if="surfaceQuote && mode !== 'guess'" class="draft-chip">
              <Icon name="book" :size="12" />
              引用汤面「{{ surfaceQuote.text.slice(0, 22) }}…」
              <button @click="surfaceQuote = null"><Icon name="x" :size="11" /></button>
            </div>

            <div v-if="mode === 'guess' && peers.length" class="team-chip">
              <span>选队友发起共同作答</span>
              <button
                v-for="p in peers" :key="p.id" class="tm"
                :class="{ on: teammates.has(p.id) }" @click="toggleTeammate(p.id)"
              >{{ p.name }}</button>
            </div>

            <div class="field big">
              <Icon :name="mode === 'guess' ? 'target' : mode === 'talk' ? 'chat' : 'help'" :size="15" class="dim" />
              <input
                ref="input"
                v-model="draft"
                :disabled="!canInput"
                :placeholder="mode === 'guess' ? '写下你的完整推理…' : mode === 'talk' ? '和同桌说点什么' : '从一个反常细节问起…'"
                :maxlength="mode === 'talk' ? 200 : mode === 'ask' ? 400 : 1000"
                @keydown.enter="!$event.isComposing && ($event.preventDefault(), submit())"
              />
              <span class="counter">{{ draft.length }}</span>
            </div>

            <div class="ask-actions">
              <div class="compose-modes" role="group" aria-label="输入方式">
                <button v-for="option in ([['ask', '提问'], ['talk', '发言'], ['guess', '尝试完整通关']] as const)"
                  v-show="!live || option[0]!=='talk'" :key="option[0]" type="button" class="btn" :aria-pressed="mode === option[0]"
                  @click="mode = option[0]; input?.focus()">{{ option[1] }}</button>
              </div>
              <button class="btn btn-primary" :disabled="!canInput || !draft.trim() || (mode === 'ask' && asksLeft === 0)" @click="submit">
                {{ mode === "guess" ? "提交完整答案" : mode === "talk" ? "发送发言" : "发送问题" }}
              </button>
              <button class="btn" :disabled="hinting || hintExhausted || online === false || (asksLeft !== null && asksLeft < state.hint_cost)" @click="hint">
                <Icon name="bulb" :size="14" /> {{ hintExhausted ? "方向已领完" : `提示（${state.hint_cost ? state.hint_cost + " 问" : "免费"}）` }}
              </button>
            </div>

            <div class="side-actions">
              <button v-if="!myseat.watching && !myseat.solved && !myseat.gave_up" class="mini-act" @click="emit('watch')">先旁观</button>
            </div>
          </footer>

        <aside class="col-right" v-show="!live || plain || tab==='notes'">
          <button v-if="live && !plain" class="dismiss" @click="tab=null">收起记录　J</button>
          <section class="findings" v-if="!plain && findings.length">
            <h3>现场发现</h3>
            <p v-for="item of findings" :key="item.note"><b>{{ item.name }}</b>　{{ item.note }}</p>
          </section>
          <section class="panel qa">
            <div class="tabs" v-if="!plain">
              <button :class="{ on: activity === 'qa' }" :aria-pressed="activity === 'qa'" @click="activity = 'qa'">
                <Icon name="help" :size="13" /> 问答记录
              </button>
              <button :class="{ on: activity === 'talk' }" :aria-pressed="activity === 'talk'" @click="activity = 'talk'">
                <Icon name="chat" :size="13" /> 队友发言
              </button>
            </div>
            <div class="panel-head" v-if="plain">问答 {{results.length}}<input type="search" class="qa-search" placeholder="搜索问题或玩家" v-model="query" aria-label="搜索问答"></div>
            <ul v-show="plain || activity === 'qa'" class="qalist">
              <li v-if="priv.questions?.length && !query"><MyQuestions :can-retry="canInput" @retry="restoreQuestion"/></li>
              <li v-if="plain && query && !results.length" class="qa-empty">没有匹配的判答</li>
              <li v-if="plain && !query && state.board?.clues?.length" class="findings">
                <details><summary>已判线索 · {{state.board.clues.length}}</summary>
                  <p v-for="c in state.board.clues" :key="c.seq"><button @click="query=c.q">{{c.a}} · {{c.label}}</button>
                  <button v-if="c.seq && canInput" @click="followClue(c.seq,!priv.followed_clues?.includes(c.seq))">{{priv.followed_clues?.includes(c.seq)?'取消关注':'关注'}}</button></p>
                </details>
              </li>
              <li v-if="plain && findings.length" class="findings"><details open><summary>现场发现</summary><p v-for="item in findings" :key="item.note">{{item.name}}　{{item.note}}</p></details></li>
              <li v-if="plain && hints.length" class="dim">方向　{{hints.join(' / ')}}</li>
              <li v-for="item in results" :key="item.seq" :class="{ quoted: replyTo?.seq === item.seq }">
                <PlayerAvatar :name="item.name" :url="seats.get(item.pid ?? '')?.avatar_url" :guest="item.pid?.startsWith('u-')" />
                <div class="q-body chat-bubble" :class="{ own: item.self }" :style="chatColor(item.chat_color)">
                  <div class="q-head">
                    <b>{{ item.name }}</b>
                    <span v-if="item.self" class="self">我</span>
                    <span class="q-actions">
                      <button v-if="canInput && !practice" class="re" @click="quoteAnswer(item)">引用</button>
                      <button
                        v-if="canPlay && !practice && !item.self && (!item.review || item.review==='failed')" class="re"
                        title="让主持人重判这一条" @click="emit('review', item.seq)"
                      >{{item.review==='failed'?'重试复核':'值得一判'}}</button>
                    </span>
                  </div>
                  <p class="q">{{ item.q }}</p>
                  <div class="a-row">
                    <span class="judge"><Icon name="crown" :size="10" /> {{ hostName }} · 主持人</span>
                  </div>
                  <span class="verdict" :class="verdictClass(item.a)">{{ item.a }}</span>
                  <span class="reply-text">{{ replyText(item) }}</span>
                  <span v-if="item.review" class="review-flag" :class="item.review">{{ reviewLabel(item.review) }}</span>
                  <span v-if="item.corrected && item.original" class="review-note">原判「{{ item.original }}」</span>
                </div>
              </li>
              <li v-if="!qa.length && !query" class="qa-empty">还没有人提问。可以从汤面的反常细节问起。</li>
            </ul>
            </section>
          <section class="panel qa chatter" v-show="plain || activity==='talk'">
            <div v-if="plain" class="panel-head">队友聊天　T<button v-if="unread" class="new-talk" @click="bottom">{{unread}} 条新消息 ↓</button></div>
            <ul ref="feed" @scroll="scrolled" class="qalist">
              <li v-for="message in discussions" :key="message.seq" class="discussion">
                <HostBanter v-if="message.kind === 'banter'" :persona="message.persona ?? DEFAULT_PERSONA"
                  :text="message.text ?? ''" :at="banterTime(message.created_at)" @mute="setBanterMuted(true)" />
                <div v-else class="q-body" :class="{ 'chat-bubble': message.kind === 'talk', own: message.pid === me.id }"
                  :style="chatColor(message.chat_color)">
                  <div class="q-head"><b>{{ message.name || "系统" }}</b><small v-if="message.pid===me.id">我</small></div>
                  <p class="q">{{ message.phrase ?? message.text }}</p>
                  <button v-if="canInput && !practice && message.kind === 'talk'" class="re"
                    @click="quoteChat(message.seq,message.text||'')">{{quotes.some(q=>q.seq===message.seq)?'取消引用':'接着这条思路提问'}}</button>
                  <button v-if="canInput && !state.exploration && message.kind === 'talk' && message.pid === me.id && message.text"
                    class="re" @click="emit('judge-talk', message.text)">请主持人判定</button>
                </div>
              </li>
              <li v-if="!discussions.length" class="qa-empty">暂无讨论。</li>
            </ul>
            <form class="chat-entry" v-if="live && canPlay" @submit.prevent="sendChat">
              <input class="field" ref="chatInput" v-model="chatDraft" :disabled="!canInput" maxlength="200" placeholder="给队友发消息" aria-label="队友聊天" />
              <button class="btn" :disabled="!canInput || !chatDraft.trim()">发送</button>
            </form>
          </section>

          <section class="panel hints" v-if="!plain && hints.length">
            <div class="panel-head"><Icon name="bulb" :size="13" /> 本轮方向</div>
            <ul><li v-for="(h, i) in hints" :key="i">{{ h }}</li></ul>
          </section>

        </aside>
      </div>

    </div>
  </div>
</template>

<style scoped>
.qa-search{flex:1;min-width:0;margin-left:9px;background:#0b1114;color:#eee;border:1px solid #ffffff21;border-radius:5px;padding:4px 8px;font:12px var(--sans)}
.new-talk{margin-left:auto;color:#ecc38f}
.banter-restore { align-self: flex-start; min-height: 40px; color: var(--c-paper); font-size: 12px; }
.q-body.chat-bubble { padding: 8px 10px; }
.scene {
  position: relative;
  min-height: 100vh;
  background: var(--room-light);
  overflow: hidden;
}
/* 台灯暖光：浮在最上层但不挡交互，给整屏一点"桌面被照亮"的温度 */
.scene.nocturne { background: radial-gradient(ellipse at 51% -20%, var(--c-stone), var(--c-ink) 78%); }
.scene.nocturne::after { display: none; }
.nocturne .sheet:not(.compact) { padding: 20px 26px; }
.nocturne .sheet:not(.compact) h1 { font-size: 29px; margin-bottom: 12px; }
.nocturne .sheet:not(.compact) .body-text { line-height: 1.9; }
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
.nav-badge { display: inline-grid; place-items: center; min-width: 15px; height: 15px; padding: 0 4px; color: #f2e3cf; font-family: var(--font-mono); font-size: 9px; background: rgba(122,22,26,.75); border-radius: 8px; }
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
  flex: 0 0 auto; min-height: 0;
  padding: 26px 32px;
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
.sheet-inner { position: relative; z-index: 1; display: flow-root; }
.kicker {
  display: inline-block; padding: 1px 8px; margin-bottom: 8px;
  font-size: 10.5px; letter-spacing: .3em; color: #f3e6d6;
  background: rgba(140,26,30,.85); border-radius: 2px;
}
.sheet h1 { font-size: 38px; letter-spacing: .1em; color: #1d170e; margin-bottom: 18px; text-shadow: 0 1px 0 rgba(255,250,235,.5); }
.body-text p + p { margin-top: 10px; }
.body-text { font-size: 14.5px; line-height: 2.15; color: #2e2517; letter-spacing: .02em; white-space: pre-line; }
.goal { margin-top: 22px; padding-top: 14px; border-top: 1px dashed rgba(90,70,40,.35); font-size: 12.5px; line-height: 1.9; color: #5a4630; }
.goal b { color: #8c2f28; }
.engraving { height: clamp(156px, 25vh, 280px); border: 1px solid var(--line-strong); }
.polaroid {
  position: relative; float: right; margin: 4px 0 12px 18px;
  width: clamp(76px, 20%, 156px); aspect-ratio: 4/4;
  padding: 5px 5px 17px;
  background: linear-gradient(165deg, #e6dcc4, #cdbfa0);
  box-shadow: 0 14px 30px rgba(0,0,0,.5);
  transform: rotate(2.2deg);
  z-index: 2;
}

/* 阅读和书写分区，输入区不随正文滚走。 */
@media (min-width: 821px) {
  .grid.composing { grid-template-rows: minmax(0,1fr) auto; }
  .composing .col-left, .composing .col-right { grid-row: 1 / span 2; }
  .composing .col-right { grid-column: 3; }
  .ask-bar { grid-column: 2; grid-row: 2; min-width: 0; }
}

.ask-bar { flex: none; display: flex; flex-direction: column; gap: 10px; }
.field.big { padding: 11px 14px; }
.counter { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-mute); }
.ask-actions { display: flex; gap: 6px; }
.ask-actions .btn { flex: 1; justify-content: center; min-height: 42px; padding: 8px; font-size: 12.5px; white-space: nowrap; }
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
.mid, .col-left, .col-right { overflow-y: auto; min-width: 0; }
.sheet.compact { padding: 14px 22px; }
.sheet.compact h1 { font-size: 24px; margin-bottom: 0; }
.sheet.compact .clip { display: none; }
.sheet.compact .polaroid { width: clamp(63px, 13%, 93px); padding-bottom: 11px; margin-bottom: 0; }
.surface-toggle { color: #51291d; text-decoration: underline; padding: 6px 0; }
.mid > * { flex-shrink: 0; }
.compose-modes, .group-actions { display: flex; flex-wrap: wrap; gap: 5px; }
.compose-modes button[aria-pressed="true"] { border-color: var(--c-paper); color: #f0e6d6; }
.ask-actions { flex-wrap: wrap; }
.q-line button { width: 100%; color: inherit; text-align: left; }
.reveal { padding: 15px 18px; }
.reveal h2 { font-size: 16px; margin-bottom: 7px; }
.reveal p { white-space: pre-line; overflow-wrap: anywhere; margin-bottom: 7px; }
.discussion .q { overflow-wrap: anywhere; white-space: pre-line; }
@media (max-width: 1100px) {
  .grid { grid-template-columns: minmax(160px, 1fr) minmax(0, 3fr) minmax(215px, 1.4fr); gap: 12px; }
}
@media (max-width: 820px) {
  .stage { height: auto; padding: 0 12px 16px; }
  .topbar { height: auto; flex-wrap: wrap; gap: 8px 16px; padding: 12px 0; }
  .meta { margin-left: 0; flex-wrap: wrap; gap: 7px; }
  .meta .me { display: none; }
  .grid { display: flex; flex: none; flex-direction: column; }
  .mid, .col-left, .col-right { overflow: visible; }
  .mid { order: -2; }
  .grid.composing { padding-bottom: calc(166px + env(safe-area-inset-bottom)); }
  .ask-bar {
    position: fixed; inset: auto 0 0; z-index: 5; padding: 8px 12px calc(8px + env(safe-area-inset-bottom));
    background: var(--bg-panel-solid); border-top: 1px solid var(--line-strong); gap: 6px;
    max-height: 48dvh; overflow-y: auto;
  }
  .ask-bar .side-actions { position: absolute; right: 10px; top: 9px; margin: 0; }
  .ask-bar .field.big { padding-right: 78px; }
  .ask-bar:has(.team-chip, .draft-chip, .prank-cover) .side-actions { position: static; }
  .compose-modes { flex: 1 0 100%; }
  .ask-bar .btn { font-size: 12px; }
  .ask-bar input { font-size: 16px; }
  .nocturne .sheet:not(.compact) { padding: 20px; }
  .scene:has(.ask-bar) { scroll-padding-bottom: 170px; }
  .stage :is(button, summary, input, #theory-panel) { scroll-margin-bottom: 170px; }
  .topbar .nav button { padding: 6px; }
  .sheet h1 { font-size: 28px; }
  .col-right { order: -1; }
  .qa { min-height: 180px; max-height: 420px; }
}

.plain .topbar {background:linear-gradient(#070c10de,#070c1040)}
.plain .ask-bar {background:#0c1216ed;border:1px solid #bead8a44;padding:10px;border-radius:10px}
.plain .ask-bar input,.chat-entry input {color:#f3e7d6}
.plain .ask-bar input::placeholder,.chat-entry input::placeholder {color:#a9a398}
.plain .engraving {max-height:16vh}
.plain .grid {grid-template-columns:clamp(185px,17vw,250px) minmax(0,1fr) clamp(310px,29vw,480px);grid-template-rows:auto minmax(0,1fr) minmax(0,.5fr) auto;gap:10px 16px}
.plain.narrow .grid {grid-template-columns:0 minmax(0,1fr) clamp(310px,33vw,520px)}
.plain .col-left {grid-area:1/1/5/2}
.plain .col-right {display:contents}
.plain .mid {grid-area:1/2/4/3;overflow:auto}
.plain .ask-bar {grid-area:4/2/5/3;position:static;max-height:36vh;overflow:auto}
.plain .qa {grid-area:1/3/3/4;min-height:0}
.plain .qa.chatter {grid-area:3/3/5/4}
.plain.folded .qa {grid-area:2/2/4/3}
.plain.folded .chatter {grid-area:1/3/5/4}
.reopen {grid-area:1/2/2/3;padding:12px;color:var(--c-paper)}
.fold-action {align-self:flex-end}
.plain .qalist li {flex:none}
.plain .q {font-size:14px;color:#e3d9cb}
.plain .chat-bubble.own,.playing .chat-bubble.own {--bubble-hue:var(--speaker-hue);border-left-width:3px}
.playing .qa:has(.tabs)+.chatter {min-height:180px}
.playing .qa:has(.qalist[style*="display: none"]){flex:none; min-height:0}
.chat-entry {display:flex;gap:6px;padding:10px}
.chat-entry input {min-width:0;flex:1;color:var(--text)}
.corner {position:fixed;bottom:19%;left:3%;width:min(26vw,350px);padding:10px;backdrop-filter:blur(15px);color:white;pointer-events:none}
.plain .topbar {gap:12px}
.plain .nav button {padding:6px}
.plain .meta {gap:8px}
@media(max-width:1200px){.plain .meta .tag,.plain .me {display:none}}
</style>

<style scoped>
/* 交答反馈 */
.feedback {
  flex: none; margin-bottom: 8px;
  display: flex; align-items: center; gap: 7px;
  padding: 9px 14px; border-radius: 8px;
  background: rgba(122, 22, 26, .22);
  border: 1px solid rgba(166, 42, 47, .4);
  color: #e0c3bd; font-size: 12.5px; line-height: 1.6;
}
.hints ul { padding: 8px 16px 12px; display: flex; flex-direction: column; gap: 7px; }
.hints li { font-size: 11.5px; line-height: 1.7; color: #cbbfa8; border-left: 2px solid rgba(217,162,108,.45); padding-left: 9px; }
.end-round {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 5px 11px; border-radius: 7px; font-size: 11.5px;
  color: #e39b95; border: 1px solid rgba(184,72,72,.42); background: rgba(122,22,26,.2);
}
.end-round:hover { background: rgba(122,22,26,.34); border-color: rgba(184,72,72,.7); }
.nav a { display: flex; align-items: center; gap: 6px; padding: 8px 12px; border-radius: 8px; font-size: 13px; color: var(--text-dim); text-decoration: none; }
.nav a:hover { color: var(--text); background: rgba(197,181,154,.06); }
.ask-actions .btn.primary { border-color: rgba(217,162,108,.45); }
.ask-actions .btn.on { background: linear-gradient(180deg, #b93136 0%, #8a1a1f 100%); }
.qa-empty { color: var(--text-mute); font-size: 11.5px; padding: 8px 2px; }
</style>

<style scoped>
/* ---------- 引用 / 组队 ---------- */
.q-line { cursor: pointer; border-radius: 3px; padding: 1px 3px; margin: 0 -3px; transition: background .14s; }
.q-line:hover { background: rgba(140, 26, 30, .1); }
.q-line.quoted { background: rgba(140, 26, 30, .18); box-shadow: inset 3px 0 0 rgba(140, 26, 30, .7); }

.draft-chip, .team-chip {
  flex: none; display: flex; align-items: center; gap: 7px; flex-wrap: wrap;
  padding: 6px 10px; margin-bottom: 6px; border-radius: 7px;
  background: rgba(122, 22, 26, .18); border: 1px solid rgba(166, 42, 47, .38);
  font-size: 11.5px; color: #ddc7c0;
}
.team-chip { background: rgba(43, 50, 56, .5); border-color: var(--line-strong); color: #cdc5b6; }
.draft-chip button { color: #e6b0ac; display: grid; place-items: center; margin-left: 2px; }
.tm {
  padding: 2px 9px; border-radius: 999px; font-size: 11px;
  border: 1px solid var(--line); color: var(--text-dim);
}
.tm.on { background: rgba(166, 42, 47, .35); border-color: rgba(217, 162, 108, .5); color: #f0dcc0; }

/* ---------- 次要动作 ---------- */
.side-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
.mini-act {
  padding: 5px 11px; border-radius: 999px; font-size: 11px;
  border: 1px solid var(--line); color: var(--text-dim);
  background: rgba(43, 50, 56, .35);
}
.mini-act:hover { color: var(--text); border-color: var(--line-strong); }
.mini-act.warn { color: #e0b06a; border-color: rgba(217, 164, 65, .35); }

/* ---------- 复核 ---------- */
.q-actions { margin-left: auto; display: flex; gap: 4px; }
.re {
  font-size: 10px; padding: 1px 7px; border-radius: 4px;
  color: var(--text-mute); border: 1px solid transparent;
  opacity: 0; transition: .14s;
}
.qalist li:hover .re, .qalist li:focus-within .re { opacity: 1; }
@media (hover: none) { .qalist .re { opacity: 1; } }
.re:hover { color: #e6b0ac; border-color: rgba(166, 42, 47, .45); background: rgba(122, 22, 26, .2); }
.review-flag {
  display: inline-block; margin-left: 7px; padding: 1px 7px; border-radius: 4px;
  font-size: 10px; color: var(--text-mute); background: rgba(197, 181, 154, .08);
}
.review-flag.pending { color: #e8c98d; }
.review-flag.confirmed { color: #9ed4b3; }
.review-flag.corrected { color: #e6b0ac; background: rgba(122, 22, 26, .3); }
.review-flag.failed { color: #e39b95; }
.review-note { display: block; margin-top: 3px; font-size: 10px; color: var(--text-mute); }
.qalist li.quoted { outline: 1px solid rgba(166, 42, 47, .5); border-radius: 8px; }

.stained .field { background: radial-gradient(ellipse at 34% 12%, #77412391, transparent 54%), var(--bg-sunken); }
.prank-cover {
  flex: none; display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 10px 14px; margin-bottom: 8px; border-radius: 9px;
  background: rgba(72, 48, 24, .6); border: 1px dashed rgba(217, 164, 65, .5);
  font-size: 12.5px; color: #e0c9a8;
}
.stain-label { display: inline-flex; align-items: center; gap: 9px; }
.stain-label::before { content: ""; width: 16px; height: 10px; border-radius: 46% 56% 44% 52%;
  background: radial-gradient(at 35% 23%, #a67850, #684127 65%, #422b1e); transform: rotate(-12deg); }

.watchbox p { padding: 8px 16px 10px; font-size: 11.5px; color: var(--text-mute); line-height: 1.7; }
.watchbox .btn { margin: 0 16px 12px; padding: 9px; font-size: 12px; }

.immersive .vignette { opacity:.36; }
.playing .stage { pointer-events:none; max-width:none; }
.playing :is(.topbar,.mid,.col-right,.col-left,.tools,.ask-bar,.dock>button) { pointer-events:auto; }
.playing .topbar { padding:0 1vw; background:linear-gradient(#05080ad9,transparent); }
.playing .grid { display:block; position:relative; }
.playing .mid,.playing .col-right,.playing .col-left,.playing .ask-bar,.tools {
  background:#0d1012f2; border:1px solid #bba8824d; box-shadow:0 10px 44px #0008; backdrop-filter:blur(16px);
}
.playing .mid { position:absolute; inset:1vh 0 82px; margin:auto; width:min(730px,70vw); padding:18px; }
.immersive .mid { width:min(542px,47vw); height:fit-content; max-height:calc(100dvh - 170px); }
.immersive .mid .sheet { background:none; box-shadow:none; color:#dbcfbc; padding:8px 20px; transform:none; }
.immersive .mid :is(.clip,.stains,.engraving,.kicker) {display:none}
.immersive .mid :is(h1,.q-line,.q-line button,.body-text) { color:#eddfc8; }
.immersive .mid h1 { letter-spacing:.2em; }
.playing .col-right,.playing .col-left { position:absolute; top:10px; right:0; bottom:80px; padding:12px; width:min(425px,44vw); z-index:3; }
.playing .col-left { left:0; right:auto; height:fit-content; max-height:75vh; }
.playing .qa { min-height:250px; }
.playing .q,.playing .verdict {font-size:14px;}
.playing .verdict { margin-right:6px; }
.playing .findings {max-height:30vh;overflow-y:auto;flex-shrink:0;}
.findings p,.reply-text { font-size:14px; color:#d5c7ae; line-height:1.65; overflow-wrap:anywhere; }
.findings p { margin:10px 0; }
.findings b,.findings h3 { color:var(--c-amber); font-size:13px; }
.dismiss { margin-left:auto; color:var(--text-dim); font-size:13px; padding:6px 12px; }
.dismiss:hover { color:white; }
.dock,.playing .ask-bar { position:absolute; bottom:10px; left:50%; transform:translateX(-50%); z-index:5; }
.dock { display:flex; flex-direction:column; align-items:center; gap:16px; width:min(720px,80vw); }
.tools { display:flex; align-items:center; color:#e7d8c1; }
.tools button,.tools small { padding:14px 20px; font-size:14px; letter-spacing:.06em; }
.tools .primary-action { background:#661d1b; }
.tools button:hover { background:#70352c; color:#fff; }
.tools small { color:#bdae96; font-size:12px; }
.scene:has(.ward) .vignette, .scene:has(.ward)::after {display:none}
.scene:has(.ward.is-walking) :is(.topbar,.tools) { opacity:0; pointer-events:none; }
.scene:has(.ward.is-walking) .dock {bottom:8vh}
.scene:has(.ward.is-walking .reading) .subtitle { display:none }
.scene:has(.lift) .subtitle { position:fixed; top:12%; right:20%; max-width:48vw; }
.subtitle { white-space:pre-line; overflow-wrap:anywhere; max-height:25vh; overflow:auto; pointer-events:auto; font:17px/1.85 var(--font-display); color:#fff2d7; text-align:center; padding:10px 22px; text-shadow:0 1px 4px black; background:#080907e6; border-bottom:1px solid #a57e4a; }
.playing .ask-bar { padding:12px 18px; width:min(785px,90vw); max-height:60vh; overflow:auto; }
.playing .ask-actions { flex-wrap:wrap; }
.playing .ask-bar .dismiss { align-self:flex-end; }
.playing .nav { white-space:nowrap; }
.playing .nav button { color:#dacfb9; }
@media(max-width:1100px){ .playing .meta .tag,.playing .me {display:none;} }

</style>
