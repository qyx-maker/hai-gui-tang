<script setup lang="ts">
withDefaults(defineProps<{ size?: "md" | "lg"; plain?: boolean }>(), { size: "md" });
</script>

<template>
  <div class="brand" :class="[size, { plain }]">
    <span class="brush" aria-hidden="true"></span>
    <span class="cn">海龟汤</span>
    <span class="en">Mystery Soup</span>
  </div>
</template>

<style scoped>
.brand {
  position: relative;
  display: inline-flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1;
  padding: 2px 6px;
  user-select: none;
}
.brush {
  position: absolute;
  left: -4px; right: -10px;
  top: 8%; bottom: 26%;
  background: radial-gradient(60% 70% at 30% 50%, rgba(150, 26, 30, 0.85), rgba(122, 22, 26, 0.4) 55%, transparent 78%);
  filter: blur(7px);
  transform: rotate(-2.5deg) skewX(-8deg);
  z-index: 0;
  opacity: .9;
}
.cn {
  position: relative;
  z-index: 1;
  font-family: "Songti SC", "STKaiti", "Kaiti SC", "Source Han Serif SC", serif;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: .02em;
  transform: skewX(-7deg) rotate(-1.5deg);
  color: #f1e9dc;
  text-shadow: 0 2px 10px rgba(0, 0, 0, .95), 0 0 18px rgba(0, 0, 0, .7);
}
.en {
  position: relative;
  z-index: 1;
  margin-top: 2px;
  margin-left: 20px;
  font-family: "Snell Roundhand", "Segoe Script", "Bradley Hand", cursive;
  font-size: 11px;
  letter-spacing: .16em;
  color: rgba(215, 200, 178, .72);
}
.lg .cn { font-size: 40px; }
.lg .en { font-size: 13px; }
.plain .brush { display: none; }
</style>
