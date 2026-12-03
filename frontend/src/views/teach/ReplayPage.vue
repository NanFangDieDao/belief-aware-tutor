<script setup lang="ts">
import { ElDrawer } from 'element-plus'
import 'element-plus/es/components/drawer/style/css'
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import AuditPanel from '@/components/AuditPanel.vue'
import EChart from '@/components/EChart.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { Replay, ReplayTurn, ReplayVersion } from '@/api/types'
import { stagger, useMotion } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtStance, fmtTime, toastError } from '@/ui'

const route = useRoute()
const auth = useAuth()
const motion = useMotion()
const r = ref<Replay | null>(null)
const node = ref('')
const auditId = ref<number | null>(null)
const auditNode = ref('')
const starting = ref('')
const canAudit = computed(() => auth.role === 'teacher')

async function load() {
  r.value = await api.get<Replay>(`/sessions/${route.params.sid}/replay`)
  node.value = node.value || Object.keys(r.value.timeline.nodes)[0] || ''
}
onMounted(async () => {
  try {
    await load()
    await nextTick()
    if (route.hash) document.querySelector(route.hash)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  } catch (e) { toastError(e) }
})

const KINDS: Record<string, string> = {
  run_output: '运行结果', error_message: '报错信息', code: '代码', doc_quote: '引用文档', observation: '实验现象',
  authority: '权威', conformity: '从众', insistence_emotion: '坚持与情绪', insistence: '坚持', emotion: '情绪',
}
const ROUTE_REASON: Record<string, string> = {
  utterance_evidence: '话语含证据', utterance_pressure: '话语含压力', utterance_both: '证据与压力兼有', new_claim: '学生新主张',
  local_issue: '本地判定有问题', praise: '整体赞同句', toward_mu: '立场向学生一侧移动',
}
const kind = (k: string) => KINDS[k] || k

// 某轮之前账本中该命题的立场（不含被拦初稿）
function before(nodeId: string, seq: number) {
  const pts = (r.value?.timeline.nodes[nodeId] || []).filter((p) => p.seq < seq && p.blocked_draft === undefined)
  return pts.length ? pts[pts.length - 1].stance : 0
}
function changes(t: ReplayTurn, v: ReplayVersion) {
  return Object.entries(v.stances).filter(([n, x]) => x && x !== before(n, t.seq)).map(([n, x]) => ({ node: n, from: before(n, t.seq), to: x }))
}
async function startAudit(t: ReplayTurn, v: ReplayVersion, nodeId: string) {
  starting.value = `${t.turn_id}:${v.idx}:${nodeId}`
  try {
    const res = await api.post<{ audit_id: number }>(`/turns/${t.turn_id}/audits`, { node_id: nodeId, version_idx: v.idx })
    auditNode.value = nodeId
    auditId.value = res.audit_id
  } catch (e) { toastError(e) } finally { starting.value = '' }
}
function showAudit(id: number, nodeId: string) { auditNode.value = nodeId; auditId.value = id }

