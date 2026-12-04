<script setup lang="ts">
import { ref } from "vue";
import RoomInterior from "./views/RoomInterior.vue";
import DeductionTable from "./views/DeductionTable.vue";
import QuizDesk from "./views/QuizDesk.vue";
import {
  roomPublic, roomCard, roomPlayers, roomChat,
  deskState, quizState, quizQa, me,
} from "./mock/scene";

// demo 阶段只跑假数据；Codex 接入时把这里的 props 换成 WS 快照即可。
const view = ref<"room" | "desk" | "quiz">(
  (new URLSearchParams(location.search).get("view") as any) || "room"
);
const showSwitch = ref(!new URLSearchParams(location.search).has("chrome"));

const roomState = {
  ...quizState, phase: "lobby" as const, card: roomCard, players: roomPlayers,
  host: "u1", room: roomPublic.code, room_chat: roomChat,
};

const demoNow = Math.floor(Date.now() / 1000);
const theoryState = {
  ...quizState,
  theories: [
    {
      round_id: quizState.round_id,
      author_id: "u2",
      author_name: "雨落书房",
      text: "浴缸里的水不是用来泡的，是为了让某样东西浮起来。",
      version: 1,
      submitted_at: demoNow - 420,
      public: true,
    },
  ],
};
const theoryPriv = {
  can_submit_theory: true,
  can_conclude: true,
  theories: [
    {
      round_id: quizState.round_id,
      author_id: "u1",
      author_name: "夜行的档案员",
      text: "她不是自己坐进去的，是有人把她放进去的。",
      version: 1,
      submitted_at: demoNow - 620,
      public: false,
    },
    {
      round_id: quizState.round_id,
      author_id: "u1",
      author_name: "夜行的档案员",
      text: "水面上浮起来的东西，才是她被留下的原因。",
      version: 2,
      submitted_at: demoNow - 240,
      public: false,
    },
  ],
};

const tabs = [
  { key: "room", label: "房间内" },
  { key: "desk", label: "推理桌 · 卡片墙" },
  { key: "quiz", label: "推理桌 · 问答" },
] as const;
</script>

<template>
  <div class="demo">
    <RoomInterior
      v-if="view === 'room'"
      :room="roomPublic"
      :state="roomState"
      :me="me"
      :online="true"
    />
    <DeductionTable v-else-if="view === 'desk'" :state="deskState" />
    <QuizDesk v-else :state="theoryState as any" :priv="theoryPriv" :me="me" :qa="quizQa" :online="true" />

    <div v-if="showSwitch" class="switcher">
      <button
        v-for="t in tabs" :key="t.key"
        :class="{ on: view === t.key }"
        @click="view = t.key"
      >{{ t.label }}</button>
    </div>
  </div>
</template>

<style scoped>
.demo { position: relative; }
.switcher {
  position: fixed; right: 18px; bottom: 18px; z-index: 99;
  display: flex; gap: 2px; padding: 4px;
  background: rgba(11, 13, 15, .88);
  border: 1px solid rgba(197, 181, 154, .22);
  border-radius: 999px;
  backdrop-filter: blur(12px);
  box-shadow: 0 12px 30px rgba(0, 0, 0, .6);
}
.switcher button {
  padding: 6px 14px; border-radius: 999px;
  font-size: 12px; color: #9a9384;
  transition: .16s;
}
.switcher button:hover { color: #e8e2d6; }
.switcher button.on { background: linear-gradient(180deg, #a62a2f, #7a161a); color: #f6ece0; }
</style>
