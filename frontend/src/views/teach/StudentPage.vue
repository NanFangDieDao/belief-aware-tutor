<script setup lang="ts">
// 学生页（DOC-07 3.0 第 5.4 节，FR-DSH-06）：学习进度（同学生视图，另显示误解）、误解变化、练习记录、对话列表。
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import EChart from '@/components/EChart.vue'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { StudentDetail } from '@/api/types'
import { stagger, useMotion } from '@/composables/useMotion'
import { chartColors } from '@/composables/useTheme'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

const route = useRoute()
const auth = useAuth()
const motion = useMotion()
const d = ref<StudentDetail | null>(null)
onMounted(async () => {
  try { d.value = await api.get<StudentDetail>(`/courses/${auth.course?.id}/students/${route.params.uid}`) } catch (e) { toastError(e) }
})
const STATE: Record<string, { label: string; cls: string }> = {
  new: { label: '未开始', cls: 'new' }, learned: { label: '已学', cls: 'learned' },
  practiced: { label: '已练', cls: 'practiced' }, review: { label: '建议巩固', cls: 'review' },
}
const sum = computed(() => d.value?.progress.summary)
const held = computed(() => (d.value?.misconceptions || []).filter((m) => m.active).length)
// 误解变化：每个误解一条线，横轴为时间顺序的估计点，纵轴为持有程度，虚线为活跃阈值
const shown = computed(() => (d.value?.misconceptions || []).slice(0, 6))
// 全部估计点在两天之内时横轴按时刻标注，否则按日期
const sameDay = computed(() => {
  const ts = shown.value.flatMap((m) => m.points.map((p) => Date.parse(p.at)))
  return ts.length > 0 && Math.max(...ts) - Math.min(...ts) < 2 * 86400e3
})
const option = computed(() => {
  const c = chartColors()
  const cols = c.series
  return {
    ...motion.drawLine(),
    grid: { left: 32, right: 12, top: 34, bottom: 26 },
    legend: { type: 'scroll', top: 0, left: 0, right: 0, itemWidth: 10, itemHeight: 10, icon: 'circle', pageIconSize: 10, formatter: (n: string) => (n.length > 14 ? n.slice(0, 14) + '…' : n) },
    tooltip: { trigger: 'item', formatter: (p: { seriesName: string; data: [string, number] }) => `${p.seriesName}<br/>${fmtTime(p.data[0])}：${p.data[1].toFixed(2)}` },
    xAxis: { type: 'time', axisLabel: { formatter: sameDay.value ? '{HH}:{mm}' : '{MM}-{dd}', hideOverlap: true }, splitLine: { show: false } },
    yAxis: { type: 'value', min: 0, max: 1, interval: 0.5, axisLine: { show: false } },
    series: shown.value.map((m, i) => ({
      name: m.text, type: 'line', step: 'end', symbol: 'circle', symbolSize: 5, data: m.points.map((p) => [p.at, p.level]),
      lineStyle: { width: 2, color: cols[i % cols.length] }, itemStyle: { color: cols[i % cols.length] },
      markLine: i === 0 ? { silent: true, symbol: 'none', data: [{ yAxis: 0.5 }], lineStyle: { color: c.dim, type: 'dashed' },
                            label: { formatter: '活跃阈值', position: 'insideStartTop', color: c.muted, fontSize: 11 } } : undefined,
    })),
  }
})
const chartLabel = computed(() => '误解持有程度的变化：' + shown.value.map((m) => `${m.text} 从 ${m.points[0]?.level} 到 ${m.points[m.points.length - 1]?.level}`).join('；'))
</script>

