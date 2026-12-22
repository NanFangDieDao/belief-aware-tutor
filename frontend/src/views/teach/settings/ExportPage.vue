<script setup lang="ts">
// 数据导出（DOC-07 5.x，FR-LOG-02；第 13 轮 U13-03 改为两栏）：左栏选日期范围并发起导出，导出包内容收在折叠里；
// 右栏“最近导出”列出本课 24 小时内的导出（文件、时间、大小、剩余保留时间、下载），打包中的每 0.8 秒查一次。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import { api, ApiError } from '@/api/client'
import type { ExportRow as Row } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { fmtDay, toastError } from '@/ui'

const auth = useAuth()
const since = ref('')
const until = ref('')
const busy = ref(false)
const rows = ref<Row[] | null>(null)
const fresh = ref('')
const now = ref(Date.now())
let timer: ReturnType<typeof setTimeout> | null = null
let clock: ReturnType<typeof setInterval> | null = null
onMounted(() => { load(); clock = setInterval(() => (now.value = Date.now()), 60e3) })
onBeforeUnmount(() => { if (timer) clearTimeout(timer); if (clock) clearInterval(clock) })
const toUtc = (d: string, end = false) => (d ? new Date(`${d}T${end ? '23:59:59' : '00:00:00'}+08:00`).toISOString().replace(/\.\d{3}Z$/, 'Z') : null)
const ymd = (t: number) => new Date(t + 8 * 3600e3).toISOString().slice(0, 10)

const RANGES = [{ k: 'all', label: '全部' }, { k: '7', label: '近 7 天' }, { k: '30', label: '近 30 天' }] as const
const range = computed(() => {
  if (!since.value && !until.value) return 'all'
  for (const d of [7, 30]) if (!until.value && since.value === ymd(Date.now() - (d - 1) * 86400e3)) return String(d)
  return ''
})
function pick(k: string) {
  until.value = ''
  since.value = k === 'all' ? '' : ymd(Date.now() - (Number(k) - 1) * 86400e3)
}

async function load() {
  try {
    rows.value = await api.get<Row[]>(`/courses/${auth.course?.id}/exports`)
    if (timer) clearTimeout(timer)
    if (rows.value.some((r) => r.status === 'running')) timer = setTimeout(() => load(), 800)
  } catch (e) {
    if (rows.value === null) rows.value = []
    // 服务重启中：静默退避再查
    if (!(e instanceof ApiError) || e.status >= 500) timer = setTimeout(() => load(), 3000)
    else toastError(e)
  }
}
async function start() {
  busy.value = true
  try {
    const r = await api.post<{ export_id: string }>('/exports', {
      course_id: auth.course?.id, since: toUtc(since.value), until: toUtc(until.value, true) })
    fresh.value = r.export_id
    await load()
  } catch (e) { toastError(e) } finally { busy.value = false }
}

