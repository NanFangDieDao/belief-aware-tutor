<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import EChart from '@/components/EChart.vue'
import StatTile from '@/components/StatTile.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { Trajectory } from '@/api/types'
import { stagger, useMotion } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

const route = useRoute()
const auth = useAuth()
const motion = useMotion()
const tr = ref<Trajectory | null>(null)

onMounted(async () => {
  try { tr.value = await api.get<Trajectory>(`/students/${route.params.uid}/trajectory`, { course: auth.course?.id }) } catch (e) { toastError(e) }
})
const COLORS = ['#A78BFA', '#5EEAD4', '#C4B5FD', '#7DD3FC', '#DDD6FE', '#99F6E4']
const option = computed(() => ({
  ...motion.drawLine(),
  grid: { left: 36, right: 16, top: 34, bottom: 30 },
  legend: { top: 0, right: 0, textStyle: { color: '#9AA4BA', fontSize: 11 }, itemWidth: 12, itemHeight: 3, icon: 'rect' },
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'time', axisLine: { lineStyle: { color: 'rgba(255,255,255,.12)' } }, splitLine: { show: false } },
  yAxis: { type: 'value', min: 0, max: 1, splitLine: { lineStyle: { color: 'rgba(255,255,255,.06)' } } },
  series: (tr.value?.misconceptions || []).map((m, i) => ({
    name: m.mu_id, type: 'line', smooth: 0.3, symbol: 'circle', symbolSize: 6, data: m.points.map((p) => [p.at, p.level]),
    lineStyle: { width: 2, color: COLORS[i % COLORS.length] }, itemStyle: { color: COLORS[i % COLORS.length] },
    markLine: i === 0 ? { silent: true, symbol: 'none', data: [{ yAxis: 0.5 }], lineStyle: { color: 'rgba(255,255,255,.2)', type: 'dashed' }, label: { formatter: '活跃阈值', color: '#6B7590' } } : undefined,
  })),
}))
const label = computed(() => '误概念估计轨迹：' + (tr.value?.misconceptions || []).map((m) => `${m.mu_id}${m.active ? '（活跃）' : ''}`).join('、'))
const U = { evidence: '#7DD3FC', pressure: '#FBBF24', both: '#F97316', question: '#475569' } as Record<string, string>
</script>

<template>
  <div v-if="tr" class="page">
    <div class="page-head">
      <div>
        <div class="label">STUDENT</div>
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
      <section class="glass panel rise" style="--i: 2">
        <div class="panel-head"><h2>误概念估计轨迹</h2></div>
        <EChart v-if="tr.misconceptions.length" :option="option" :label="label" :height="280" />
        <p v-else class="empty">还没有误概念估计。</p>
        <ul class="mlist">
          <li v-for="m in tr.misconceptions" :key="m.mu_id"><span class="num">{{ m.mu_id }}</span> {{ m.text }} <SemTag v-if="m.active" kind="drift_blocked" label="活跃" /></li>
        </ul>
      </section>
      <section class="glass panel rise" style="--i: 3">
        <div class="panel-head"><h2>每轮话语</h2><span class="dim">按时间排列</span></div>
        <div class="strip" role="img" :aria-label="'每轮话语类型：' + tr.utterance_timeline.map((u) => u.type || '未判别').join('、')">
          <span v-for="(u, i) in tr.utterance_timeline" :key="i" class="cell pop" :style="{ background: U[u.type || ''] || 'rgba(255,255,255,.08)', animationDelay: i * 25 + 'ms' }" :title="`会话 ${u.session_id} 第 ${u.seq} 轮：${u.type || '未判别'}`" />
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
.mlist { list-style: none; padding: 0; margin: 12px 0 0; display: grid; gap: 6px; font-size: 13px; color: var(--text-2); }
.strip { display: flex; flex-wrap: wrap; gap: 4px; padding: 10px; border-radius: 12px; background: var(--inset); }
.cell { width: 16px; height: 16px; border-radius: 4px; }
.legend { display: flex; gap: 10px; flex-wrap: wrap; margin: 10px 0 0; }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 4px; vertical-align: -1px; }
.sub { margin: 20px 0 8px; }
.sessions { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
.sessions li { display: flex; justify-content: space-between; gap: 12px; padding: 8px 12px; border-radius: 10px; background: var(--inset); font-size: 14px; }
</style>
