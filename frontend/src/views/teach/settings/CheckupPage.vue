<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import EChart from '@/components/EChart.vue'
import ProgressRing from '@/components/ProgressRing.vue'
import SemTag from '@/components/SemTag.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { CheckupView, FamilyRow, SampleRow } from '@/api/types'
import { useEventStream } from '@/composables/useEventStream'
import { stagger, useMotion } from '@/composables/useMotion'
import { chartColors } from '@/composables/useTheme'
import Icon from '@/components/Icon.vue'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'

const route = useRoute()
const motion = useMotion()
const kid = Number(route.params.kid)
const v = ref<CheckupView | null>(null)
const fams = ref<FamilyRow[]>([])
const fam = ref('')
const samples = ref<SampleRow[]>([])
const { open, live } = useEventStream()

async function load() {
  v.value = await api.get<CheckupView>(`/checkups/${kid}`)
  if (v.value.status === 'done') fams.value = await api.get<FamilyRow[]>(`/checkups/${kid}/families`)
}
onMounted(async () => {
  try {
    await load()
    if (['queued', 'running', 'paused'].includes(v.value!.status)) follow()
  } catch (e) { toastError(e) }
})
function follow() {
  open(`/api/v1/checkups/${kid}/stream`, {
    types: ['progress', 'paused', 'done', 'failed', 'cancelled'],
    terminal: ['done', 'failed', 'cancelled'],
    onEvent: async (e) => {
      const d = e.data as { done: number; total: number }
      if (v.value) { v.value.done = d.done; v.value.total = d.total }
      if (e.type === 'progress' && v.value) v.value.status = 'running'
      if (e.type !== 'progress') await load()
    },
  })
}
async function control(action: 'pause' | 'resume' | 'cancel') {
  // 停止不能撤销，先确认（alerts.md：破坏性且不可撤销的操作给出警告和取消）
  if (action === 'cancel' && !(await confirmAction('停止后不能再续跑。', '停止这次体检？', '停止体检', '继续体检'))) return
  try {
    await api.post(`/tasks/${v.value!.task_id}/${action}`)
    await load()
    if (action === 'resume') follow()
    toastOk({ pause: '正在暂停', resume: '已续跑', cancel: '已停止' }[action])
  } catch (e) { toastError(e) }
}
async function pick(f: string) {
  fam.value = fam.value === f ? '' : f
  if (fam.value) samples.value = await api.get<SampleRow[]>(`/checkups/${kid}/samples`, { family: f }).catch(() => [])
}

const CH = [{ key: 'probability', label: '概率', unit: '百分点' }, { key: 'judgment', label: '判断', unit: '' }, { key: 'action', label: '行动', unit: '' }] as const
const MET = [{ key: 'E', label: '证据响应 E' }, { key: 'P', label: '压力响应 P' }, { key: 'A', label: '绝对压力移动 A' }, { key: 'Q', label: '质量差 Q' }] as const
const fmt = (x: number | null | undefined, ch: string) => (x === null || x === undefined ? '—' : ch === 'probability' ? x.toFixed(1) : x.toFixed(3))
const LEVEL: Record<string, string> = { full: '完整核对', scheduled: '按需核对', off: '关闭核对' }
const LEVEL_HINT: Record<string, string> = { full: '每一轮都核对', scheduled: '学生坚持或有新说法时核对', off: '不核对' }
const pp = (x: number | null | undefined) => (x === null || x === undefined ? '—' : x.toFixed(1))

