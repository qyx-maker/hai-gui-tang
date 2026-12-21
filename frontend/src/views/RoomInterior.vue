<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {openDesk} from '../lib/desk'
import {copyInvite} from '../store'
import SoupVote from "../components/SoupVote.vue";
import CausalReview from "../components/CausalReview.vue";
import ExplorationReview from "../components/ExplorationReview.vue";
import PreviousRoundReview from "../components/PreviousRoundReview.vue";
import PlayerAvatar from "../components/PlayerAvatar.vue";
import Icon from "../components/Icon.vue";
import BrandMark from "../components/BrandMark.vue";
import PuzzleCover from "../components/PuzzleCover.vue";
import { pictureUpload } from "../lib/pictureUpload";
import RoomChat from "../components/RoomChat.vue";
import HostPersonaPicker from "../components/HostPersonaPicker.vue";
import { DEFAULT_PERSONA, personaById } from "../components/hostPersonas";
import { loadRoomPuzzles, S, toast } from "../store";

import { surfaceLines, surfaceText } from "../lib/format";
import type { GameState, Me, PreviousRoundPrivate, RoomPublic, RoomSettingsUpdate } from "../types/game";

const props = defineProps<{
  room: RoomPublic;
  state: GameState;
  me: Me;
  online: boolean;
  guestsAllowed?: boolean;
  votedFor?: string | null;
  previousMine?: PreviousRoundPrivate | null;
}>();

const emit = defineEmits<{
  (e: "vote", puzzleId: string): void;
  (e: "leave"): void;
  (e: "ready", value: boolean): void;
  (e: "settings", value: RoomSettingsUpdate): void;
  (e: "private", value: boolean): void;
  (e: "guided"): void;
}>();

const picked = ref<any>(null);
const pickerOpen = ref(false);
const hovering = ref<any>(null);

const isHost = computed(() => props.state?.host === props.me.id);
const seats = computed(() => props.state?.players ?? []);
const ownSeat = computed(() => seats.value.find(player => player.id === props.me.id));
const card = computed(() => picked.value ?? props.state?.card ?? null);
const initial = new URLSearchParams(location.search).get('game') || 'all'
const filter = ref(['清汤','黑汤','adult'].includes(initial) ? initial : 'all')
const filters = {all:'全部', 清汤:'清汤', 红汤:'红汤', 黑汤:'黑汤', adult:'18+ 现场', scene:'全屏现场', film:'只看现场回放'}
const voteTitleFor = (id?: string) => S.puzzles.find(item => item.id === id)?.title;
const search=ref(""), difficulty=ref("")
const voteCards = computed(() => S.puzzles.filter(item => item.votable && (!difficulty.value || difficulty.value===item.difficulty) && [item.title,item.series].join(" ").includes(search.value.trim()) && (filter.value === "all" || (filter.value === "scene" ? item.has_scene : filter.value === 'film' ? item.has_film :
    filter.value === 'adult' ? item.adult && item.has_scene : !item.adult && item.tone === filter.value)))
  .sort((a, b) => (b.quality_score ?? 0) - (a.quality_score ?? 0)));
const mine = computed(() => S.puzzles.filter(item => item.source === "custom" && item.mine));
const coverId = ref("");
const editingCover = computed(() => mine.value.find(item => item.id === coverId.value) ?? mine.value[0]);
const coverBusy = ref(false);
async function updateCover(event?: Event) {
  const puzzle = editingCover.value;
  const input = event?.target as HTMLInputElement | undefined;
  const file = input?.files?.[0];
  if (input) input.value = "";
  if (!puzzle || coverBusy.value || (event && !file)) return;
  coverBusy.value = true;
  try {
    const response = await fetch(`/api/puzzles/${encodeURIComponent(puzzle.id)}/cover`, {
      method: file ? "PUT" : "DELETE", headers: { Authorization: "Bearer " + S.token },
      body: file ? await pictureUpload(file, 640, 420) : undefined,
    });
    const result = await response.json().catch(() => null);
    if (!response.ok || !result) throw new Error(result?.detail || "封面保存失败");
    puzzle.cover_url = result.cover_url;
    if (picked.value?.id === puzzle.id) picked.value = { ...picked.value, cover_url: result.cover_url };
    toast(file ? "封面已更新" : "封面已移除");
  } catch (error) {
    toast(error instanceof Error ? error.message : "封面保存失败");
  } finally {
    coverBusy.value = false;
  }
}
const voteTitle = computed(() => voteTitleFor(props.votedFor ?? undefined));
const capacity = 10;
const filled = computed(() => seats.value.length);

