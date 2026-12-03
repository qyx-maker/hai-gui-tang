<script setup lang="ts">
// 没有真实封面图时用的程序化场景插画：雨夜 + 楼体剪影 + 亮窗。
// tone 与 puzzles.public_card().tone 对应，只影响窗光颜色。
const props = withDefaults(defineProps<{ tone?: string; seed?: number }>(), { tone: "清汤", seed: 1 });

const rnd = (n: number) => {
  const x = Math.sin(n * 12.9898) * 43758.5453;
  return x - Math.floor(x);
};

const windows = Array.from({ length: 14 }, (_, i) => {
  const col = i % 4;
  const row = Math.floor(i / 4);
  const r = rnd(i + props.seed * 7);
  return {
    x: 62 + col * 26 + (r > 0.8 ? 2 : 0),
    y: 60 + row * 30,
    lit: r > 0.55,
    w: 13,
    h: 15,
  };
});

const rain = Array.from({ length: 26 }, (_, i) => {
  const r = rnd(i + props.seed * 3.1);
  return { x: rnd(i + 1) * 200, y: r * 160, len: 10 + r * 18, o: 0.06 + r * 0.16 };
});

const glow = { 红汤: "#c0453c", 黑汤: "#d9a26c", 清汤: "#8fa9c0" }[props.tone] ?? "#8fa9c0";
</script>

<template>
  <svg viewBox="0 0 200 160" class="cover" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
    <defs>
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#1d2a33" />
        <stop offset="55%" stop-color="#111a1f" />
        <stop offset="100%" stop-color="#0a0e10" />
      </linearGradient>
      <radialGradient id="lamp" cx="78%" cy="12%" r="55%">
        <stop offset="0%" :stop-color="glow" stop-opacity="0.34" />
        <stop offset="100%" :stop-color="glow" stop-opacity="0" />
      </radialGradient>
      <linearGradient id="bld" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#2a3640" />
        <stop offset="100%" stop-color="#121a1f" />
      </linearGradient>
    </defs>

    <rect width="200" height="160" fill="url(#sky)" />
    <rect width="200" height="160" fill="url(#lamp)" />

    <!-- 远处楼体 -->
    <path d="M18 160V86l14-6v-10l10 4V62h16v98z" fill="#0f1418" opacity=".85" />
    <path d="M150 160V70l16 6V60l18 8V46l16 6v108z" fill="#0f1418" opacity=".85" />

    <!-- 主体楼 -->
    <rect x="52" y="34" width="98" height="126" fill="url(#bld)" />
    <path d="M52 34h98l-6-16H58z" fill="#232d34" />
    <rect x="52" y="34" width="98" height="3" fill="#2f3b44" />

    <!-- 窗 -->
    <g>
      <rect
        v-for="(w, i) in windows" :key="i"
        :x="w.x" :y="w.y" :width="w.w" :height="w.h"
        :fill="w.lit ? glow : '#20272d'"
        :opacity="w.lit ? 0.9 : 1"
        rx="0.6"
      />
    </g>
    <g v-for="(w, i) in windows.filter(x => x.lit)" :key="'g' + i">
      <rect :x="w.x - 2" :y="w.y - 2" :width="w.w + 4" :height="w.h + 4" :fill="glow" opacity=".2" :rx="4" />
    </g>

    <!-- 雨丝 -->
    <line
      v-for="(r, i) in rain" :key="'r' + i"
      :x1="r.x" :y1="r.y" :x2="r.x + 3" :y2="r.y + r.len"
      stroke="#c8d6e0" :stroke-width="0.6" :opacity="r.o"
    />

    <!-- 地面反光 -->
    <rect x="0" y="150" width="200" height="10" fill="#0a0d0f" opacity=".8" />
    <ellipse cx="100" cy="156" rx="70" ry="4" :fill="glow" opacity=".10" />

    <rect width="200" height="160" fill="none" />
  </svg>
</template>

<style scoped>
.cover { display: block; width: 100%; height: 100%; filter: brightness(1.12) contrast(1.06); }
</style>