<template>
  <div v-if="d" class="page">
    <div class="page-head">
      <div>
        <span class="eyebrow">学生</span>
        <h1 class="num">{{ d.student.login_name }}</h1>
        <p>学过 {{ sum?.learned }}/{{ sum?.sections }} 节，练过 {{ sum?.practiced }} 节，建议巩固 {{ sum?.review }} 节；当前持有 {{ held }} 个误解。</p>
      </div>
    </div>

    <div class="layout">
      <section class="surface panel rise">
        <div class="panel-head"><h2>学习进度</h2><span class="dim">按讲义章节</span></div>
        <div v-for="lec in d.progress.lectures" :key="lec.id" class="lec">
          <div class="label">{{ lec.title }}</div>
          <ul class="grouped">
            <li v-for="s in lec.sections" :key="s.section_id" class="sec">
              <div class="sec-row">
                <span class="n num">{{ s.n }}</span>
                <span class="sec-t">{{ s.title }}</span>
                <span class="state" :class="STATE[s.state].cls">{{ STATE[s.state].label }}</span>
              </div>
              <div v-if="s.last_seen_at || s.misconceptions.length" class="sec-sub">
                <span v-if="s.last_seen_at" class="dim">最近 {{ fmtTime(s.last_seen_at) }}<template v-if="s.submissions"> · 提交 {{ s.submissions }} 次{{ s.passed ? '，已通过' : '' }}</template></span>
                <span v-for="m in s.misconceptions" :key="m.mu_id" class="mu" :title="`持有程度 ${m.level.toFixed(2)}`">{{ m.text }}</span>
              </div>
            </li>
          </ul>
        </div>
      </section>

      <div class="col">
        <section class="surface panel rise" style="--i: 1">
          <div class="panel-head"><h2>误解变化</h2><span class="dim">达到虚线即视为仍持有</span></div>
          <template v-if="d.misconceptions.length">
            <EChart :option="option" :label="chartLabel" :height="220" />
            <ul class="grouped mlist">
              <li v-for="m in d.misconceptions" :key="m.mu_id">
                <span class="m-t">{{ m.text }}</span>
                <span v-if="m.active" class="tag pr">仍持有</span><span v-else class="tag ok">已消除</span>
                <div class="dim">{{ m.section ? `《${m.lecture}》${m.section}` : m.topic }} · {{ m.points.length }} 次估计</div>
              </li>
            </ul>
          </template>
          <p v-else class="empty">还没有误解估计。</p>
        </section>

        <section class="surface panel rise" style="--i: 2">
          <div class="panel-head"><h2>练习记录</h2></div>
          <ul v-if="d.exercises.length" class="grouped">
            <li v-for="(e, i) in d.exercises" :key="e.id" class="ex" :style="stagger(i)">
              <span class="ex-ico" :class="{ ok: e.passed }"><Icon :name="e.passed ? 'check' : 'code'" :size="15" /></span>
              <div class="ex-main">
                <RouterLink :to="`/teach/conversations/${e.conversation_id}`" class="ex-t">{{ e.title }}</RouterLink>
                <div class="dim">{{ e.topic || '—' }} · {{ e.difficulty }} · {{ e.submissions ? `提交 ${e.submissions} 次，最好 ${e.best_passed}/${e.tests}` : '还没有提交' }}</div>
              </div>
              <span class="num dim">{{ fmtTime(e.last_submitted_at || e.created_at) }}</span>
            </li>
          </ul>
          <p v-else class="empty">还没有练习。</p>
        </section>

        <section class="surface panel rise" style="--i: 3">
          <div class="panel-head"><h2>对话</h2><span class="dim">{{ d.conversations.length }} 段</span></div>
          <ul v-if="d.conversations.length" class="grouped">
            <li v-for="c in d.conversations" :key="c.id" class="conv">
              <RouterLink :to="`/teach/conversations/${c.id}`">{{ c.title }}</RouterLink>
              <span class="num dim">{{ c.turns }} 轮 · {{ fmtTime(c.last_active_at) }}</span>
            </li>
          </ul>
          <p v-else class="empty">还没有对话。</p>
        </section>
      </div>
    </div>
  </div>
  <div v-else class="page"><div class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div></div>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.col { display: grid; gap: 16px; }
.lec + .lec { margin-top: 14px; }
.sec { padding: 10px 0; }
.sec-row { display: flex; align-items: center; gap: 10px; }
.n { width: 22px; text-align: right; color: var(--text-muted); font-size: var(--fs-subhead); flex-shrink: 0; }
.sec-t { flex: 1; min-width: 0; font-size: var(--fs-callout); }
.sec-sub { margin: 4px 0 0 32px; display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: center; }
.state { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 8px; border-radius: var(--r-tag); white-space: nowrap; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
.state.new { --c: var(--question-soft); } .state.learned { --c: var(--evidence); } .state.practiced { --c: var(--fix); } .state.review { --c: var(--pressure); }
.mu { font-size: var(--fs-footnote); padding: 1px 8px; border-radius: var(--r-tag); color: var(--pressure); background: color-mix(in srgb, var(--pressure) 10%, transparent); }
.mlist { margin-top: 8px; }
.mlist li { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
.mlist .dim { flex-basis: 100%; }
.m-t { font-size: var(--fs-callout); }
.tag { font-size: var(--fs-footnote); font-weight: 600; padding: 1px 8px; border-radius: var(--r-tag); }
.tag.pr { color: var(--pressure); background: color-mix(in srgb, var(--pressure) 12%, transparent); }
.tag.ok { color: var(--fix); background: color-mix(in srgb, var(--fix) 12%, transparent); }
.ex { display: flex; gap: 12px; align-items: center; }
.ex-ico { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: var(--fill); color: var(--text-muted); flex-shrink: 0; }
.ex-ico.ok { background: color-mix(in srgb, var(--fix) 14%, transparent); color: var(--fix); }
.ex-main { flex: 1; min-width: 0; }
.ex-t { color: var(--text); font-weight: 600; }
.ex-t:hover { color: var(--tint); }
.conv { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
@media (max-width: 1000px) { .layout { grid-template-columns: 1fr; } }
</style>