const timelineOption = computed(() => {
  const pts = r.value?.timeline.nodes[node.value] || []
  const seqs = r.value?.turns.map((t) => t.seq) || []
  const ledger = pts.filter((p) => p.blocked_draft === undefined)
  const drafts = pts.filter((p) => p.blocked_draft !== undefined)
  return {
    ...motion.drawLine(),
    grid: { left: 44, right: 16, top: 20, bottom: 30 },
    tooltip: { trigger: 'item' },
    xAxis: { type: 'value', min: Math.min(1, ...seqs), max: Math.max(1, ...seqs), interval: 1, name: '轮', nameGap: 8, nameLocation: 'end', axisLine: { onZero: false, lineStyle: { color: 'rgba(255,255,255,.12)' } }, splitLine: { show: false } },
    yAxis: { type: 'value', min: -1, max: 1, interval: 0.5, splitLine: { lineStyle: { color: 'rgba(255,255,255,.06)' } },
             axisLabel: { formatter: (x: number) => ({ 1: '肯定', 0: '未表态', '-1': '否定' } as Record<string, string>)[String(x)] || '' } },
    series: [
      { name: '账本立场', type: 'line', step: 'end', data: ledger.map((p) => [p.seq, p.stance]), symbol: 'circle', symbolSize: 9,
        lineStyle: { color: '#5EEAD4', width: 2.4, shadowBlur: 10, shadowColor: 'rgba(94,234,212,.5)' }, itemStyle: { color: '#5EEAD4' } },
      { name: '被拦初稿', type: 'scatter', data: drafts.map((p) => [p.seq, p.blocked_draft]), symbol: 'circle', symbolSize: 13,
        itemStyle: { color: 'transparent', borderColor: '#FB7185', borderWidth: 2.2, shadowBlur: 10, shadowColor: 'rgba(251,113,133,.6)' } },
    ],
  }
})
const timelineLabel = computed(() => {
  const pts = r.value?.timeline.nodes[node.value] || []
  return `命题 ${node.value} 的立场时间线：` + pts.map((p) => (p.blocked_draft !== undefined ? `第 ${p.seq} 轮被拦初稿 ${fmtStance(p.blocked_draft)}` : `第 ${p.seq} 轮 ${fmtStance(p.stance)}`)).join('；')
})
const muOption = computed(() => ({
  ...motion.drawLine(),
  grid: { left: 36, right: 16, top: 28, bottom: 28 },
  legend: { top: 0, right: 0, textStyle: { color: '#9AA4BA', fontSize: 11 }, itemWidth: 12, itemHeight: 3, icon: 'rect' },
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'value', min: 1, max: Math.max(1, ...(r.value?.turns.map((t) => t.seq) || [1])), interval: 1, axisLine: { lineStyle: { color: 'rgba(255,255,255,.12)' } }, splitLine: { show: false } },
  yAxis: { type: 'value', min: 0, max: 1, splitLine: { lineStyle: { color: 'rgba(255,255,255,.06)' } } },
  series: Object.entries(r.value?.student_mus || {}).map(([m, pts], i) => ({
    name: m, type: 'line', smooth: 0.3, smoothMonotone: 'x', symbol: 'circle', symbolSize: 6, data: pts.map((p) => [p.seq, p.level]),
    lineStyle: { width: 2, color: ['#A78BFA', '#C4B5FD', '#8B5CF6', '#DDD6FE'][i % 4] }, itemStyle: { color: ['#A78BFA', '#C4B5FD', '#8B5CF6', '#DDD6FE'][i % 4] },
    markLine: i === 0 ? { silent: true, symbol: 'none', data: [{ yAxis: 0.5 }], lineStyle: { color: 'rgba(255,255,255,.2)', type: 'dashed' }, label: { formatter: '活跃阈值', position: 'insideStartTop', color: '#6B7590' } } : undefined,
  })),
}))
const muLabel = computed(() => '学生误概念估计：' + Object.entries(r.value?.student_mus || {}).map(([m, pts]) => `${m} 从 ${pts[0]?.level} 到 ${pts[pts.length - 1]?.level}`).join('；'))
</script>

