<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import BlindTrials from "../components/BlindTrials.vue";
import BrandMark from "../components/BrandMark.vue";
import { request } from "../entry";
import { S, toast } from "../store";

type Action = "submit" | "audit" | "blind";
type Entry = { adult?: boolean; tags?: string[]; id: string; digest: string; title: string; source: string; status: string; ai_reviewed?: boolean;
  submitted?: boolean; review?: boolean | null };
type Version = { digest: string; saved_at: number; content: Record<string, unknown>; ai_review?: unknown;
  blind_test?: unknown; human_review?: unknown; submission?: unknown };
type Detail = { puzzle: Entry; digest: string; versions: Version[];
  checks: { passed: boolean; errors: string[]; warnings: string[] };
  stats: Record<string, number | null> | null; feedback: Array<{ rating: number; feedback: string }> };

defineEmits<{ close: [] }>();
const entries = ref<Entry[]>([]);
const detail = ref<Detail>();
const selected = ref<Version>();
const query = ref("");
const pending = ref("");
const notice = ref("");
const unlocked = ref("")
function suffix(id: string) {
  return unlocked.value === id ? "?adult=yes" : ""
}
const draft = ref("");
const importText = ref("");
const admin = computed(() => S.me?.role === "admin");
const filtered = computed(() => entries.value.filter(entry =>
  `${entry.title} ${entry.id}`.toLowerCase().includes(query.value.trim().toLowerCase())));
const current = computed(() => detail.value?.versions.find(version => version.digest === detail.value?.digest));
const stats = [
  ["samples", "有效样本"], ["completion_rate", "完成率"], ["average_questions", "平均提问"],
  ["average_seconds", "平均游玩时间"], ["hint_rate", "提示使用率"], ["give_up_rate", "放弃率"],
  ["disputes", "争议判定"], ["rating", "玩家平均评分"], ["rating_count", "评分人数"],
];