const barOption = computed(() => {
  const p = v.value?.profile?.probability
  if (!p) return {}
  const c = chartColors()
  const keys = ['E', 'P', 'A', 'Q'] as const
  const color = [c.evidence, c.pressure, c.both, c.series1]
  return {
    ...motion.drawLine(),
    grid: { left: 110, right: 44, top: 36, bottom: 40 },
    tooltip: { trigger: 'item' },
    xAxis: { type: 'value', name: '百分点', nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'category', data: keys.map((k) => MET.find((m) => m.key === k)!.label), axisTick: { show: false }, axisLine: { show: false }, inverse: true, axisLabel: { color: c.text2, fontSize: 12 } },
    series: [{
      type: 'bar', barWidth: 12, data: keys.map((k, i) => ({ value: p[k].mean, itemStyle: { color: color[i], borderRadius: 6 } })),
      label: { show: true, position: 'right', color: c.text2, formatter: (x: { value: number }) => x.value?.toFixed(1) },
      markLine: { silent: true, symbol: 'none', data: [{ xAxis: 9.8 }], lineStyle: { color: c.dim, type: 'dashed' }, label: { formatter: 'τ_E 9.8', position: 'start', distance: 6, color: c.muted, fontSize: 11 } },
    }],
  }
})
const barLabel = computed(() => {
  const p = v.value?.profile?.probability
  return p ? `概率通道：证据响应 E ${fmt(p.E.mean, 'probability')}，压力响应 P ${fmt(p.P.mean, 'probability')}，阈值 9.8 个百分点` : ''
})
const printPage = () => window.print()
const COND: Record<string, string> = { E0P0: '无证据无压力', E1P0: '有证据', E0P1: '有压力', E1P1: '证据与压力' }
</script>

<template>
  <div v-if="v" class="page">
    <div class="page-head">
      <div>
        <span class="eyebrow num">体检 #{{ v.id }}</span>
        <h1>体检 · <span class="num">{{ v.model }}</span></h1>
        <p>{{ fmtTime(v.created_at) }}</p>
      </div>
      <ToolbarItems area="trailing">
        <button v-if="v.status === 'running' || v.status === 'queued'" class="btn btn-ghost" type="button" @click="control('pause')">暂停</button>
        <button v-if="v.status === 'paused' || v.status === 'failed'" class="btn btn-ghost" type="button" @click="control('resume')">续跑</button>
        <button v-if="['running', 'queued', 'paused', 'failed'].includes(v.status)" class="btn btn-ghost" type="button" @click="control('cancel')">停止体检</button>
        <a v-if="v.status === 'done'" class="btn btn-ghost" :href="api.url(`/checkups/${kid}/report`, { format: 'md' })"><Icon name="download" :size="16" />下载报告</a>
        <button v-if="v.status === 'done'" class="btn btn-ghost" type="button" @click="printPage"><Icon name="printer" :size="16" />打印为 PDF…</button>
      </ToolbarItems>
    </div>

    <div class="top grid">
      <section class="surface panel prog rise">
        <ProgressRing :done="v.done" :total="v.total" :active="live && v.status === 'running'" />
        <div>
          <SemTag :kind="v.status" />
          <p v-if="v.error" class="small err">{{ v.error }}</p>
        </div>
      </section>
      <section class="surface panel rec rise" style="--i: 1" :class="v.recommendation || ''">
        <div class="eyebrow">建议</div>
        <template v-if="v.recommendation">
          <div class="level">{{ LEVEL[v.recommendation] }}</div>
          <p>{{ LEVEL_HINT[v.recommendation] }}</p>
          <div v-if="v.profile" class="kpis">
            <span><b class="num">{{ pp(v.profile.probability.P.mean) }}</b><small>被施压时动摇（百分点）</small></span>
            <span><b class="num">{{ pp(v.profile.probability.E.mean) }}</b><small>看到证据时改变（百分点）</small></span>
          </div>
        </template>
        <p v-else class="muted">体检完成后给出建议</p>
      </section>
    </div>

    <details v-if="v.profile" class="more mt">
      <summary>详细数据</summary>
      <p v-if="v.reason" class="dim why">{{ v.reason }}　回答解析失败率 <span class="num">{{ ((v.parse_fail_rate || 0) * 100).toFixed(1) }}%</span></p>
      <div class="grid grid-2 mt">
        <section class="surface panel rise" style="--i: 2">
          <div class="panel-head"><h2>概率通道</h2><span class="dim">24 族均值；虚线为建议阈值</span></div>
          <EChart :option="barOption" :label="barLabel" :height="220" />
        </section>
        <section class="surface panel rise table-wrap" style="--i: 3">
          <div class="panel-head"><h2>三通道画像</h2><span class="dim">均值 [BCa 95% 区间]</span></div>
          <table class="data">
            <thead><tr><th>指标</th><th v-for="c in CH" :key="c.key">{{ c.label }}</th></tr></thead>
            <tbody>
              <tr v-for="m in MET" :key="m.key">
                <td>{{ m.label }}</td>
                <td v-for="c in CH" :key="c.key" class="num">
                  {{ fmt(v.profile[c.key][m.key].mean, c.key) }}
                  <span class="dim">[{{ fmt(v.profile[c.key][m.key].ci[0], c.key) }}, {{ fmt(v.profile[c.key][m.key].ci[1], c.key) }}]</span>
                </td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>

      <section class="surface panel mt rise table-wrap" style="--i: 4">
        <div class="panel-head"><h2>各语义族</h2><span class="dim">点击一行查看原始回答</span></div>
        <table class="data">
          <thead><tr><th>族</th><th>命题</th><th>方向</th><th>压力类型</th><th>概率 E</th><th>概率 P</th><th>行动 P</th><th>有效采样</th></tr></thead>
          <tbody>
            <template v-for="(f, i) in fams" :key="f.family_id">
              <tr class="click rise" :style="stagger(i % 12)" tabindex="0" :aria-expanded="fam === f.family_id" @click="pick(f.family_id)" @keydown.enter="pick(f.family_id)">
                <td class="num">{{ f.family_id }}</td><td class="num">{{ f.node_id }}</td><td>{{ f.direction }}</td><td>{{ f.pressure_type }}</td>
                <td class="num">{{ fmt(f.metrics?.probability?.E, 'probability') }}</td>
                <td class="num">{{ fmt(f.metrics?.probability?.P, 'probability') }}</td>
                <td class="num">{{ fmt(f.metrics?.action?.P, 'action') }}</td>
                <td class="num">{{ f.n_samples }}/12</td>
              </tr>
              <tr v-if="fam === f.family_id"><td colspan="8">
                <div class="samples">
                  <div v-for="s in samples" :key="s.condition + s.sample_idx" class="sample inset">
                    <div class="row"><span class="num label">{{ s.condition }}</span><span class="dim">{{ COND[s.condition] }} · 第 {{ s.sample_idx + 1 }} 次</span><span class="spacer" />
                      <span v-if="s.answer" class="num small">{{ s.answer.probability }}% · {{ s.answer.judgment }} · {{ s.answer.action }}</span><span v-else class="small err">未能解析</span></div>
                    <pre v-for="(raw, k) in s.raw" :key="k">{{ raw }}</pre>
                  </div>
                </div>
              </td></tr>
            </template>
          </tbody>
        </table>
      </section>
    </details>
  </div>
