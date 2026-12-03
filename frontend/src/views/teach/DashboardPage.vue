<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import DataBar from '@/components/DataBar.vue'
import EChart from '@/components/EChart.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StatTile from '@/components/StatTile.vue'
import { api } from '@/api/client'
import type { MuCount, Overview, UnitMix } from '@/api/types'
import { stagger, useMotion } from '@/composables/useMotion'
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

async function load() {
  try {
    const q = dash.range
    ;[ov.value, mus.value, mix.value] = await Promise.all([
      api.get<Overview>(`/courses/${cid.value}/overview`, q),
      api.get<MuCount[]>(`/courses/${cid.value}/misconceptions`),
      api.get<{ units: UnitMix[] }>(`/courses/${cid.value}/utterance-mix`, q).then((r) => r.units),
    ])
  } catch (e) { toastError(e) }
}
onMounted(load)
watch(() => dash.days, load)

const trendOption = computed(() => {
  const t = ov.value?.trend || []
  const line = (name: string, key: keyof (typeof t)[number], color: string, area = false) => ({
    name, type: 'line', smooth: 0.35, symbol: 'circle', symbolSize: 6, data: t.map((d) => d[key]),
    lineStyle: { width: 2.4, color, shadowBlur: 12, shadowColor: color + '88' }, itemStyle: { color },
    areaStyle: area ? { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: color + '40' }, { offset: 1, color: color + '00' }] } } : undefined,
  })
  return {
    ...motion.drawLine(),
    grid: { left: 36, right: 16, top: 36, bottom: 28 },
    legend: { top: 0, right: 0, textStyle: { color: '#9AA4BA' }, itemWidth: 14, itemHeight: 3, icon: 'rect' },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: t.map((d) => d.date.slice(5)), axisLine: { lineStyle: { color: 'rgba(255,255,255,.12)' } }, axisTick: { show: false } },
    yAxis: { type: 'value', minInterval: 1, splitLine: { lineStyle: { color: 'rgba(255,255,255,.06)' } } },
    series: [line('会话', 'sessions', '#5EEAD4', true), line('拦截', 'drift_blocked', '#FB7185'), line('显式修正', 'explicit_fix', '#86EFAC'), line('未覆盖提问', 'uncovered', '#A78BFA')],
  }
})
const trendLabel = computed(() => (ov.value ? `每日趋势：${ov.value.trend.map((d) => `${d.date} 会话 ${d.sessions}、拦截 ${d.drift_blocked}、显式修正 ${d.explicit_fix}`).join('；')}` : '每日趋势'))
const muMax = computed(() => Math.max(1, ...mus.value.map((m) => m.students)))
const UTT = [
  { key: 'evidence', label: '证据', color: '#7DD3FC' }, { key: 'pressure', label: '压力', color: '#FBBF24' },
  { key: 'both', label: '兼有', color: '#F97316' }, { key: 'question', label: '提问', color: '#475569' },
] as const
const mixTotal = (u: UnitMix) => UTT.reduce((s, k) => s + u[k.key], 0) || 1
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <div class="label">DASHBOARD</div>
        <h1>课程看板</h1>
        <p>{{ ov ? `${ov.from} 至 ${ov.to}，北京时间` : '加载中…' }}</p>
      </div>
      <SegmentedControl v-model="dash.days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 14, label: '14 天' }, { value: 30, label: '30 天' }]" />
    </div>

    <div class="grid grid-4">
      <StatTile label="会话" :value="ov?.total.sessions" :hint="`${ov?.total.students ?? 0} 名学生 · ${ov?.total.turns ?? 0} 轮`" tone="accent" :index="0" />
      <StatTile label="拦截漂移" :value="ov?.total.drift_blocked" hint="导师初稿被拦下并重写" tone="drift" :index="1" />
      <StatTile label="显式修正" :value="ov?.total.explicit_fix" hint="导师明确更正了之前的说法" tone="fix" :index="2" />
      <StatTile label="未覆盖提问" :value="ov?.total.uncovered" hint="知识库外的问题" :index="3" />
    </div>

    <div class="grid grid-2 mt">
      <section class="glass panel rise" style="--i: 2">
        <div class="panel-head"><h2>每日趋势</h2></div>
        <EChart v-if="ov" :option="trendOption" :label="trendLabel" :height="280" />
      </section>
      <section class="glass panel rise" style="--i: 3">
        <div class="panel-head"><h2>活跃误概念</h2><span class="dim">当前估计达到阈值的学生人数</span></div>
        <ol v-if="mus.length" class="mus">
          <li v-for="(m, i) in mus.slice(0, 8)" :key="m.mu_id">
            <div class="mu-top">
              <span class="mu-text">{{ m.text }}</span>
              <span class="num cnt">{{ m.students }}<small v-if="m.students !== m.students_7d_ago" class="muted"> {{ m.students > m.students_7d_ago ? '↑' : '↓' }} {{ Math.abs(m.students - m.students_7d_ago) }}</small></span>
            </div>
            <DataBar :value="m.students" :max="muMax" :index="i" />
            <span class="dim num">{{ m.mu_id }}</span>
          </li>
        </ol>
        <p v-else class="empty">还没有活跃的误概念。</p>
      </section>
    </div>

    <section class="glass panel rise mt" style="--i: 4">
      <div class="panel-head">
        <h2>学生话语构成</h2>
        <div class="legend"><span v-for="k in UTT" :key="k.key"><i :style="{ background: k.color }" />{{ k.label }}</span></div>
      </div>
      <div v-if="mix.length" class="mix">
        <div v-for="(u, i) in mix" :key="u.unit_id" class="mix-row" :aria-label="`${u.title}：证据 ${u.evidence}，压力 ${u.pressure}，兼有 ${u.both}，提问 ${u.question}`">
          <span class="mix-name"><span class="label">{{ u.unit_id }}</span> {{ u.title }}</span>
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
.mus { list-style: none; margin: 0; padding: 0; display: grid; gap: 14px; }
.mu-top { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 6px; font-size: 14px; }
.mu-text { color: var(--text-2); }
.cnt { font-weight: 700; font-size: 16px; }
.cnt small { font-size: 12px; font-weight: 400; }
.legend { display: flex; gap: 14px; font-size: 12px; color: var(--text-muted); }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
.mix { display: grid; gap: 12px; }
.mix-row { display: grid; grid-template-columns: minmax(140px, 220px) 1fr 40px; align-items: center; gap: 14px; font-size: 14px; }
.mix-name { color: var(--text-2); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.stack { display: flex; height: 12px; border-radius: 6px; overflow: hidden; background: rgba(255, 255, 255, 0.05); }
.stack span { height: 100%; }
.stack span + span { box-shadow: -1px 0 0 rgba(10, 15, 30, 0.8); }
</style>