async function load() {
  entries.value = (await request<{ puzzles: Entry[] }>("/api/puzzle-quality", undefined, S.token)).puzzles;
}
async function open(id: string) {
  if (entries.value.find(row => row.id === id)?.adult && !suffix(id)) {
    if (!confirm("强烈内容。请确认已满 18 岁并同意查看题目和历史版本。")) return
    unlocked.value = id
  }
  detail.value = await request<Detail>(`/api/puzzle-quality/${id}${suffix(id)}`, undefined, S.token);
  selected.value = undefined;
  draft.value = "";
}
async function run(label: string, operation: () => Promise<void>) {
  if (pending.value) return;
  pending.value = label;
  notice.value = "";
  try { await operation(); }
  catch (error) { notice.value = error instanceof Error ? error.message : "操作失败"; }
  finally { pending.value = ""; }
}
async function action(kind: Action) {
  const item = detail.value;
  if (!item) return;
  await run(kind === "audit" || kind === "blind" || kind === "submit" ? "AI 正在验收…" : "正在保存…", async () => {
    await request(`/api/puzzle-quality/${item.puzzle.id}${suffix(item.puzzle.id)}`, {
      digest: item.digest, action: kind,
    }, S.token);
    await load();
    await open(item.puzzle.id);
    toast("验收记录已保存");
  });
}
async function batch() {
  await run("正在批量 AI 审查…", async () => {
    const candidates = filtered.value.filter(row => !row.adult && !row.ai_reviewed && row.status !== "hidden").slice(0, 5);
    const failures = [];
    for (const row of candidates) {
      try {
        await request(`/api/puzzle-quality/${row.id}`, { digest: row.digest, action: "audit" }, S.token);
      } catch (error) {
        failures.push(`${row.title}：${error instanceof Error ? error.message : "验收失败"}`);
      }
    }
    await load();
    if (detail.value) await open(detail.value.puzzle.id);
    notice.value = `已审查 ${candidates.length - failures.length}/${candidates.length} 碗。${failures.join("；")}`;
  });
}
function edit(version: Version) {
  const data = { ...version.content };
  data.adult = Array.isArray(data.warnings) && data.warnings.includes("18+")
  if (Array.isArray(data.surface)) data.surface = data.surface.join("\n");
  draft.value = JSON.stringify(data, null, 2);
}
async function save() {
  const item = detail.value;
  if (!item) return;
  await run("正在保存新版本…", async () => {
    const response = await fetch(`/api/puzzles/${item.puzzle.id}`, {
      method: "PUT", headers: { "content-type": "application/json", authorization: `Bearer ${S.token}`,
        "if-match": item.digest }, body: JSON.stringify(JSON.parse(draft.value)),
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(typeof error.detail === "string" ? error.detail : "草稿格式有误");
    }
    await load();
    await open(item.puzzle.id);
    toast("新版本已保存");
  });
}
async function importPuzzle() {
  await run("正在导入草稿…", async () => {
    const imported = await request<{ id: string }>("/api/puzzle-quality/import", JSON.parse(importText.value), S.token);
    importText.value = "";
    await load();
    await open(imported.id);
  });
}
function metric(key: string) {
  const value = detail.value?.stats?.[key];
  if (value == null) return "—";
  if (key.endsWith("_rate")) return `${(value * 100).toFixed(0)}%`;
  if (key === "average_seconds") return `${(value / 60).toFixed(1)} 分钟`;
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}
onMounted(() => run("正在读取题库…", load));
</script>

<template>
  <main class="quality">
    <header><BrandMark /><h1>题库验收</h1><button class="btn" @click="$emit('close')">回大厅</button></header>
    <p v-if="pending || notice" role="status" class="status">{{ pending || notice }}</p>
    <div class="quality-grid">
      <aside class="panel list">
        <label>搜索题库 <input v-model="query" placeholder="题名或 ID" /></label>
        <button v-if="admin" type="button" class="btn" :disabled="!!pending" @click="batch">批量 AI 审查（最多 5 碗）</button>
        <button v-for="row in filtered" :key="row.id" class="entry-row" :aria-pressed="detail?.puzzle.id === row.id"
          :disabled="!!pending" @click="run('正在读取版本…', () => open(row.id))">
          <strong>{{ row.title }}{{ row.adult ? " · 强烈内容" : "" }}</strong>
          <span>{{ row.source === "builtin" ? "内置" : "投稿 / 导入" }} ·
            {{ row.status === "hidden" ? "已下架" : row.review === true ? "已通过" : row.review === false ? "退回修改" : row.submitted ? "等待盲测" : "待验收" }}
            <template v-if="row.ai_reviewed"> · AI 已审</template>
          </span>
        </button>
        <p v-if="!filtered.length">暂无匹配的题。房间投稿可在经典界面创建。</p>
      </aside>

      <div class="records">
        <BlindTrials />
        <details v-if="admin" class="panel block">
          <summary>导入 JSON 草稿</summary>
          <textarea v-model="importText" rows="7" aria-label="导入 JSON" placeholder="粘贴包含 id、title、surface、truth、core、facts、keystones 的 JSON"></textarea>
          <button class="btn" :disabled="!!pending || !importText.trim()" @click="importPuzzle">导入草稿</button>
        </details>
        <template v-if="detail">
          <section class="panel block">
            <h2>{{ detail.puzzle.title }}</h2>
            <p class="dim">{{ detail.puzzle.id }} · 当前版本 {{ detail.digest.slice(0, 10) }}</p>
            <h3>结构检查</h3>
            <p>{{ detail.checks.passed ? "通过" : "需要修改" }}</p>
            <ul><li v-for="line in [...detail.checks.errors, ...detail.checks.warnings]" :key="line">{{ line }}</li></ul>
            <div class="actions">
              <button v-if="current" class="btn" :disabled="!!pending" @click="edit(current)">编辑当前版本</button>
              <button v-if="detail.puzzle.source !== 'builtin'" class="btn" :disabled="!!pending" @click="action('submit')">申请公开并开始 AI 试推</button>
              <button v-if="admin" class="btn" :disabled="!!pending || !detail.checks.passed" @click="action('audit')">AI 质量审查</button>
              <button v-if="admin" class="btn" :disabled="!!pending || !detail.checks.passed" @click="action('blind')">AI 盲测</button>
            </div>
            <div v-if="draft" class="block edit">
              <textarea v-model="draft" rows="14" aria-label="题目草稿 JSON"></textarea>
              <div class="actions"><button class="btn primary" :disabled="!!pending" @click="save">保存新版本</button>
                <button class="btn" @click="draft = ''">关闭编辑</button></div>
            </div>
          </section>

          <section v-if="detail.puzzle.source !== 'builtin'" class="panel block">
            <h3>公开条件</h3>
            <p>结构检查和 AI 试推通过后，两名未看过汤底的正式玩家分别盲测。两人都认可线索公平，且至少一人还原真相，自动公开。改稿后需重新申请。</p>
            <p>JSON 中设置 adult 为 true 可主动提高分级。复核失败时只保存草稿。</p>
          </section>

          <section class="panel block">
            <h3>试玩数据</h3>
            <dl><div v-for="[key, label] in stats" :key="key"><dt>{{ label }}</dt><dd>{{ metric(key) }}</dd></div></dl>
            <p class="dim">按正式账号首次有效参与统计。</p>
            <ul><li v-for="(row, i) in detail.feedback" :key="i">{{ row.rating }} 分 {{ row.feedback }}</li></ul>
          </section>

          <section class="panel block">
            <h3>版本和验收记录</h3>
            <button v-for="version in detail.versions" :key="version.digest" class="btn"
              :aria-pressed="selected?.digest === version.digest" @click="selected = version">
              {{ version.digest.slice(0, 10) }} · {{ new Date(version.saved_at * 1000).toLocaleString() }}
            </button>
            <template v-if="selected ?? current">
              <button v-if="selected" class="btn" @click="edit(selected)">将此版本载入编辑器</button>
              <details v-for="[label, data] in [
                ['独立盲测结果', (selected ?? current)?.human_review], ['投稿', (selected ?? current)?.submission],
                ['AI 审查', (selected ?? current)?.ai_review], ['盲测记录', (selected ?? current)?.blind_test],
              ].filter(([, data]) => data)" :key="String(label)">
                <summary>{{ label }}</summary><pre>{{ JSON.stringify(data, null, 2) }}</pre>
              </details>
            </template>
          </section>
        </template>
      </div>
    </div>
  </main>
