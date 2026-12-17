<script setup lang="ts">
// 学生页（DOC-07 3.0 第 5.4 节，FR-DSH-06）：学习进度（同学生视图，另显示误解）、误解变化、练习记录、对话列表。
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import EChart from '@/components/EChart.vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import StatTile from '@/components/StatTile.vue'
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
const cleared = computed(() => (d.value?.misconceptions || []).filter((m) => !m.active).length)
const turns = computed(() => (d.value?.conversations || []).reduce((a, c) => a + (c.turns || 0), 0))
const lastSeen = computed(() => (d.value?.conversations || []).map((c) => c.last_active_at).filter(Boolean).sort().pop())
const passed = computed(() => (d.value?.exercises || []).filter((e) => e.passed).length)
// 误解变化：每个误解一条线，横轴为时间顺序的估计点，纵轴为持有程度，虚线为活跃阈值
const shown = computed(() => (d.value?.misconceptions || []).slice(0, 6))
// 全部估计点在两天之内时横轴按时刻标注，否则按日期
const sameDay = computed(() => {
  const ts = shown.value.flatMap((m) => m.points.map((p) => Date.parse(p.at)))
  return ts.length > 0 && Math.max(...ts) - Math.min(...ts) < 2 * 86400e3
})
// 第 14 轮：误解变化只用墨蓝的深浅区分（深、中、浅），再配线型与标记形状
const INKS = ['#1f3a93', '#4d66b5', '#8797cf']
const DASH = ['solid', 'dashed', 'dotted'] as const
const SYMS = ['circle', 'rect', 'triangle', 'diamond']
const option = computed(() => {
  const c = chartColors()
  return {
    ...motion.drawLine(),
    grid: { left: 32, right: 12, top: 34, bottom: 26 },
    legend: { type: 'scroll', top: 0, left: 0, right: 0, itemWidth: 24, itemHeight: 8, pageIconSize: 10, formatter: (n: string) => (n.length > 14 ? n.slice(0, 14) + '…' : n) },
    tooltip: { trigger: 'item', formatter: (p: { seriesName: string; data: [string, number] }) => `${p.seriesName}<br/>${fmtTime(p.data[0])}：${p.data[1].toFixed(2)}` },
    xAxis: { type: 'time', axisLabel: { formatter: sameDay.value ? '{HH}:{mm}' : '{MM}-{dd}', hideOverlap: true }, splitLine: { show: false } },
    yAxis: { type: 'value', min: 0, max: 1, interval: 0.5, axisLine: { show: false } },
    // 仍有误解的实线、已消除的淡一些，各条靠墨蓝深浅、线型与标记区分，悬停时其余变淡
    series: shown.value.map((m, i) => ({
      name: m.text, type: 'line', step: 'end', symbol: SYMS[i % SYMS.length], symbolSize: 6, data: m.points.map((p) => [p.at, p.level]),
      lineStyle: { width: 2, color: INKS[i % INKS.length], type: DASH[i % DASH.length], opacity: m.active ? 1 : 0.45 }, itemStyle: { color: INKS[i % INKS.length], opacity: m.active ? 1 : 0.45 },
      emphasis: { focus: 'series', lineStyle: { width: 3, opacity: 1 } },
      markLine: i === 0 ? { silent: true, symbol: 'none', data: [{ yAxis: 0.5 }], lineStyle: { color: c.dim, type: 'dashed' },
                            label: { formatter: '仍有误解', position: 'insideStartTop', color: c.muted, fontSize: 11 } } : undefined,
    })),
  }
})
const chartLabel = computed(() => '误解变化：' + shown.value.map((m) => `${m.text} 从 ${m.points[0]?.level} 到 ${m.points[m.points.length - 1]?.level}`).join('；'))
</script>