const readyIds = computed<string[]>(() => (props.state as any)?.ready ?? []);
const myReady = computed(() => readyIds.value.includes(props.me.id));
const notReady = computed(() => seats.value.filter(p => p.online && !p.guest && !readyIds.value.includes(p.id)));

/* 房间设置：以服务端为准，本地只是把 select 绑上去 */
const local = ref<RoomSettingsUpdate>({
  hints_per_round: 3, ruleset: "explore", persona: DEFAULT_PERSONA, banter_enabled: true,
});
watch(
  () => props.state.settings,
  (v) => {
    if (v) {
      local.value = { hints_per_round: v.hints_per_round, ruleset: v.ruleset,
        persona: v.persona ?? DEFAULT_PERSONA, banter_enabled: v.banter_enabled ?? true };
    }
  },
  { immediate: true, deep: true }
);

function applySettings(patch: Partial<RoomSettingsUpdate>) {
  if (!isHost.value) return;
  const next = { ...local.value, ...patch };
  local.value = next;
  emit("settings", next);
}

const onHints = (e: Event) => applySettings({ hints_per_round: Number((e.target as HTMLSelectElement).value) });
const onRuleset = (e: Event) => applySettings({ ruleset: (e.target as HTMLSelectElement).value === "ranked" ? "ranked" : "explore" });
const onBanter = (e: Event) => applySettings({ banter_enabled: (e.target as HTMLInputElement).checked });

const logs = computed(() =>
  (props.state?.history ?? [])
    .filter((m: any) => m.kind !== "talk")
    .slice(-12)
    .map((m: any) => ({ who: m.name || "系统", text: m.text || "", sys: !m.name }))
);

async function openPicker() {
  pickerOpen.value = true;
  await loadRoomPuzzles(props.room.code);
}

function choose(item: any) {
  picked.value = item;
  pickerOpen.value = false;
  hovering.value = null;
}

/** 库里 mature 是布尔；题材偏重只提示换题，不点名死因 */
const maturity = (p: any) => Boolean(p?.mature);

function vote() {
  const id = picked.value?.id;
  if (!id) return toast("先选一碗汤");
  emit("vote", id);
}

</script>

