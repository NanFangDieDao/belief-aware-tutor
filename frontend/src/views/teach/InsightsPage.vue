<script setup lang="ts">
// 学情（DOC-07 3.0 第 5.4 节，FR-DSH-01~04）：一句话结论；四个统计块；常见误解（按人数的数据条，展开看典型说法与相关对话）；
// 薄弱章节；讲义未覆盖的提问。时间范围放在工具栏中部。只统计真实使用的对话，学生只以匿名账号出现。
import { computed, onMounted, ref, watch } from 'vue'
import DataBar from '@/components/DataBar.vue'
import CourseNotReady from '@/components/teach/CourseNotReady.vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StatTile from '@/components/StatTile.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { MuInsight, Overview, Page, UncoveredRow, WeakSection } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { useInsights, type Days } from '@/stores/insights'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const ins = useInsights()
const cid = computed(() => auth.course?.id)
const ov = ref<Overview | null>(null)
const mus = ref<MuInsight[] | null>(null)
const weak = ref<WeakSection[] | null>(null)
const unc = ref<Page<UncoveredRow> | null>(null)
const open = ref<string | null>(null)
const days = computed<Days>({ get: () => (ins.days || 90), set: (v) => { ins.days = v } })
// 学情只看有限的时间范围；在列表页选了“全部”时这里按 90 天
const range = computed(() => rangeOf(ins.days || 90))
function rangeOf(n: number) {
  const iso = (d: Date) => new Date(d.getTime() + 8 * 3600e3).toISOString().slice(0, 10)
  const to = new Date()
  return { from: iso(new Date(to.getTime() - (n - 1) * 86400e3)), to: iso(to) }
}

async function load() {
  try {
    const q = range.value
    ;[ov.value, mus.value, weak.value, unc.value] = await Promise.all([
      api.get<Overview>(`/courses/${cid.value}/insights/overview`, q),
      api.get<MuInsight[]>(`/courses/${cid.value}/insights/misconceptions`),
      api.get<WeakSection[]>(`/courses/${cid.value}/insights/weak-sections`),
      api.get<Page<UncoveredRow>>(`/courses/${cid.value}/insights/uncovered`, { ...q, size: 8 }),
    ])
  } catch (e) { toastError(e) }
}
async function moreUncovered() {
  if (!unc.value) return
  try {
    const next = await api.get<Page<UncoveredRow>>(`/courses/${cid.value}/insights/uncovered`, { ...range.value, size: 8, page: unc.value.page + 1 })
    unc.value = { ...next, items: [...unc.value.items, ...next.items] }
  } catch (e) { toastError(e) }
}
onMounted(load)
watch(() => ins.days, load)

