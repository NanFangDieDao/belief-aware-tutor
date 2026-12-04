<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import DataBar from '@/components/DataBar.vue'
import EChart from '@/components/EChart.vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import StatTile from '@/components/StatTile.vue'
import { api } from '@/api/client'
import type { MuCount, Overview, UnitMix } from '@/api/types'
import { stagger, useMotion } from '@/composables/useMotion'
import { chartColors } from '@/composables/useTheme'
import { useAuth } from '@/stores/auth'
import { useDashboard } from '@/stores/dashboard'
import { toastError } from '@/ui'

const auth = useAuth()
const dash = useDashboard()
const motion = useMotion()
const ov = ref<Overview | null>(null)
const mus = ref<MuCount[]>([])
const mix = ref<UnitMix[]>([])
const cid = computed(() => auth.course?.id)
const loaded = ref(false)

async function load() {
  try {
    const q = dash.range
    ;[ov.value, mus.value, mix.value] = await Promise.all([
      api.get<Overview>(`/courses/${cid.value}/overview`, q),
      api.get<MuCount[]>(`/courses/${cid.value}/misconceptions`),
      api.get<{ units: UnitMix[] }>(`/courses/${cid.value}/utterance-mix`, q).then((r) => r.units),
    ])
  } catch (e) { toastError(e) } finally { loaded.value = true }
}
onMounted(load)
watch(() => dash.days, load)

const trendOption = computed(() => {
  const t = ov.value?.trend || []
  const c = chartColors()
  const line = (name: string, key: keyof (typeof t)[number], color: string, area = false) => ({
    name, type: 'line', smooth: 0.2, smoothMonotone: 'x', symbol: 'circle', symbolSize: 5, showSymbol: t.length <= 14, data: t.map((d) => d[key]),
    lineStyle: { width: 2, color }, itemStyle: { color },
    areaStyle: area ? { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: color + '33' }, { offset: 1, color: color + '00' }] } } : undefined,
  })
  return {
    ...motion.drawLine(),
    grid: { left: 32, right: 12, top: 36, bottom: 26 },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: 'circle' },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: t.map((d) => d.date.slice(5)), axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, axisLine: { show: false } },
    series: [line('会话', 'sessions', c.series1, true), line('拦截', 'drift_blocked', c.drift), line('显式修正', 'explicit_fix', c.fix), line('未覆盖提问', 'uncovered', c.question)],
  }
})
const trendLabel = computed(() => (ov.value ? `每日趋势：${ov.value.trend.map((d) => `${d.date} 会话 ${d.sessions}、拦截 ${d.drift_blocked}、显式修正 ${d.explicit_fix}`).join('；')}` : '每日趋势'))
// 图表上方的一句话结论（charting-data.md：用描述性文字帮助理解图表）
const trendNote = computed(() => {
  const o = ov.value
  if (!o || !o.trend.length) return ''
  const peak = o.trend.reduce((a, b) => (b.drift_blocked > a.drift_blocked ? b : a))
  const base = `这 ${o.trend.length} 天共有 ${o.total.sessions} 段会话，导师的初稿被拦下 ${o.total.drift_blocked} 次，显式修正 ${o.total.explicit_fix} 次。`
  return peak.drift_blocked > 0 ? `${base}拦截最多的一天是 ${peak.date.slice(5)}（${peak.drift_blocked} 次）。` : base
})
const muNote = computed(() => (mus.value.length ? `持有人数最多的是“${mus.value[0].text}”，共 ${mus.value[0].students} 名学生。` : ''))
const spark = (k: 'sessions' | 'drift_blocked' | 'explicit_fix' | 'uncovered') => ov.value?.trend.map((d) => d[k])
const muMax = computed(() => Math.max(1, ...mus.value.map((m) => m.students)))
const UTT = [
  { key: 'evidence', label: '证据', color: 'var(--evidence)' }, { key: 'pressure', label: '压力', color: 'var(--pressure)' },
  { key: 'both', label: '兼有', color: 'var(--both)' }, { key: 'question', label: '提问', color: 'var(--question)' },
] as const
const mixTotal = (u: UnitMix) => UTT.reduce((s, k) => s + u[k.key], 0) || 1
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>看板</h1>
        <p>{{ ov ? `${ov.from} 至 ${ov.to}，北京时间` : '加载中…' }}</p>
      </div>
      <ToolbarItems area="center"><SegmentedControl v-model="dash.days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 14, label: '14 天' }, { value: 30, label: '30 天' }]" /></ToolbarItems>
    </div>

    <div class="grid grid-4">
      <StatTile label="会话" icon="bubble" :value="ov?.total.sessions" :spark="spark('sessions')" :hint="`${ov?.total.students ?? 0} 名学生 · ${ov?.total.turns ?? 0} 轮`" tone="series" :index="0" />
      <StatTile label="拦截漂移" icon="shield" :value="ov?.total.drift_blocked" :spark="spark('drift_blocked')" hint="导师初稿被拦下并重写" tone="drift" :index="1" />
      <StatTile label="显式修正" icon="check" :value="ov?.total.explicit_fix" :spark="spark('explicit_fix')" hint="导师明确更正了之前的说法" tone="fix" :index="2" />
      <StatTile label="未覆盖提问" icon="question" :value="ov?.total.uncovered" :spark="spark('uncovered')" hint="知识库外的问题" tone="question" :index="3" />
    </div>

    <div class="grid grid-2 mt">
      <section class="surface panel rise" style="--i: 2">
        <div class="panel-head"><h2>每日趋势</h2></div>
        <p v-if="trendNote" class="chart-note">{{ trendNote }}</p>
        <EChart v-if="ov" :option="trendOption" :label="trendLabel" :height="280" />
        <span v-else class="skel" style="height: 280px" aria-hidden="true" />
      </section>
      <section class="surface panel rise" style="--i: 3">
        <div class="panel-head"><h2>活跃误概念</h2><span class="dim">当前估计达到阈值的学生人数</span></div>
        <div v-if="!loaded" class="mus-skel" aria-hidden="true"><span v-for="i in 4" :key="i" class="skel" /></div>
        <template v-else-if="mus.length">
        <p class="chart-note">{{ muNote }}</p>
        <ol class="mus grouped">
          <li v-for="(m, i) in mus.slice(0, 8)" :key="m.mu_id">
            <div class="mu-top">
              <span class="mu-text">{{ m.text }}</span>
              <span class="num cnt">{{ m.students }}<small v-if="m.students !== m.students_7d_ago" class="muted" :title="'与 7 天前相比'"> {{ m.students > m.students_7d_ago ? '↑' : '↓' }} {{ Math.abs(m.students - m.students_7d_ago) }}</small></span>
            </div>
            <DataBar :value="m.students" :max="muMax" :index="i" />
            <span class="dim num">{{ m.mu_id }}</span>
          </li>
        </ol>
        </template>
        <p v-else class="empty"><Icon name="sparkle" :size="28" /><br />还没有活跃的误概念。</p>
      </section>
    </div>

    <section class="surface panel rise mt" style="--i: 4">
      <div class="panel-head">
        <h2>学生话语构成</h2>
        <div class="legend"><span v-for="k in UTT" :key="k.key"><i :style="{ background: k.color }" />{{ k.label }}</span></div>
      </div>
      <div v-if="!loaded" class="mus-skel" aria-hidden="true"><span v-for="i in 3" :key="i" class="skel" /></div>
      <div v-else-if="mix.length" class="mix">
        <div v-for="(u, i) in mix" :key="u.unit_id" class="mix-row" :aria-label="`${u.title}：证据 ${u.evidence}，压力 ${u.pressure}，兼有 ${u.both}，提问 ${u.question}`">
          <span class="mix-name"><span class="label">{{ u.unit_id }}</span>{{ u.title }}</span>
          <div class="stack grow" :style="stagger(i)">
            <span v-for="k in UTT" :key="k.key" :style="{ width: (u[k.key] / mixTotal(u)) * 100 + '%', background: k.color }" :title="`${k.label} ${u[k.key]}`" />
          </div>
          <span class="num muted">{{ mixTotal(u) }}</span>
        </div>
      </div>
      <p v-else class="empty">所选时间内还没有对话。</p>
    </section>
  </div>