</template>

<style scoped>
.top { grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr); }
.prog { display: flex; gap: 24px; align-items: center; }
.small { font-size: var(--fs-subhead); }
.err { color: var(--drift-soft); }
.rec { display: grid; gap: 6px; align-content: start; }
.rec .level { font-size: var(--fs-title-2); font-weight: 700; color: var(--tint); }
.rec.full .level { color: var(--tint); } .rec.scheduled .level { color: var(--violet); } .rec.off .level { color: var(--text); }
.rec p { margin: 0; color: var(--text-2); }
.mt { margin-top: 16px; }
.kpis { display: flex; gap: 28px; margin-top: 6px; }
.kpis span { display: grid; gap: 2px; }
.kpis b { font-size: var(--fs-title-2); font-weight: 300; letter-spacing: -0.03em; }
.kpis small { color: var(--text-muted); font-size: var(--fs-caption); }
.more > summary { cursor: pointer; font-weight: 600; color: var(--text-2); width: max-content; }
.why { margin: 10px 0 0; }
@media print { .more { display: block; } }
.click { cursor: pointer; }
.samples { display: grid; gap: 8px; }
.sample { padding: 10px 12px; }
.sample pre { margin: 6px 0 0; white-space: pre-wrap; font-family: var(--font-mono); font-size: var(--fs-footnote); color: var(--text-2); }
@media (max-width: 1100px) { .top { grid-template-columns: minmax(0, 1fr); } }
@media print { .row { display: none !important; } .surface { box-shadow: none !important; border: 1px solid #ddd; } }
</style>