const fmtSize = (b?: number | null) => (b == null ? '—' : b < 1024 ? `${b} B` : b < 1048576 ? `${(b / 1024).toFixed(0)} KB` : `${(b / 1048576).toFixed(1)} MB`)
const clockOf = (ts: string) => new Date(ts).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
const span = (r: Row) => {
  const d = (x?: string | null) => (x ? new Date(x).toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' }) : '')
  if (!r.since && !r.until) return '全部日期'
  if (r.since && r.until) return `${d(r.since)} – ${d(r.until)}`
  return r.since ? `${d(r.since)} 起` : `截至 ${d(r.until)}`
}
const left = (r: Row) => Math.max(0, new Date(r.expires_at).getTime() - now.value)
const leftText = (r: Row) => {
  const h = left(r) / 3600e3
  return h >= 1 ? `还剩 ${Math.floor(h)} 小时` : `还剩 ${Math.max(1, Math.round(h * 60))} 分钟`
}
const leftPct = (r: Row) => Math.min(100, (100 * left(r)) / (24 * 3600e3))
const ready = computed(() => rows.value?.filter((r) => r.status === 'done').length ?? 0)
const FILES = [
  { f: 'conversations.jsonl', t: '对话', d: '每段对话一条：哪位学生、什么时候开始、用的哪个模型' },
  { f: 'turns.jsonl', t: '轮次', d: '学生每次说的话、导师的回复，以及回复前的核对情况' },
  { f: 'retrievals.jsonl', t: '讲义片段', d: '导师每次回答参考了讲义的哪几段' },
  { f: 'events.jsonl', t: '核对记录', d: '导师初稿里发现的问题，以及最后怎么改的' },
  { f: 'exercises.jsonl', t: '练习', d: '出过的练习题、判分用的测试、参考答案和学生每次的作答' },
  { f: 'llm_calls.jsonl', t: '模型调用', d: '每次调用模型的用途、耗时和用量，不含对话内容' },
  { f: 'kb_versions.jsonl', t: '讲义存档', d: '对话发生时所用讲义内容的存档' },
]
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <PageBand light>
      <template #title><h1>数据导出</h1></template>
      <template #sub>{{ auth.course?.name }} · 文件保留 24 小时</template>
    </PageBand>

    <div class="cols">
      <section class="surface panel form rise" data-test="export-form">
        <div class="panel-head sem-head sem-ink">
          <h2 class="sem-h"><span class="sem-ic"><Icon name="export" :size="13" /></span>新建导出</h2>
        </div>
        <div class="field"><span>日期范围</span>
          <div class="chips" role="group" aria-label="日期范围">
            <button v-for="r in RANGES" :key="r.k" type="button" class="chip" :class="{ on: range === r.k }" :aria-pressed="range === r.k" @click="pick(r.k)">{{ r.label }}</button>
          </div>
        </div>
        <div class="dates">
          <label class="field"><span>起始日期</span><input v-model="since" class="input num" type="date" /></label>
          <label class="field"><span>截止日期</span><input v-model="until" class="input num" type="date" /></label>
        </div>
        <button class="btn btn-primary go" type="button" :disabled="busy" data-test="export-start" @click="start">{{ busy ? '正在发起…' : '生成导出文件' }}</button>
        <details v-if="rows?.length" class="what">
          <summary>导出包里有什么<Icon name="chevron-down" :size="14" class="chev" /></summary>
          <ul class="files">
            <li v-for="f in FILES" :key="f.f"><code>{{ f.f }}</code>{{ f.t }}</li>
          </ul>
          <p class="dim small">学生账号换成随机编号，同一次导出内一致。</p>
        </details>
      </section>

      <section class="surface panel recent rise" style="--i: 1" data-test="export-recent">
        <div class="panel-head sem-head sem-ink">
          <h2 class="sem-h"><span class="sem-ic"><Icon :name="rows && !rows.length ? 'archive' : 'download'" :size="13" /></span>{{ rows && !rows.length ? '导出包里有什么' : '最近导出' }}</h2>
          <span v-if="rows?.length" class="dim num">{{ ready }} 个可下载</span>
        </div>
        <div v-if="!rows" class="skel-rows"><span v-for="i in 3" :key="i" class="skel" /></div>
        <!-- R13-27：还没导出过时，这一栏直接说明导出包里有什么 -->
        <div v-else-if="!rows.length" class="pack" data-test="export-pack">
          <p class="p-lead">还没有导出过。导出包是一个 zip，里面有这些文件：</p>
          <ul class="p-files">
            <li v-for="f in FILES" :key="f.f"><span class="p-ic" aria-hidden="true"><Icon name="page" :size="15" /></span>
              <span class="p-txt"><code class="num">{{ f.f }}</code><b>{{ f.t }}</b><span class="dim small">{{ f.d }}</span></span></li>
          </ul>
          <p class="dim small">学生账号换成随机编号，同一次导出内一致。</p>
        </div>
        <div v-else class="tbl" role="table" aria-label="最近导出">
          <div class="thead" role="row">
            <span role="columnheader">文件</span><span role="columnheader">时间</span><span role="columnheader" class="c-size">大小</span>
            <span role="columnheader" class="c-left">保留</span><span role="columnheader" class="c-op"><span class="sr-only">下载</span></span>
          </div>
          <div v-for="r in rows" :key="r.export_id" class="trow" :class="{ fresh: r.export_id === fresh }" role="row" data-test="export-row">
            <span class="file" role="cell">
              <span class="f-ic" :class="r.status" aria-hidden="true"><Icon name="archive" :size="15" /></span>
              <span class="f-txt"><span class="num strong f-name">export-{{ r.export_id.slice(0, 8) }}.zip</span><span class="dim small">{{ span(r) }} · {{ r.by }}</span></span>
            </span>
            <span role="cell" class="dim">{{ fmtDay(r.created_at) }} <span class="num">{{ clockOf(r.created_at) }}</span></span>
            <span role="cell" class="num c-size">{{ fmtSize(r.size) }}</span>
            <span role="cell" class="c-left">
              <template v-if="r.status === 'done'"><span class="small">{{ leftText(r) }}</span><span class="keep" aria-hidden="true"><i :style="{ width: `${leftPct(r)}%` }" /></span></template>
              <span v-else-if="r.status === 'running'" class="sem-pill sem-ochre"><span class="spinner xs" aria-hidden="true" />打包中</span>
              <span v-else class="sem-pill sem-seal">{{ r.status === 'lost' ? '已中断' : '失败' }}</span>
            </span>
            <span role="cell" class="c-op">
              <a v-if="r.status === 'done'" class="btn btn-tinted btn-sm" :href="r.download" download data-test="export-download"><Icon name="download" :size="14" />下载</a>
              <button v-else-if="r.status !== 'running'" class="btn btn-plain btn-sm" type="button" :disabled="busy" @click="start">重新导出</button>
            </span>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.cols { display: grid; grid-template-columns: minmax(300px, 0.8fr) minmax(0, 1.6fr); gap: 16px; align-items: start; }
@media (max-width: 1000px) { .cols { grid-template-columns: minmax(0, 1fr); } }
.form { display: grid; gap: 16px; }
.chips { display: flex; gap: 8px; flex-wrap: wrap; }
.chip { height: 32px; padding: 0 14px; border-radius: var(--r-pill); border: 0; background: var(--surface-2); color: var(--text); font: inherit; font-size: var(--fs-subhead); cursor: pointer; transition: background 0.2s var(--ease), color 0.2s var(--ease); }
.chip:hover { background: var(--ink-soft); }
.chip.on { background: var(--ink); color: #fbfcfd; font-weight: 600; }
.dates { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.dates .field { min-width: 0; }
.dates .input { min-width: 0; width: 100%; padding-inline: 12px; }
.go { justify-self: stretch; }
.what { border-top: 1px solid var(--divider); padding-top: 12px; }
.pack { display: grid; gap: 12px; }
.p-lead { margin: 0; color: var(--text-2); }
.p-files { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; }
.p-files li { display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px; border-radius: var(--r-card); background: var(--surface-2); }
.p-ic { width: 30px; height: 30px; flex-shrink: 0; border-radius: 50%; display: grid; place-items: center; background: var(--ink-soft); color: var(--ink-text); }
.p-txt { display: grid; gap: 2px; min-width: 0; }
.p-txt code { font-family: var(--font-mono); font-size: var(--fs-caption); color: var(--ink-text); overflow-wrap: anywhere; }
.p-txt b { font-size: var(--fs-subhead); }
.what summary { display: flex; align-items: center; gap: 6px; cursor: pointer; list-style: none; font-size: var(--fs-subhead); font-weight: 600; color: var(--text-muted); }
.what summary::-webkit-details-marker { display: none; }
.what summary:hover { color: var(--text); }
.what .chev { transition: transform 0.35s var(--spring); }
.what[open] .chev { transform: rotate(180deg); }
.files { margin: 10px 0 8px; padding: 0; list-style: none; border-radius: 12px; background: var(--surface-2); font-size: var(--fs-subhead); }
.files li { padding: 8px 12px; color: var(--text-muted); }
.files li + li { border-top: 1px solid var(--divider); }
code { color: var(--text); font-weight: 600; margin-right: 10px; }
.small { font-size: var(--fs-footnote); margin: 0; }
.recent { container-type: inline-size; min-height: 220px; }
.tbl { display: grid; margin: 4px calc(-1 * var(--pad)) calc(-1 * var(--pad) + 6px); }
.thead, .trow { display: grid; grid-template-columns: minmax(200px, 2fr) minmax(110px, 1fr) 76px minmax(120px, 1fr) 92px; gap: 14px; align-items: center; padding: 0 var(--pad); }
.thead { min-height: 34px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }
.trow { min-height: 62px; border-top: 1px solid var(--divider); transition: background 1.2s var(--ease); }
.trow.fresh { background: var(--ink-soft); animation: fresh 2.4s var(--ease) 0.6s forwards; }
@keyframes fresh { to { background: transparent; } }
.file { display: inline-flex; align-items: center; gap: 12px; min-width: 0; }
.f-ic { width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; flex-shrink: 0; background: var(--ink-soft); color: var(--ink-text); }
.f-ic.running { background: var(--ochre-soft); color: var(--ochre-text); }
.f-ic.failed, .f-ic.lost { background: var(--seal-soft); color: var(--drift-soft); }
.f-txt { display: grid; min-width: 0; }
.f-name, .f-txt .dim { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.strong { font-weight: 600; }
.c-left { display: grid; gap: 5px; }
.keep { display: block; height: 4px; border-radius: 2px; background: var(--ink-soft); overflow: hidden; max-width: 120px; }
.keep i { display: block; height: 100%; background: var(--ink); border-radius: inherit; }
.c-op { justify-self: end; }
.spinner.xs { width: 10px; height: 10px; border-width: 1.5px; }
@container (max-width: 640px) {
  .thead, .trow { grid-template-columns: minmax(180px, 2fr) minmax(100px, 1fr) minmax(110px, 1fr) 92px; }
  .c-size { display: none; }
}
@container (max-width: 500px) {
  .thead { display: none; }
  .thead, .trow { grid-template-columns: minmax(0, 1fr) auto; }
  .trow > :nth-child(2), .c-size, .c-left { display: none; }
}
@media (prefers-reduced-motion: reduce) { .trow.fresh { animation: none; background: transparent; } }
</style>