<template>
  <div v-if="d" class="page">
    <PageBand>
      <template #title><h1 class="num">{{ d.student.login_name }}</h1></template>
      <template #sub>学生<template v-if="lastSeen"> · 最近来过 {{ fmtTime(lastSeen) }}</template></template>
      <StatTile tone="ink" label="学过" unit="节" icon="book" :value="sum?.learned" :hint="sum ? `共 ${sum.sections} 节` : ''" :index="0" />
      <StatTile label="对话" unit="段" icon="bubble" :value="d.conversations.length" :hint="`${turns} 轮`" :index="1" />
      <StatTile label="练习通过" icon="check" :value="passed" :hint="`共 ${d.exercises.length} 道`" :index="2" />
      <StatTile :tone="held === 0 ? 'neutral' : 'ochre'" label="仍有误解" icon="question" :value="held" :hint="cleared ? `已消除 ${cleared} 个` : ''" :index="3" />
    </PageBand>

    <div class="layout">
      <section class="surface panel rise">
        <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="book" :size="13" /></span>学习进度</h2></div>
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
                <span v-for="m in s.misconceptions" :key="m.mu_id" class="mu">{{ m.text }}</span>
              </div>
            </li>
          </ul>
        </div>
      </section>

      <div class="col">
        <section class="surface panel rise" style="--i: 1">
          <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="question" :size="13" /></span>误解变化</h2></div>
          <template v-if="d.misconceptions.length">
            <EChart :option="option" :label="chartLabel" :height="220" />
            <ul class="grouped mlist">
              <li v-for="m in d.misconceptions" :key="m.mu_id">
                <span class="m-t">{{ m.text }}</span>
                <span v-if="m.active" class="tag pr"><i class="dot" aria-hidden="true" />仍有误解</span><span v-else class="tag ok">已消除</span>
                <div class="dim">{{ m.section ? `《${m.lecture}》${m.section}` : m.topic }}</div>
              </li>
            </ul>
          </template>
          <p v-else class="empty">还没有误解记录</p>
        </section>

        <section class="surface panel rise" style="--i: 2">
          <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="code" :size="13" /></span>练习记录</h2></div>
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
          <p v-else class="empty">还没有练习</p>
        </section>

        <section class="surface panel rise" style="--i: 3">
          <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="bubble" :size="13" /></span>对话</h2><span class="dim">{{ d.conversations.length }} 段</span></div>
          <ul v-if="d.conversations.length" class="grouped">
            <li v-for="c in d.conversations" :key="c.id" class="conv">
              <RouterLink :to="`/teach/conversations/${c.id}`">{{ c.title }}</RouterLink>
              <span class="num dim">{{ c.turns }} 轮 · {{ fmtTime(c.last_active_at) }}</span>
            </li>
          </ul>
          <p v-else class="empty">还没有对话</p>
        </section>
      </div>
    </div>
  </div>
  <div v-else class="page"><div class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div></div>
</template>

<style scoped>
.layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; align-items: start; }
.col { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; min-width: 0; }
.lec + .lec { margin-top: 14px; }
.sec { padding: 10px 0; }
.sec-row { display: flex; align-items: center; gap: 10px; }
.n { width: 22px; text-align: right; color: var(--text-muted); font-size: var(--fs-subhead); flex-shrink: 0; }
.sec-t { flex: 1; min-width: 0; font-size: var(--fs-callout); }
.sec-sub { margin: 4px 0 0 32px; display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: center; }
.state { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 8px; border-radius: var(--r-tag); white-space: nowrap; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
.state { color: var(--c-text); background: var(--c-soft); }
.state.new { --c-text: var(--text-muted); --c-soft: var(--fill); } .state.learned { --c-text: var(--ink-text); --c-soft: var(--ink-soft); } .state.practiced { --c-text: var(--ink-text); --c-soft: var(--ink-soft); } .state.review { --c-text: var(--ochre-text); --c-soft: var(--ochre-soft); }
.mu { font-size: var(--fs-footnote); padding: 1px 8px; border-radius: var(--r-tag); color: var(--ochre-text); background: var(--ochre-soft); }
.mlist { margin-top: 8px; }
.mlist li { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: baseline; }
.mlist .dim { flex-basis: 100%; }
.m-t { font-size: var(--fs-callout); }
.tag { font-size: var(--fs-footnote); font-weight: 600; padding: 1px 8px; border-radius: var(--r-tag); }
/* 误解列表里每条都可能“仍有误解”，用中性小胶囊加一枚赭色小圆点（提醒），不让整列都是赭色 */
.tag { display: inline-flex; align-items: center; gap: 5px; }
.tag.pr { color: var(--text-2); background: var(--fill); }
.tag .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--ochre); }
.tag.ok { color: var(--text-2); background: var(--fill); }
.ex { display: flex; gap: 12px; align-items: center; }
.ex-ico { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; background: var(--fill); color: var(--text-muted); flex-shrink: 0; }
.ex-ico.ok { background: var(--ink); color: #f5f7fc; }
.ex-main { flex: 1; min-width: 0; }
.ex-t { color: var(--text); font-weight: 600; }
.ex-t:hover { color: var(--tint); }
.conv { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
@media (max-width: 1000px) { .layout { grid-template-columns: minmax(0, 1fr); } }
</style>