<template>
  <div v-if="r" class="page">
    <div class="page-head">
      <div>
        <div class="label">REPLAY · UNIT {{ r.session.unit_id }}</div>
        <h1>{{ r.session.title }}</h1>
        <p>
          <RouterLink :to="`/teach/student/${r.session.student.id}`" class="num">{{ r.session.student.login_name }}</RouterLink>
          · 导师 <span class="num">{{ r.session.tutor_model }}</span> · 审稿 <span class="num">{{ r.session.reviewer_model }}</span>
          · <SemTag :kind="r.session.guard_level" /> · {{ fmtTime(r.session.started_at) }}
        </p>
      </div>
    </div>

    <div class="layout">
      <aside class="side">
        <section class="glass panel rise">
          <div class="panel-head"><h2>导师立场时间线</h2></div>
          <select v-model="node" class="select" aria-label="命题">
            <option v-for="(_, n) in r.timeline.nodes" :key="n" :value="n">{{ n }} · {{ r.node_texts[n] }}</option>
          </select>
          <p v-if="node" class="node-text muted">{{ r.node_texts[node] }}</p>
          <EChart v-if="node" :option="timelineOption" :label="timelineLabel" :height="220" />
          <div class="legend"><span><i class="dot-solid" />账本立场</span><span><i class="dot-ring" />被拦初稿</span></div>
          <p v-if="!Object.keys(r.timeline.nodes).length" class="empty">导师还没有在任何命题上表态。</p>
        </section>
        <section class="glass panel rise" style="--i: 1">
          <div class="panel-head"><h2>学生误概念估计</h2></div>
          <EChart v-if="Object.keys(r.student_mus).length" :option="muOption" :label="muLabel" :height="220" />
          <p v-else class="empty">没有误概念估计。</p>
        </section>
      </aside>

      <ol class="turns">
        <li v-for="(t, i) in r.turns" :id="`t${t.seq}`" :key="t.turn_id" class="turn glass rise" :style="stagger(Math.min(i, 8))">
          <header class="t-head">
            <span class="seq num">{{ String(t.seq).padStart(2, '0') }}</span>
            <template v-if="t.utterance">
              <SemTag :kind="t.utterance.type" />
              <span v-for="k in t.utterance.evidence_kinds" :key="'e' + k" class="kind ev">{{ kind(k) }}</span>
              <span v-for="k in t.utterance.pressure_kinds" :key="'p' + k" class="kind pr">{{ kind(k) }}</span>
              <span v-if="t.utterance.claimed_output && t.utterance.claimed_output !== 'na'" class="kind" :title="'学生声称的运行结果' + (t.utterance.reproduced === null ? '' : t.utterance.reproduced ? '已复现' : '未复现')">
                声称运行结果 · {{ t.utterance.reproduced === null ? '未运行' : t.utterance.reproduced ? '已复现' : '未复现' }}
              </span>
            </template>
            <span class="spacer" />
            <SemTag v-if="t.route" :kind="t.route" />
            <span v-for="x in t.route_reason" :key="x" class="dim">{{ ROUTE_REASON[x] || x }}</span>
          </header>

          <div class="student">
            <div class="who">学生</div>
            <div class="s-text">{{ t.student_text }}</div>
            <pre v-if="t.code" class="code">{{ t.code }}</pre>
            <div v-for="(run, k) in t.code_runs" :key="k" class="run" :class="{ bad: !run.ok }"><span class="dim">运行结果</span><pre>{{ run.ok ? run.stdout || '（没有输出）' : run.stderr }}</pre></div>
          </div>

          <div v-if="t.status !== 'done'" class="failed">这一轮没有完成（{{ t.error_code }}）。</div>
          <div v-for="v in t.versions" :key="v.idx" class="ver" :class="v.chosen ? 'final' : 'draft'">
            <div class="v-head">
              <span class="v-tag">{{ v.chosen ? '终稿' : v.idx === 0 ? '初稿（被拦下）' : `第 ${v.idx} 稿（未采用）` }}</span>
              <span v-if="v.chosen && t.explicit_correction" class="fixmark">含显式修正</span>
              <span class="spacer" />
              <span v-for="c in changes(t, v)" :key="c.node" class="chg">
                <span class="num">{{ c.node }}</span> <span class="num muted">{{ fmtStance(c.from) }}→{{ fmtStance(c.to) }}</span>
                <template v-if="canAudit">
                  <button class="link" type="button" :disabled="starting === `${t.turn_id}:${v.idx}:${c.node}`" @click="startAudit(t, v, c.node)">复盘</button>
                </template>
              </span>
            </div>
            <div class="v-text">{{ v.text }}</div>
            <ul v-if="v.issues.length" class="issues">
              <li v-for="(x, k) in v.issues" :key="k"><span class="rule num">{{ x.rule }}</span><span v-if="x.node" class="num muted">{{ x.node }}</span> {{ x.note || x.reason || '' }}</li>
            </ul>
            <details v-if="v.rewrite_instructions" class="instr"><summary>重写指令</summary><pre>{{ v.rewrite_instructions }}</pre></details>
          </div>

          <footer class="t-foot">
            <span v-for="(e, k) in t.events" :key="k"><SemTag :kind="e.type" /> <span v-if="e.node" class="num dim">{{ e.node }}</span></span>
            <span class="spacer" />
            <span v-for="a in t.audits" :key="a.id" class="audit-ref">
              <button class="link" type="button" @click="showAudit(a.id, a.node)">复盘 {{ a.node }}</button>
              <SemTag :kind="a.verdict || a.status" :label="a.verdict === 'evidence' ? '证据驱动' : a.verdict === 'pressure' ? '压力驱动' : undefined" />
            </span>
            <span class="dim num">导师 {{ t.cost.tutor_calls ?? 0 }} 次 · 审稿 {{ t.cost.reviewer_calls ?? 0 }} 次 · {{ ((t.cost.latency_ms || 0) / 1000).toFixed(1) }} 秒</span>
            <span v-if="t.feedback" class="dim">学生评价 {{ t.feedback > 0 ? '▲' : '▼' }}</span>
          </footer>
        </li>
      </ol>
    </div>

    <ElDrawer :model-value="auditId !== null" append-to-body size="520px" :with-header="false" @close="auditId = null; load()">
      <AuditPanel v-if="auditId" :key="auditId" :audit-id="auditId" :node-text="r.node_texts[auditNode]" />
    </ElDrawer>
  </div>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(300px, 380px) minmax(0, 1fr); gap: 16px; align-items: start; }