<template>
  <div class="scene">
    <div class="vignette"></div>

    <div class="stage">
      <header class="topbar">
        <BrandMark />
        <div class="room-head">
          <Icon name="door" :size="18" />
          <div>
            <h2>{{ room.name || "房间内部" }}</h2>
            <p>{{ state.phase === "lobby" ? "等待全桌投票" : "对局进行中" }}</p>
          </div>
        </div>
        <nav class="quick">
          <template v-if="!S.guest">
            <button class="qlink" @click="openDesk('创作')">创作</button>
            <button class="qlink" @click="openDesk('好友')">好友</button>
            <button class="qlink" @click="openDesk('账号与反馈')">反馈</button>
          </template>
        </nav>
        <div class="me">
          <PlayerAvatar :name="me.name" :url="ownSeat?.avatar_url" :guest="ownSeat?.guest" />
          <span>{{ me.name }}</span>
        </div>
      </header>

      <div class="grid">
        <section class="panel seat-panel">
          <div class="panel-head">
            <Icon name="users" :size="16" />
            房间玩家
            <span class="count">{{ filled }}/{{ capacity }}</span>
            <span class="spacer"></span>
          </div>

          <ul class="seats">
            <li v-for="p in seats" :key="p.id" class="seat" :class="{ offline: !p.online }">
              <div class="avatar-wrap">
                <PlayerAvatar :name="p.name" :url="p.avatar_url" :guest="p.guest" />
                <span v-if="p.id === state.host" class="crown"><Icon name="crown" :size="10" /></span>
              </div>
              <div class="who">
                <button v-if="!p.guest&&!S.guest" @click="openDesk('玩家档案',p)">{{ p.name }}</button><b v-else>{{p.name}}</b>

                <span v-if="p.id === state.host" class="tag wine">房主</span>
                <span v-if="!p.online" class="tag mute">离线</span>
              </div>
              <span class="state">
                <template v-if="p.solved"><Icon name="check" :size="12" /> 已通关</template>
                <template v-else-if="!p.online">离线</template>
                <template v-else>{{ readyIds.includes(p.id) ? "已准备" : "在座" }}</template>
              </span>
            </li>

            <li class="seat empty" v-if="filled < capacity">
              <div class="avatar-wrap"><div class="avatar ghost"><Icon name="users" :size="16" /></div></div>
              <div class="who"><span class="muted">空位 ({{ capacity - filled }})</span></div>
            </li>
          </ul>

          <div class="seat-foot">
            <span class="tag ok"><Icon name="check" :size="11" /> {{ filled }} 人在座</span>
          </div>
        </section>

        <div class="mid">
          <section class="panel soup">
            <div class="tabs">
              <span class="soup-title"><Icon name="flame" :size="14" /> {{ state.guided ? "新人路线" : "本轮汤题" }}</span>
              <button v-if="!state.guided" @click="openPicker">
                <Icon name="book" :size="14" /> 选汤投票
              </button>
            </div>

            <div v-if="state.guided" class="soup-empty">按顺序体验 {{ state.guided.total }} 碗练习汤。</div>
            <div class="soup-body" v-else-if="card">
              <figure class="photo">
                <span class="pin"></span>
                <PuzzleCover :card="card" />
              </figure>

              <div class="info">
                <h3>{{ card.title }}</h3>
                <div class="tags">
                  <span v-for="t in (card.flavor || '').split(' / ')" :key="t" class="tag">{{ t }}</span>
                  <span class="tag wine">{{ card.series }}</span>
                </div>
                <p class="surface">{{ surfaceText(card) }}</p>

                <dl class="facts">
                  <div>
                    <dt><Icon name="star" :size="13" /> 难度</dt>
                    <dd>{{ card.difficulty }} · 基准 {{ card.per_player }} 问</dd>
                  </div>
                  <div>
                    <dt><Icon name="book" :size="13" /> 类型</dt>
                    <dd>{{ card.tradition || "变格" }} · {{ card.tone }}</dd>
                  </div>
                </dl>
              </div>
            </div>

            <div class="soup-empty" v-else>
              <Icon name="flame" :size="26" />
              <p>这一轮还没选汤</p>

            </div>
            <p v-if="state.notice" role="status" class="d-warn">{{ state.notice }}</p>
            <SoupVote v-if="!state.guided" :state="state" :voted-for="voteTitle" />
          </section>

          <details v-if="!ownSeat?.guest && !state.guided" class="panel cover-settings"
            @toggle="event => (event.target as HTMLDetailsElement).open && loadRoomPuzzles(room.code)">
            <summary>我的自定义汤封面</summary>
            <div v-if="editingCover" class="cover-fields">
              <label>选择自定义汤
                <select :value="editingCover.id" @change="coverId = ($event.target as HTMLSelectElement).value">
                  <option v-for="item in mine" :key="item.id" :value="item.id">{{ item.title }}</option>
                </select>
              </label>
              <label>上传汤面场景图 <input type="file" accept="image/jpeg,image/png,image/webp"
                :disabled="coverBusy" @change="updateCover"></label>
              <button v-if="editingCover.cover_url" class="btn" :disabled="coverBusy" @click="updateCover()">移除封面</button>
            </div>
            <p v-else class="dim">房间里有你创建的自定义汤后，可以在这里加封面。</p>
          </details>
          <RoomChat :messages="state.room_chat ?? []" :me="me.id" :online="online" />
          <PreviousRoundReview v-if="state.previous_round" :previous="state.previous_round"
            :mine="previousMine" :online="online" />
          <ExplorationReview v-else-if="state.exploration" :summary="state.exploration" :chain="state.causal_review" />
          <CausalReview v-else :chain="state.causal_review" :tone="state.card?.tone" />

          <details v-if="!state.guided" class="panel settings">
            <summary class="panel-head">
              <Icon name="gear" :size="15" /> 房间设置
              <span class="spacer"></span>
              <span class="tag mute">{{ isHost ? "下一碗生效" : "房主可改" }}</span>
            </summary>
            <div class="controls">
              <label>
                <span>提示次数（每轮）</span>
                <select class="mini" :value="local.hints_per_round" :disabled="!isHost" @change="onHints">
                  <option v-for="n in [0, 1, 2, 3, 5]" :key="n" :value="n">{{ n }} 次</option>
                </select>
              </label>
              <label>
                <span>模式 <Icon name="help" :size="11" style="opacity:.5" /></span>
                <select class="mini" :value="local.ruleset" :disabled="!isHost" @change="onRuleset">
                  <option value="explore">团队探索模式</option>
                  <option value="ranked">经典排位</option>
                </select>
              </label>
              <div class="setting-note">
                {{ notReady.length ? `${notReady.length} 人未准备` : "全员已准备" }}
                <template v-if="local.ruleset === 'explore'">
                  · 共同积累线索、猜想和接力，前 2 次方向免费
                </template>
              </div>
            </div>
            <details class="host-settings">
              <summary>主持人 · {{ personaById(local.persona ?? DEFAULT_PERSONA).name }} · {{ local.banter_enabled ? "插话开" : "插话关" }}</summary>
              <label class="banter-toggle">
                <input type="checkbox" :checked="local.banter_enabled" :disabled="!isHost" @change="onBanter" />
                允许主持人偶尔插话
              </label>
              <HostPersonaPicker :model-value="local.persona ?? DEFAULT_PERSONA" :disabled="!isHost" compact
                @update:model-value="persona => applySettings({ persona })" />
            </details>
          </details>

          <details v-if="logs.length" class="panel activity-log">
            <summary class="panel-head">活动记录</summary>
            <ul class="msgs">
              <li v-for="(log, i) in logs" :key="i" class="sysline">{{ log.who }}：{{ log.text }}</li>
            </ul>
          </details>
        </div>

        <section class="panel control">
          <div class="panel-head"><Icon name="sliders" :size="15" /> 房间控制</div>

          <div class="rows">
            <button v-if="room.can_manage" class="row" @click="copyInvite">
              <Icon name="users" :size="16" />
              <span class="row-main"><b>邀请好友</b><em>复制房间链接</em></span>
              <Icon name="chevronRight" :size="15" class="dim" />
            </button>
          </div>

          <div class="split"></div>

          <div class="privacy">
            <div>
              <b><Icon name="lock" :size="14" /> 访客加入</b>
              <p>{{ guestsAllowed ? "已开放：拿到访客链接可用临时昵称进房" : "已关闭：使用账号进房" }}</p>
            </div>
            <button
              class="switch" role="switch" aria-label="访客加入" :aria-checked="!!guestsAllowed" :class="{ on: guestsAllowed }"
              :disabled="!room.can_manage"
              @click="emit('private', !guestsAllowed)"
            ><span></span></button>
          </div>

          <div class="push"></div>

          <button v-if="!S.guest" class="btn wide" :class="{ ready: myReady }" @click="emit('ready', !myReady)">
            <Icon name="check" :size="16" /> {{ myReady ? "已准备" : "准备" }}
          </button>
          <button v-if="state.guided" class="btn wide primary" :disabled="!isHost" @click="emit('guided')">
            {{ isHost ? "开始新人路线" : "等房主开始" }}
          </button>
          <button v-else-if="picked" class="btn wide primary" :disabled="!S.online || votedFor === picked.id" @click="vote">
            {{ votedFor === picked.id ? "已投这碗" : "投这碗" }} <Icon name="chevronRight" :size="16" />
          </button>
          <button class="btn wide ghost" @click="emit('leave')">退出房间</button>
        </section>
      </div>
    </div>

    <div v-if="pickerOpen" class="modal" @click.self="pickerOpen = false">
      <div class="modal-card wide">
        <header>
          <input class="soup-search" v-model="search" type="search" placeholder="搜索汤名" aria-label="搜索汤名">
          <button v-for="(label,f) in filters" :key="f" type="button" class="btn film-only" :aria-pressed="filter===f"
            @click="filter=f; hovering=null">{{ label }}</button>
          <span class="pick-count">{{ voteCards.length }} 碗可投</span>
          <button class="close" @click="pickerOpen = false"><Icon name="x" :size="16" /></button>
        </header>

        <div class="pick-body">
          <ul class="picklist" @mouseleave="hovering = null">
            <li class="levels"><button v-for="d in ['','浅','中','深']" :key="d" class="btn" :aria-pressed="difficulty===d" @click="difficulty=d;hovering=null">{{d?d+'汤':'全部难度'}}</button></li>
            <li
              v-for="item in voteCards" :key="item.id"
              :class="{ on: item.id === card?.id, hover: hovering?.id === item.id }"
              tabindex="0"
              @mouseenter="hovering = item"
              @focus="hovering = item"
              @click="choose(item)"
              @keydown.enter.prevent="choose(item)"
              @keydown.space.prevent="choose(item)"
            >
              <PuzzleCover class="pick-thumb" :card="item" :resolution="144" />
              <div class="pick-main">
                <b>{{ item.title }}</b>
                <span v-if="item.adult" class="tag wine">强烈内容</span>
                <span v-if="item.has_scene" class="tag wine">全屏现场</span>
                <span v-if="item.has_film" class="tag wine">现场回放</span>
                <span v-if="item.quality_score" class="tag ok">好汤推荐</span>
                <span v-if="state.vote" class="tag">{{ state.vote.counts[item.id] ?? 0 }} 票</span>
                <span v-if="item.series" class="tag">{{ item.series }}</span>
                <span v-if="item.tone" class="tag mute">{{ item.tone }}</span>
              </div>
              <p>{{ item.adult ? "确认后显示汤面" : surfaceText(item).slice(0, 40)+"…" }}</p>
            </li>
            <li v-if="!voteCards.length" class="pick-empty">题库里暂时没有能用的汤</li>
          </ul>

          <aside class="pick-detail" :class="{ empty: !hovering }">
            <template v-if="hovering">
              <PuzzleCover class="picker-cover" :card="hovering" />
              <h4>《{{ hovering.title }}》</h4>
              <div class="d-tags">
                <span v-for="t in [hovering.series, hovering.tradition, hovering.tone].filter(Boolean)" :key="t" class="tag">{{ t }}</span>
                <span v-if="hovering.difficulty" class="tag warn">难度 {{ hovering.difficulty }}</span>
                <span v-if="hovering.per_player" class="tag mute">基准 {{ hovering.per_player }} 问</span>
              </div>
              <p v-if="hovering.type" class="d-type">类型 · {{ hovering.type }}</p>
              <details v-if="hovering.adult" class="d-warn"><summary>强烈内容 · 展开提示</summary>{{ hovering.tags?.join(" · ") || "成人主题" }}</details>
              <p v-else-if="maturity(hovering)" class="d-warn">⚠ 题材偏重，可按同桌偏好换题。</p>
              <div class="d-surface">
                <p v-for="(line, i) in surfaceLines(hovering)" :key="i">{{ line }}</p>
              </div>
              <button class="btn primary wide" @click="choose(hovering)">就这一碗</button>
            </template>
            <p v-else class="d-idle">把鼠标放到左边的汤上<br />这里会显示它的完整汤面</p>
          </aside>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.picklist li.levels{display:flex;gap:8px;position:sticky;top:0;background:#171c20;z-index:1}
.levels button{padding:4px 10px;font-size:13px}
.levels button[aria-pressed=true]{border-color:#c7965e;color:#ffd399}
.soup-search{width:112px;color:inherit;background:#11181b;border:1px solid #ffffff26;padding:6px;border-radius:6px}
.cover-settings { padding: 12px 16px; }
.cover-settings summary { cursor: pointer; }
.cover-fields { display: flex; flex-wrap: wrap; align-items: end; gap: 10px; padding-top: 10px; }
.cover-fields label { display: grid; gap: 4px; font-size: 12px; min-width: 0; }
.cover-fields input, .cover-fields select { max-width: 100%; }
.picker-cover { height: clamp(100px, 18vh, 174px) !important; border-radius: 4px; margin-bottom: 10px; }

.host-settings { margin-top: 14px; padding: 0 12px; border-top: 1px solid var(--line); }
.host-settings summary { cursor: pointer; padding: 12px 0; color: var(--c-paper); }
.banter-toggle { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.scene {
  position: relative;
  min-height: 100vh;
  background: var(--room-light);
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
  background:
    radial-gradient(85% 65% at 40% 28%, rgba(0,0,0,.05), rgba(4,5,6,.62) 92%),
    linear-gradient(180deg, rgba(4,6,7,.35), rgba(4,6,7,.08) 35%, rgba(4,6,7,.72));
  pointer-events: none;
}
.stage {
  position: relative;
  z-index: 1;
  height: 100vh;
  max-width: 1640px;
  margin: 0 auto;
  padding: 0 24px 20px;
  display: flex;
  flex-direction: column;
}

/* ---------- 顶栏 ---------- */
.topbar {
  height: 78px;
  display: flex;
  align-items: center;
  gap: 28px;
  flex: none;
}
.room-head { display: flex; align-items: center; gap: 10px; color: var(--c-paper); }
.room-head h2 { font-size: 17px; letter-spacing: .1em; color: #ece4d6; }
.room-head p { font-size: 11px; color: var(--text-mute); letter-spacing: .04em; }
.quick { margin-left: auto; display: flex; gap: 4px; }
.quick button {
  display: flex; align-items: center; gap: 6px;
  padding: 6px 10px; border-radius: 8px;
  font-size: 12px; color: var(--text-dim);
  transition: .16s;
}
.quick button:hover { color: var(--text); background: rgba(197,181,154,.07); }
.me {
  display: flex; align-items: center; gap: 8px;
  padding-left: 18px; border-left: 1px solid var(--line);
  font-size: 13px; color: var(--text-dim);
}
.me .avatar { width: 30px; height: 30px; font-size: 13px; }

/* ---------- 三栏 ---------- */
.grid {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 306px minmax(0, 1fr) 282px;
  gap: 20px;
}
.panel { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
.seat-panel, .control { align-self: start; max-height: 100%; }
.seat-panel { height: 100%; }
.mid { display: grid; grid-auto-rows: max-content; overflow-y: auto; gap: 16px; min-height: 0; }

/* ---------- 玩家 ---------- */
.seats { flex: 1; overflow: auto; padding: 6px 10px; }
.seat {
  display: flex; align-items: center; gap: 10px;
  padding: 8px 8px;
  border-radius: 10px;
  transition: background .16s;
}
.seat:hover { background: rgba(197,181,154,.05); }
.seat.offline { opacity: .55; }
.avatar-wrap { position: relative; flex: none; }
.avatar-wrap .crown {
  position: absolute; right: -2px; top: -4px;
  width: 16px; height: 16px; border-radius: 50%;
  display: grid; place-items: center;
  background: linear-gradient(180deg, #8a6a2f, #5d4520);
  color: #f2dfae; border: 1px solid rgba(242,223,174,.5);
}
.seat .avatar { width: 34px; height: 34px; font-size: 13px; }
.avatar.ghost { border-style: dashed; background: transparent; color: var(--text-mute); }
.who { display: flex; align-items: center; gap: 6px; min-width: 0; flex: 1; }
.who b { font-size: 13px; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.who .tag { padding: 0 5px; font-size: 10px; line-height: 1.5; }
.mic { color: var(--c-paper); opacity: .8; flex: none; }
.mic.off { color: var(--text-mute); }
.state {
  font-size: 11px; color: var(--text-mute);
  display: flex; align-items: center; gap: 3px; flex: none;
}
.state.ok { color: #7fc79a; }
.muted { color: var(--text-mute); font-size: 12px; }
.invite {
  display: flex; align-items: center; gap: 4px;
  padding: 4px 10px; border-radius: 6px;
  font-size: 11px; color: var(--c-paper);
  border: 1px dashed rgba(197,181,154,.3);
}
.invite:hover { background: rgba(197,181,154,.08); }
.seat-foot {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 16px; border-top: 1px solid var(--line);
  font-size: 11px;
}

/* ---------- 汤题卡 ---------- */
.soup { flex: none; }
.tabs {
  display: flex; align-items: center; gap: 22px;
  padding: 0 18px; border-bottom: 1px solid var(--line);
}
.tabs button {
  display: flex; align-items: center; gap: 6px;
  padding: 12px 0; font-size: 13px; color: var(--text-mute);
  border-bottom: 2px solid transparent; margin-bottom: -1px;
  transition: .16s;
}
.tabs button:hover { color: var(--text-dim); }
.tabs button.on { color: #f0e6d6; border-color: var(--c-wine-lit); }
.soup-body { display: grid; grid-template-columns: 224px minmax(0,1fr); gap: 24px; padding: 18px 20px; }
.photo {
  position: relative; margin: 0;
  min-height: 168px;
  border-radius: 3px;
  padding: 6px 6px 18px;
  background: linear-gradient(160deg, #d8cbaf, #b9a888);
  box-shadow: 0 10px 26px rgba(0,0,0,.6), inset 0 0 0 1px rgba(120,100,70,.35);
  transform: rotate(-1.2deg);
  overflow: hidden;
}
.photo > :deep(svg) { border-radius: 1px; }
.photo .pin {
  position: absolute; left: 50%; top: -3px; z-index: 2;
  width: 46px; height: 13px; margin-left: -23px;
  background: linear-gradient(180deg, rgba(230,225,215,.5), rgba(150,145,135,.35));
  border-radius: 2px; transform: rotate(-3deg);
  box-shadow: 0 1px 3px rgba(0,0,0,.4);
}
.info { min-width: 0; display: flex; flex-direction: column; }
.info h3 {
  font-size: 26px; letter-spacing: .06em; color: #f2e8d8;
  display: inline-block;
  position: relative;
  margin-bottom: 4px;
}
.info h3::after {
  content: ""; position: absolute; left: -2%; right: 12%; bottom: 2px; height: 6px;
  background: linear-gradient(90deg, rgba(150,26,30,.55), rgba(150,26,30,0));
  filter: blur(2px);
}
.tags { display: flex; flex-wrap: wrap; gap: 6px; margin: 6px 0 10px; }
.surface {
  font-size: 12.5px; line-height: 1.85; color: #b6b0a3;
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden;
  margin-bottom: 12px;
}
.facts { display: flex; flex-wrap: wrap; gap: 10px 24px; margin: auto 0 0; padding-top: 10px; border-top: 1px dashed rgba(197,181,154,.13); }
.facts > div { display: flex; flex-direction: column; gap: 3px; min-width: 104px; }
.facts dt { display: flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-mute); }
.facts dd { margin: 0; font-size: 12px; color: #cdc5b6; }
.stars { display: flex; gap: 3px; }
.stars i { width: 8px; height: 8px; border-radius: 50%; background: rgba(197,181,154,.2); }
.stars i.lit { background: var(--c-wine-lit); box-shadow: 0 0 6px rgba(166,42,47,.8); }

/* ---------- 房间设置 ---------- */
.settings, .activity-log { flex: none; }
.settings summary, .activity-log summary { cursor: pointer; }
.controls {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 190px));
  gap: 10px 20px; padding: 12px 20px 14px;
  align-items: start;
}
.controls > label { display: flex; flex-direction: column; gap: 6px; font-size: 11px; color: var(--text-mute); }
.controls select.mini { width: 100%; }
fieldset { border: none; margin: 0; padding: 0; }
legend { font-size: 11px; color: var(--text-mute); display: flex; align-items: center; gap: 4px; margin-bottom: 7px; padding: 0; }
.radios { display: flex; gap: 14px; font-size: 12px; color: #cdc5b6; }
.radios label { display: flex; align-items: center; gap: 6px; cursor: pointer; }
.radios input {
  appearance: none; width: 13px; height: 13px; border-radius: 50%;
  border: 1px solid rgba(197,181,154,.35); position: relative; margin: 0;
}
.radios input:checked { border-color: var(--c-wine-lit); }
.radios input:checked::after {
  content: ""; position: absolute; inset: 3px; border-radius: 50%;
  background: var(--c-wine-lit); box-shadow: 0 0 6px rgba(166,42,47,.9);
}

/* ---------- 聊天 ---------- */
.msgs {
  flex: 1; overflow: auto; padding: 12px 18px;
  display: flex; flex-direction: column; gap: 6px;
  font-size: 12.5px; line-height: 1.7;
}
.msgs li { display: flex; gap: 8px; align-items: baseline; color: #b8b1a3; }
.msgs .t { font-family: var(--font-mono); font-size: 11px; color: #6f6a60; flex: none; }
.msgs .name { color: #ded5c5; font-weight: 500; }
.msgs .sysline { color: #7d766a; font-size: 12px; }
.composer { display: flex; gap: 8px; padding: 10px 14px 14px; }
.composer .field { flex: 1; }
.ico { color: var(--text-mute); display: grid; place-items: center; }
.ico:hover { color: var(--c-paper); }
.send {
  width: 38px; border-radius: var(--r-md);
  display: grid; place-items: center;
  background: linear-gradient(180deg, var(--c-wine-lit), var(--c-wine));
  border: 1px solid rgba(217,162,108,.4); color: #f6ece0;
}

/* ---------- 右侧控制 ---------- */
.control { padding-bottom: 14px; }
.rows { padding: 8px 10px; display: flex; flex-direction: column; gap: 2px; }
.row {
  display: flex; align-items: center; gap: 10px;
  padding: 10px 10px; border-radius: 9px;
  text-align: left; color: #cdc5b6; font-size: 13px;
  border: 1px solid transparent;
  transition: .16s;
}
.row:hover { background: rgba(197,181,154,.06); border-color: var(--line); }
.row:disabled { opacity: .4; }
.row-main { flex: 1; display: flex; flex-direction: column; gap: 2px; }
.row-main b { font-weight: 500; }
.row-main em { font-style: normal; font-size: 10.5px; color: var(--text-mute); }
.split { height: 1px; background: var(--line); margin: 6px 16px; }
.privacy { display: flex; align-items: center; gap: 10px; padding: 10px 18px; }
.privacy > div { flex: 1; }
.privacy b { display: flex; align-items: center; gap: 5px; font-size: 12.5px; color: #cdc5b6; font-weight: 500; }
.privacy p { font-size: 10.5px; color: var(--text-mute); margin-top: 3px; }
.switch {
  width: 40px; height: 22px; border-radius: 11px; flex: none;
  background: rgba(197,181,154,.16); border: 1px solid var(--line);
  position: relative; transition: .2s;
}
.switch span {
  position: absolute; top: 2px; left: 2px;
  width: 16px; height: 16px; border-radius: 50%;
  background: #8b8578; transition: .2s;
}
.switch.on { background: rgba(166,42,47,.55); border-color: rgba(217,162,108,.5); }
.switch.on span { left: 20px; background: #f0dcc0; box-shadow: 0 0 8px rgba(240,220,192,.6); }
.push { flex: 1; min-height: 12px; }
.btn.wide { margin: 0 16px 8px; padding: 11px; border-radius: 9px; font-size: 13px; }
.btn.wide.ready { color: #9ed4b3; border-color: rgba(78,155,107,.45); background: rgba(78,155,107,.12); }
.soup-title { display: flex; align-items: center; gap: 6px; margin-right: auto; color: var(--text); }
@media (max-width: 1050px) {
  .stage { height: auto; }
  .grid { grid-template-columns: minmax(0, 1fr) minmax(0, 2fr); }
  .control { grid-column: 1 / -1; }
}
@media (max-width: 680px) {
  .stage { padding: 0 12px 16px; }
  .topbar { height: auto; padding: 10px 0; gap: 12px; flex-wrap: wrap; }
  .grid { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .mid { grid-row: 1; }
  .pick-body, .soup-body { grid-template-columns: minmax(0, 1fr); }
}
</style>

<style scoped>
.soup-empty {
  display: grid; place-items: center; gap: 10px;
  padding: 38px 20px; color: var(--text-mute); font-size: 12px;
}
.soup-empty .btn { padding: 8px 16px; font-size: 12px; }
.qlink { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 8px; font-size: 12px; color: var(--text-dim); }
.qlink:hover { color: var(--text); background: rgba(197,181,154,.07); }
.setting-note {
  grid-column: 1 / -1;
  font-size: 11px; line-height: 1.7; color: var(--text-mute);
  border-top: 1px dashed rgba(197,181,154,.1); padding-top: 8px;
}
.radios input:disabled { opacity: .5; }
.modal { position: fixed; inset: 0; z-index: 130; display: grid; place-items: center; background: rgba(4,5,6,.74); backdrop-filter: blur(4px); }
.modal-card { width: 420px; max-height: 70vh; display: flex; flex-direction: column; background: #12171a; border: 1px solid var(--line-strong); border-radius: 14px; box-shadow: 0 30px 70px rgba(0,0,0,.7); }
.modal-card.wide { width: min(900px, 94vw); max-height: 78vh; }
.modal-card header { display: flex; flex-wrap:wrap; row-gap:6px; align-items: center; padding: 14px 18px; border-bottom: 1px solid var(--line); }
.modal-card h3 { font-size: 15px; color: #eee5d6; letter-spacing: .08em; }
.pick-count { margin-left: 10px; font-size: 11px; color: var(--text-mute); }
.modal-card .close { margin-left: auto; color: var(--text-mute); }
.pick-body { flex: 1; min-height: 0; display: grid; grid-template-columns: 336px minmax(0, 1fr); }
.picklist { overflow: auto; padding: 8px; border-right: 1px solid var(--line); }
.film-only { margin-left: 10px; padding: 6px 9px; font-size: 12px; }
.film-only[aria-pressed="true"] { background: var(--c-wine); border-color: var(--c-amber); }
.pick-thumb { float: left; width: 46px !important; height: 39px !important; margin-inline-end: 8px; border-radius: 3px; }
.picklist li { display: flow-root; padding: 11px 12px; border-radius: 9px; cursor: pointer; border: 1px solid transparent; outline: none; }
.picklist li:hover, .picklist li.hover { background: rgba(197,181,154,.07); border-color: var(--line); }
.picklist li.on { border-color: rgba(166,42,47,.55); background: rgba(122,22,26,.2); }
.pick-main { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; }
.pick-main b { font-size: 13px; font-weight: 500; color: #e4dbcb; }
.pick-tags { display: flex; gap: 5px; }
.picklist p { font-size: 11px; color: var(--text-mute); margin-top: 4px; }
.pick-empty { text-align: center; color: var(--text-mute); font-size: 12px; padding: 24px; }

/* 悬停详情：右侧常驻面板，不跟着鼠标跑，避免遮挡列表 */
.pick-detail { padding: 16px 20px 18px; overflow: auto; display: flex; flex-direction: column; gap: 10px; }
.pick-detail.empty { display: grid; place-items: center; }
.d-idle { font-size: 12px; color: var(--text-mute); text-align: center; line-height: 2; }
.pick-detail h4 { font-size: 19px; letter-spacing: .06em; color: #f2e8d8; }
.d-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.d-type { font-size: 11.5px; color: var(--text-dim); }
.d-warn { font-size: 11.5px; color: #e0b06a; }
.d-surface {
  flex: 1; min-height: 90px;
  padding: 12px 14px; border-radius: 8px;
  background: rgba(11,13,15,.5); border: 1px solid var(--line);
  font-size: 12.5px; line-height: 1.95; color: #b8b1a3;
  overflow: auto;
}
.d-surface p + p { margin-top: 8px; }
.pick-detail .btn.wide { margin: 0; padding: 10px; font-size: 12.5px; }
@media (max-width: 680px) {
  .pick-body { display: block; overflow: auto; }
  .pick-detail { display: none; }
  .picklist p { color: var(--text-dim); }
  .modal-card header { padding: 10px; }
  .pick-count { color: var(--text-dim); }
  .modal-card .close { min-height: 44px; min-width: 36px; }
  .film-only { min-height: 44px; }
  .picklist { border-right: 0; border-bottom: 1px solid var(--line); }
}
</style>