const pct = (x: number | null | undefined) => (x === null || x === undefined ? null : Math.round(x * 100))
const spark = (k: 'students' | 'conversations' | 'submissions' | 'uncovered') => ov.value?.trend.map((d) => d[k])
const passSpark = computed(() => ov.value?.trend.map((d) => (d.submissions ? d.passed / d.submissions : 0)))
// 一句话结论（charting-data.md：用描述性文字帮助理解）
const summary = computed(() => {
  const o = ov.value
  if (!o) return ''
  const t = o.total
  if (!t.turns) return `这 ${o.trend.length} 天还没有学生使用。`
  const parts = [`这 ${o.trend.length} 天有 ${t.students} 名学生进行了 ${t.conversations} 段对话，共 ${t.turns} 轮`]
  parts.push(t.submissions ? `练习提交 ${t.submissions} 次，${pct(t.pass_rate)}% 全部通过` : '还没有练习提交')
  if (t.uncovered) parts.push(`有 ${t.uncovered} 个提问讲义里没有覆盖`)
  const top = mus.value?.[0]
  return parts.join('，') + '。' + (top ? `最常见的误解是“${top.text}”，${top.students} 名学生仍持有。` : '')
})
const muMax = computed(() => Math.max(1, ...(mus.value || []).map((m) => m.students)))
const weakRows = computed(() => (weak.value || []).filter((w) => w.weak).slice(0, 6))
const where = (x: { lecture?: string; section?: string }) => (x.section ? `${x.lecture ? `《${x.lecture}》` : ''}${x.section}` : '')
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>学情</h1>
        <p>{{ ov ? `${ov.from} 至 ${ov.to}，北京时间。只统计学生的真实使用。` : '加载中…' }}</p>
      </div>
      <ToolbarItems area="center">
        <SegmentedControl v-model="days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }]" />
      </ToolbarItems>
    </div>

    <CourseNotReady />
    <p v-if="summary" class="summary rise">{{ summary }}</p>
    <div class="grid grid-4">
      <StatTile label="活跃学生" icon="person" :value="ov?.total.students" :spark="spark('students')" :hint="`${ov?.total.conversations ?? 0} 段对话 · ${ov?.total.turns ?? 0} 轮`" tone="series" :index="0" />
      <StatTile label="对话" icon="bubble" :value="ov?.total.conversations" :spark="spark('conversations')" :hint="`其中 ${ov?.total.rewritten ?? 0} 轮讲解经核对后改写`" tone="evidence" :index="1" />
      <StatTile label="练习通过率" icon="check" :value="pct(ov?.total.pass_rate)" unit="%" :spark="passSpark" :hint="ov?.total.submissions ? `${ov.total.passed}/${ov.total.submissions} 次提交全部通过` : '还没有提交'" tone="fix" :index="2" />
      <StatTile label="讲义未覆盖" icon="question" :value="ov?.total.uncovered" :spark="spark('uncovered')" hint="讲义里找不到依据的提问" tone="question" :index="3" />
    </div>

    <div class="grid grid-2 mt">
      <section class="surface panel rise" style="--i: 2">
        <div class="panel-head"><h2>常见误解</h2><span class="dim">当前仍持有的学生人数</span></div>
        <div v-if="!mus" class="list-skel" aria-hidden="true"><span v-for="i in 4" :key="i" class="skel" /></div>
        <ol v-else-if="mus.length" class="mus grouped">
          <li v-for="(m, i) in mus.slice(0, 8)" :key="m.mu_id">
            <button class="mu-top" type="button" :aria-expanded="open === m.mu_id" @click="open = open === m.mu_id ? null : m.mu_id">
              <Icon name="chevron-right" :size="13" class="chev" :class="{ on: open === m.mu_id }" />
              <span class="mu-text">{{ m.text }}</span>
              <span class="num cnt">{{ m.students }}<small v-if="m.students !== m.students_7d_ago" class="muted" title="与 7 天前相比"> {{ m.students > m.students_7d_ago ? '↑' : '↓' }}{{ Math.abs(m.students - m.students_7d_ago) }}</small></span>
            </button>
            <DataBar :value="m.students" :max="muMax" :index="i" color="var(--pressure)" />
            <span v-if="where(m)" class="dim sec">{{ where(m) }}</span>
            <div v-if="open === m.mu_id" class="mu-more rise">
              <template v-if="m.phrasings.length">
                <div class="label">学生常这样说</div>
                <ul class="phr"><li v-for="(x, k) in m.phrasings" :key="k">“{{ x }}”</li></ul>
              </template>
              <div class="label">相关对话</div>
              <ul class="convs">
                <li v-for="c in m.conversations" :key="c.id">
                  <RouterLink :to="`/teach/conversations/${c.id}`">{{ c.title }}</RouterLink>
                  <span class="num dim">{{ c.student.login_name }} · {{ fmtTime(c.last_active_at) }}</span>
                </li>
              </ul>
            </div>
          </li>
        </ol>
        <p v-else class="empty"><Icon name="sparkle" :size="28" /><br />还没有学生持有的误解。</p>
      </section>

      <section class="surface panel rise" style="--i: 3">
        <div class="panel-head"><h2>薄弱章节</h2><span class="dim">误解集中或练习通过率低于 60%</span></div>
        <div v-if="!weak" class="list-skel" aria-hidden="true"><span v-for="i in 4" :key="i" class="skel" /></div>
        <ul v-else-if="weakRows.length" class="grouped weak">
          <li v-for="(w, i) in weakRows" :key="w.section_id" :style="stagger(i)">
            <div class="w-top">
              <span class="w-title"><span class="num dim">{{ w.n }}</span> {{ w.title }}</span>
              <RouterLink :to="{ path: '/teach/conversations', query: { section: w.section_id } }" class="small">相关对话</RouterLink>
            </div>
            <div class="dim">《{{ w.lecture }}》 · {{ w.learners }} 人学过</div>
            <div class="w-stats">
              <span v-if="w.misconception_students" class="tag pr">{{ w.misconception_students }} 人仍有误解</span>
              <span v-if="w.pass_rate !== null" class="tag" :class="w.pass_rate < 0.6 ? 'bad' : 'ok'">通过率 {{ pct(w.pass_rate) }}%（{{ w.passed }}/{{ w.submissions }}）</span>
              <span v-else class="tag">还没有练习提交</span>
            </div>
          </li>
        </ul>
        <p v-else class="empty"><Icon name="check" :size="28" /><br />暂时没有薄弱章节。</p>
      </section>
    </div>

    <section class="surface panel rise mt" style="--i: 4">
      <div class="panel-head"><h2>讲义未覆盖的提问</h2><span class="dim">可据此补充讲义</span></div>
      <div v-if="!unc" class="list-skel" aria-hidden="true"><span v-for="i in 3" :key="i" class="skel" /></div>
      <ul v-else-if="unc.items.length" class="grouped unc">
        <li v-for="u in unc.items" :key="u.turn_id">
          <RouterLink :to="{ path: `/teach/conversations/${u.conversation_id}`, hash: `#t${u.seq}` }" class="q">“{{ u.text }}”</RouterLink>
          <span class="num dim">{{ u.student.login_name }} · {{ u.title }} · {{ fmtTime(u.created_at) }}</span>
        </li>
      </ul>
      <p v-else class="empty">所选时间内没有讲义未覆盖的提问。</p>
      <div v-if="unc && unc.items.length < unc.total" class="more"><button class="btn btn-plain btn-sm" type="button" @click="moreUncovered">显示更多（还有 {{ unc.total - unc.items.length }} 条）</button></div>
    </section>
  </div>