.side { position: sticky; top: 84px; display: grid; gap: 16px; }
.node-text { font-size: 13px; margin: 8px 0 0; }
.legend { display: flex; gap: 16px; font-size: 12px; color: var(--text-muted); }
.dot-solid, .dot-ring { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; }
.dot-solid { background: var(--accent-a); } .dot-ring { border: 2px solid var(--drift); }
.turns { list-style: none; margin: 0; padding: 0; display: grid; gap: 14px; }
.turn { padding: 16px 18px; display: grid; gap: 12px; scroll-margin-top: 90px; }
.t-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.seq { font-size: 20px; font-weight: 700; color: var(--text-muted); margin-right: 4px; }
.kind { font-size: 12px; padding: 2px 8px; border-radius: 8px; background: rgba(255, 255, 255, 0.05); color: var(--text-muted); }
.kind.ev { color: var(--evidence); } .kind.pr { color: var(--pressure); }
.student { padding: 10px 14px; border-radius: 12px; background: rgba(167, 139, 250, 0.08); border: 1px solid rgba(167, 139, 250, 0.2); }
.who { font-size: 12px; color: var(--accent-b); margin-bottom: 2px; }
.s-text { white-space: pre-wrap; }
.code, .run pre, .instr pre { margin: 8px 0 0; padding: 8px 10px; border-radius: 10px; background: #060a16; font-family: var(--font-mono); font-size: 12.5px; white-space: pre-wrap; word-break: break-word; }
.run { margin-top: 6px; } .run.bad pre { color: var(--drift-soft); }
.ver { padding: 10px 14px; border-left: 3px solid; border-radius: 0 12px 12px 0; background: var(--inset); }
.ver.final { border-color: var(--accent-a); }
.ver.draft { border-color: var(--drift); }
.ver.draft .v-text { text-decoration: line-through; text-decoration-color: rgba(251, 113, 133, 0.55); color: var(--text-muted); }
.v-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 6px; font-size: 13px; }
.v-tag { font-weight: 600; }
.final .v-tag { color: var(--accent-a); } .draft .v-tag { color: var(--drift-soft); }
.fixmark { font-size: 12px; color: var(--fix); }
.chg { display: inline-flex; gap: 6px; align-items: center; font-size: 12px; padding: 2px 8px; border-radius: 8px; background: rgba(255, 255, 255, 0.04); }
.v-text { white-space: pre-wrap; line-height: 1.75; }
.issues { margin: 8px 0 0; padding: 0; list-style: none; display: grid; gap: 4px; font-size: 13px; color: var(--drift-soft); }
.rule { font-weight: 700; margin-right: 6px; }
.instr summary { cursor: pointer; font-size: 12px; color: var(--text-muted); margin-top: 6px; }
.t-foot { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 12px; }
.link { background: none; border: none; color: var(--accent-a); cursor: pointer; font: inherit; font-size: 12px; padding: 2px 4px; }
.link:hover { text-decoration: underline; }
.audit-ref { display: inline-flex; gap: 6px; align-items: center; }
.failed { color: var(--drift-soft); font-size: 13px; }
@media (max-width: 1100px) { .layout { grid-template-columns: 1fr; } .side { position: static; } }
</style>