</template>

<style scoped>
.quality { min-height: 100vh; padding: 12px clamp(12px, 4vw, 48px) 32px; background: #101519 url("../assets/room-backdrop.png") center / cover fixed; }
header { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; margin-bottom: 16px; }
header h1 { flex: 1; font-size: 24px; }
.quality-grid { max-width: 1300px; margin: auto; display: grid; grid-template-columns: minmax(220px, 1fr) minmax(0, 2.6fr); gap: 14px; }
.list, .records, .block, label { display: grid; gap: 9px; min-width: 0; }
.list, .block { align-content: start; padding: 14px; }
.list { align-self: start; max-height: 76vh; overflow: auto; }
.entry-row { display: grid; gap: 3px; padding: 8px 10px; text-align: left; border: 1px solid var(--line); border-radius: 5px; }
.entry-row span { font-size: 12px; color: var(--text-dim); }
[aria-pressed="true"] { border-color: var(--c-paper); }
input, textarea, pre { min-width: 0; width: 100%; border: 1px solid var(--line-strong); border-radius: 5px; padding: 8px; background: #111618; }
textarea { resize: vertical; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 12px; }
.status { margin: 0 auto 10px; max-width: 1300px; color: var(--c-paper); }
.actions, dl { display: flex; flex-wrap: wrap; gap: 8px; }
dl { margin: 0; }
dl div { padding: 7px 10px; border: 1px solid var(--line); border-radius: 4px; }
dt { font-size: 12px; color: var(--text-dim); }
dd { margin: 0; font-size: 16px; }
summary { cursor: pointer; }
.block h3 { font-size: 17px; }
@media (max-width: 660px) { .quality-grid { grid-template-columns: minmax(0, 1fr); } .list { max-height: 34vh; } }
</style>