</template>

<style scoped>
.mt { margin-top: 16px; }
.summary { margin: -4px 0 16px; font-size: var(--fs-callout); color: var(--text-2); max-width: 72ch; }
.list-skel { display: grid; gap: 14px; } .list-skel .skel { height: 38px; }
.empty .ico { color: var(--text-dim); margin-bottom: 6px; }
.mu-top { display: flex; width: 100%; align-items: baseline; gap: 8px; margin-bottom: 6px; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-callout); color: var(--text); text-align: left; cursor: pointer; }
.chev { flex-shrink: 0; color: var(--text-muted); transition: transform 0.3s var(--spring); align-self: center; }
.chev.on { transform: rotate(90deg); }
.mu-text { flex: 1; }
.cnt { font-weight: 700; font-size: var(--fs-headline); white-space: nowrap; }
.cnt small { font-size: var(--fs-footnote); font-weight: 500; }
.sec { display: block; margin-top: 4px; }
.mu-more { margin: 10px 0 0 21px; padding: 10px 12px; border-radius: var(--r-card); background: var(--surface-2); display: grid; gap: 4px; }
.phr, .convs { margin: 0 0 6px; padding: 0; list-style: none; display: grid; gap: 4px; font-size: var(--fs-subhead); }
.phr li { color: var(--text-2); }
.convs li { display: flex; gap: 10px; flex-wrap: wrap; align-items: baseline; }
.w-top { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; font-size: var(--fs-callout); }
.w-title { color: var(--text); }
.w-stats { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }
.tag { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 8px; border-radius: var(--r-tag); color: var(--text-2); background: var(--fill); }
.tag.pr { color: var(--pressure); background: color-mix(in srgb, var(--pressure) 12%, transparent); }
.tag.bad { color: var(--drift-soft); background: color-mix(in srgb, var(--drift) 10%, transparent); }
.tag.ok { color: var(--fix); background: color-mix(in srgb, var(--fix) 12%, transparent); }
.small { font-size: var(--fs-footnote); white-space: nowrap; }
.unc li { display: grid; gap: 2px; }
.q { color: var(--text); font-size: var(--fs-callout); }
.q:hover { color: var(--tint); }
.more { display: flex; justify-content: center; margin-top: 8px; }
</style>