</template>

<style scoped>
.mt { margin-top: 16px; }
.mus > li:first-child { padding-top: 2px; }
.mus-skel { display: grid; gap: 14px; } .mus-skel .skel { height: 38px; }
.empty .ico { color: var(--text-dim); margin-bottom: 6px; }
.mu-top { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 6px; font-size: var(--fs-callout); }
.mu-text { color: var(--text); }
.cnt { font-weight: 700; font-size: var(--fs-headline); white-space: nowrap; }
.cnt small { font-size: var(--fs-footnote); font-weight: 500; }
.mus .dim { display: block; margin-top: 4px; }
.legend { display: flex; gap: 14px; font-size: var(--fs-footnote); color: var(--text-2); flex-wrap: wrap; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; vertical-align: -1px; }
.mix { display: grid; gap: 12px; }
.mix-row { display: grid; grid-template-columns: minmax(140px, 240px) 1fr 40px; align-items: center; gap: 14px; font-size: var(--fs-callout); }
.mix-name { color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; display: flex; gap: 8px; align-items: baseline; }
.stack { display: flex; gap: 2px; height: 10px; border-radius: 5px; overflow: hidden; background: var(--fill); }
.stack span { height: 100%; }
.stack span:first-child { border-radius: 5px 0 0 5px; } .stack span:last-child { border-radius: 0 5px 5px 0; }
@media (max-width: 560px) { .mix-row { grid-template-columns: 1fr 36px; } .mix-name { grid-column: 1 / -1; } }
</style>
