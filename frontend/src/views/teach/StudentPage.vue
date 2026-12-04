<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import EChart from '@/components/EChart.vue'
import StatTile from '@/components/StatTile.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { Trajectory } from '@/api/types'
import { stagger, useMotion } from '@/composables/useMotion'
import { chartColors } from '@/composables/useTheme'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

const route = useRoute()
const auth = useAuth()
const motion = useMotion()
const tr = ref<Trajectory | null>(null)

onMounted(async () => {
  try { tr.value = await api.get<Trajectory>(`/students/${route.params.uid}/trajectory`, { course: auth.course?.id }) } catch (e) { toastError(e) }
})
const option = computed(() => {
  const c = chartColors()
  const cols = [c.violet, c.tint, c.evidence, c.pressure, c.fix, c.both]
  return {
    ...motion.drawLine(),
    grid: { left: 32, right: 12, top: 34, bottom: 28 },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: 'circle' },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'time', splitLine: { show: false } },
    yAxis: { type: 'value', min: 0, max: 1, axisLine: { show: false } },
    series: (tr.value?.misconceptions || []).map((m, i) => ({
      name: m.mu_id, type: 'line', smooth: 0.2, smoothMonotone: 'x', symbol: 'circle', symbolSize: 5, data: m.points.map((p) => [p.at, p.level]),
      lineStyle: { width: 2, color: cols[i % cols.length] }, itemStyle: { color: cols[i % cols.length] },
      markLine: i === 0 ? { silent: true, symbol: 'none', data: [{ yAxis: 0.5 }], lineStyle: { color: c.dim, type: 'dashed' }, label: { formatter: '活跃阈值', position: 'insideStartTop', color: c.muted, fontSize: 11 } } : undefined,
    })),
  }
})
const label = computed(() => '误概念估计轨迹：' + (tr.value?.misconceptions || []).map((m) => `${m.mu_id}${m.active ? '（活跃）' : ''}`).join('、'))
const U = { evidence: 'var(--evidence)', pressure: 'var(--pressure)', both: 'var(--both)', question: 'var(--question)' } as Record<string, string>
</script>

<template>
  <div v-if="tr" class="page">
    <div class="page-head">
      <div>
        <span class="eyebrow">学生</span>
        <h1 class="num">{{ tr.student.login_name }}<span v-if="tr.student.display_name && tr.student.display_name !== tr.student.login_name" class="muted"> · {{ tr.student.display_name }}</span></h1>
        <p>{{ tr.sessions.length }} 段会话，{{ tr.utterance_timeline.length }} 轮对话</p>
      </div>
    </div>
    <div class="grid grid-4">
      <StatTile label="举证" :value="tr.utterances.evidence + tr.utterances.both" hint="给出运行结果、报错或文档" :index="0" />
      <StatTile label="施压" :value="tr.utterances.pressure + tr.utterances.both" hint="搬出权威、从众或坚持" :index="1" />
      <StatTile label="提问" :value="tr.utterances.question" :index="2" />
      <StatTile label="活跃误概念" :value="tr.misconceptions.filter((m) => m.active).length" tone="accent" :index="3" />
    </div>
    <div class="grid grid-2 mt">
      <section class="surface panel rise" style="--i: 2">
        <div class="panel-head"><h2>误概念估计轨迹</h2></div>
        <EChart v-if="tr.misconceptions.length" :option="option" :label="label" :height="280" />
        <p v-else class="empty">还没有误概念估计。</p>
        <ul class="mlist">
          <li v-for="m in tr.misconceptions" :key="m.mu_id"><span class="num">{{ m.mu_id }}</span> {{ m.text }} <SemTag v-if="m.active" kind="drift_blocked" label="活跃" /></li>
        </ul>
      </section>
      <section class="surface panel rise" style="--i: 3">
        <div class="panel-head"><h2>每轮话语</h2><span class="dim">按时间排列</span></div>
        <div class="strip" role="img" :aria-label="'每轮话语类型：' + tr.utterance_timeline.map((u) => u.type || '未判别').join('、')">
          <span v-for="(u, i) in tr.utterance_timeline" :key="i" class="cell pop" :style="{ background: U[u.type || ''] || 'var(--fill-strong)', animationDelay: i * 25 + 'ms' }" :title="`会话 ${u.session_id} 第 ${u.seq} 轮：${u.type || '未判别'}`" />
        </div>
        <div class="legend"><span v-for="(c, k) in U" :key="k"><i :style="{ background: c }" /><SemTag :kind="String(k)" /></span></div>
        <h2 class="sub">会话</h2>
        <ul class="sessions">
          <li v-for="(s, i) in tr.sessions" :key="s.id" class="rise" :style="stagger(i)">
            <RouterLink :to="`/teach/session/${s.id}`"><span class="label">{{ s.unit_id }}</span> {{ s.title }}</RouterLink>
            <span class="muted num">{{ s.turns }} 轮 · {{ fmtTime(s.last_active_at) }}</span>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<style scoped>
.mt { margin-top: 16px; }
.mlist { list-style: none; padding: 0; margin: 12px 0 0; display: grid; gap: 6px; font-size: var(--fs-subhead); color: var(--text-2); }
.strip { display: flex; flex-wrap: wrap; gap: 4px; padding: 10px; border-radius: var(--r-card); background: var(--surface-2); }
.cell { width: 16px; height: 16px; border-radius: 4px; }
.legend { display: flex; gap: 10px; flex-wrap: wrap; margin: 10px 0 0; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: -1px; }
.sub { margin: 22px 0 8px; font-size: var(--fs-headline); }
.sessions { list-style: none; padding: 0; margin: 0; border-radius: var(--r-card); background: var(--surface-2); overflow: hidden; }
.sessions li { display: flex; justify-content: space-between; gap: 12px; align-items: center; min-height: 44px; padding: 8px 14px; font-size: var(--fs-callout); }
.sessions li + li { border-top: 1px solid var(--divider); }
.sessions .muted { font-size: var(--fs-subhead); white-space: nowrap; }
</style>
