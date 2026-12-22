<script setup lang="ts">
// 学情（DOC-07 3.0 第 5.4 节，FR-DSH-01~04）：一句话结论；四个统计块；常见误解（按人数的数据条，展开看典型说法与相关对话）；
// 薄弱章节；讲义未覆盖的提问。时间范围放在工具栏中部。只统计真实使用的对话，学生只以匿名账号出现。
import { computed, onMounted, ref, watch } from 'vue'
import DataBar from '@/components/DataBar.vue'
import CourseNotReady from '@/components/teach/CourseNotReady.vue'
import GroupFilter from '@/components/teach/GroupFilter.vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SetupGuide from '@/components/teach/SetupGuide.vue'
import StatTile from '@/components/StatTile.vue'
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
  if (!cid.value) return
  try {
    const g = { group: ins.group }
    const q = { ...range.value, ...g }
    ;[ov.value, mus.value, weak.value, unc.value] = await Promise.all([
      api.get<Overview>(`/courses/${cid.value}/insights/overview`, q),
      api.get<MuInsight[]>(`/courses/${cid.value}/insights/misconceptions`, g),
      api.get<WeakSection[]>(`/courses/${cid.value}/insights/weak-sections`, g),
      api.get<Page<UncoveredRow>>(`/courses/${cid.value}/insights/uncovered`, { ...q, size: 8 }),
    ])
  } catch (e) { toastError(e) }
}
async function moreUncovered() {
  if (!unc.value || !cid.value) return
  try {
    const next = await api.get<Page<UncoveredRow>>(`/courses/${cid.value}/insights/uncovered`, { ...range.value, group: ins.group, size: 8, page: unc.value.page + 1 })
    unc.value = { ...next, items: [...unc.value.items, ...next.items] }
  } catch (e) { toastError(e) }
}
onMounted(load)
watch(() => [ins.days, ins.group], load)

const pct = (x: number | null | undefined) => (x === null || x === undefined ? null : Math.round(x * 100))
const spark = (k: 'students' | 'conversations' | 'submissions' | 'uncovered') => ov.value?.trend.map((d) => d[k])
const days7 = computed(() => ov.value?.trend.map((d) => d.date))
const pctFmt = (v: number, i: number) => (ov.value?.trend[i]?.submissions ? `${Math.round(v * 100)}%` : '没有提交')
const passSpark = computed(() => ov.value?.trend.map((d) => (d.submissions ? d.passed / d.submissions : 0)))
const md = (d: string) => { const [, m, day] = d.split('-'); return `${Number(m)}月${Number(day)}日` }
const muMax = computed(() => Math.max(1, ...(mus.value || []).map((m) => m.students)))
// 薄弱章节可以只看一份讲义（N8-05）；讲义列表取自返回的章节
const weakLectures = computed(() => [...new Map((weak.value || []).map((w) => [w.lecture_id, w.lecture])).entries()])
const weakRows = computed(() => (weak.value || []).filter((w) => w.weak && (!ins.lecture || w.lecture_id === ins.lecture)).slice(0, 6))
const where = (x: { lecture?: string; section?: string }) => (x.section ? `${x.lecture ? `《${x.lecture}》` : ''}${x.section}` : '')
</script>

<template>
  <div class="page">
    <PageBand class="ins-band">
      <template #title><h1>学情</h1></template>
      <template v-if="cid" #sub>{{ ov ? `${md(ov.from)} – ${md(ov.to)}` : '\u00a0' }}</template>
      <!-- 筛选放在墨带右侧，工具栏中部只放本页的分区标签（第 12 轮 U12-06） -->
      <template v-if="cid" #actions>
        <GroupFilter bare />
        <SegmentedControl v-model="days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }]" />
      </template>
      <template v-if="cid">
      <StatTile tone="ink" label="活跃学生" icon="person" :value="ov?.total.students" :spark="spark('students')" :days="days7" :hint="ov ? `${ov.total.turns} 轮问答` : undefined" :index="0" />
      <StatTile label="对话" icon="bubble" :value="ov?.total.conversations" :spark="spark('conversations')" :days="days7" :hint="ov ? `改写 ${ov.total.rewritten} 轮` : undefined" :index="1" />
      <StatTile label="练习通过率" icon="check" :value="pct(ov?.total.pass_rate)" unit="%" :spark="passSpark" :days="days7" :spark-fmt="pctFmt" :hint="!ov ? undefined : ov.total.submissions ? `${ov.total.passed}/${ov.total.submissions} 次提交全部通过` : '还没有提交'" :index="2" />
      <StatTile label="讲义未覆盖" icon="question" :value="ov?.total.uncovered" :spark="spark('uncovered')" :days="days7" :hint="ov ? '个提问' : undefined" :index="3" />
      </template>
    </PageBand>

    <SetupGuide class="setup" />
    <template v-if="cid">
    <CourseNotReady />
    <div class="grid grid-2">
      <section class="surface panel rise" style="--i: 2">
        <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="question" :size="13" /></span>常见误解</h2><span class="dim">按仍有误解的学生数</span></div>
        <div v-if="!mus" class="list-skel" aria-hidden="true"><span v-for="i in 4" :key="i" class="skel" /></div>
        <ol v-else-if="mus.length" class="mus grouped">
          <li v-for="(m, i) in mus.slice(0, 8)" :key="m.mu_id">
            <button class="mu-top" type="button" :aria-expanded="open === m.mu_id" @click="open = open === m.mu_id ? null : m.mu_id">
              <Icon name="chevron-right" :size="13" class="chev" :class="{ on: open === m.mu_id }" />
              <span class="mu-text">{{ m.text }}</span>
              <span class="cnt-wrap"><span class="num cnt" title="仍有这个误解的学生">{{ m.students }}<small>人</small></span><small v-if="m.students !== m.students_7d_ago" class="chg num" :class="m.students > m.students_7d_ago ? 'up' : 'down'">较 7 天前 {{ m.students > m.students_7d_ago ? '+' : '−' }}{{ Math.abs(m.students - m.students_7d_ago) }}</small></span>
            </button>
            <DataBar :value="m.students" :max="muMax" :index="i" color="var(--ink)" />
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
        <p v-else class="empty"><Icon name="sparkle" :size="28" /><br />暂无常见误解</p>
      </section>

      <section class="surface panel rise" style="--i: 3">
        <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="book" :size="13" /></span>薄弱章节</h2>
          <select v-if="weakLectures.length > 1" v-model.number="ins.lecture" class="select sel-sm" aria-label="讲义">
            <option :value="null">全部讲义</option>
            <option v-for="[id, name] in weakLectures" :key="id" :value="id">{{ name }}</option>
          </select>
        </div>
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
        <p v-else class="empty"><Icon name="check" :size="28" /><br />暂无薄弱章节</p>
      </section>
    </div>

    <section class="surface panel rise mt" style="--i: 4">
      <div class="panel-head sem-head"><h2 class="sem-h"><span class="sem-ic"><Icon name="bubble" :size="13" /></span>讲义未覆盖的提问</h2><span v-if="unc" class="dim">{{ unc.total }} 条</span></div>
      <div v-if="!unc" class="list-skel" aria-hidden="true"><span v-for="i in 3" :key="i" class="skel" /></div>
      <ul v-else-if="unc.items.length" class="grouped unc">
        <li v-for="u in unc.items" :key="u.turn_id">
          <RouterLink :to="{ path: `/teach/conversations/${u.conversation_id}`, hash: `#t${u.seq}` }" class="q">“{{ u.text }}”</RouterLink>
          <span class="num dim">{{ u.student.login_name }} · {{ u.title }} · {{ fmtTime(u.created_at) }}</span>
        </li>
      </ul>
      <p v-else class="empty">暂无未覆盖的提问</p>
      <div v-if="unc && unc.items.length < unc.total" class="more"><button class="btn btn-plain btn-sm" type="button" @click="moreUncovered">显示更多（还有 {{ unc.total - unc.items.length }} 条）</button></div>
    </section>
    </template>
  </div>
</template>

<style scoped>
.head-filters { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.mt { margin-top: 16px; }
.setup { margin-bottom: 16px; }
.sel-sm { width: auto; max-width: 220px; height: 32px; min-height: 32px; padding-top: 0; padding-bottom: 0; font-size: var(--fs-footnote); }
.list-skel { display: grid; gap: 14px; } .list-skel .skel { height: 38px; }
.empty .ico { color: var(--text-dim); margin-bottom: 6px; }
.mu-top { display: flex; width: 100%; align-items: baseline; gap: 8px; margin-bottom: 6px; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-callout); color: var(--text); text-align: left; cursor: pointer; }
.chev { flex-shrink: 0; color: var(--text-muted); transition: transform 0.3s var(--spring); align-self: center; }
.chev.on { transform: rotate(90deg); }
.mu-text { flex: 1; }
.cnt-wrap { display: grid; justify-items: end; line-height: 1.15; flex-shrink: 0; }
.cnt { font-weight: 700; font-size: var(--fs-title-3); white-space: nowrap; color: var(--text); }
.cnt small { font-size: var(--fs-footnote); font-weight: 600; margin-left: 2px; }
.chg { font-size: var(--fs-caption); font-weight: 600; white-space: nowrap; }
.chg.up { color: var(--ochre-text); } .chg.down { color: var(--text-muted); }
.sec { display: block; margin-top: 4px; }
.mu-more { margin: 10px 0 0 21px; padding: 10px 12px; border-radius: var(--r-card); background: var(--surface-2); display: grid; gap: 4px; }
.phr, .convs { margin: 0 0 6px; padding: 0; list-style: none; display: grid; gap: 4px; font-size: var(--fs-subhead); }
.phr li { color: var(--text-2); }
.convs li { display: flex; gap: 10px; flex-wrap: wrap; align-items: baseline; }
.w-top { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; font-size: var(--fs-callout); }
.w-title { color: var(--text); }
.w-stats { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 6px; }
.tag { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 8px; border-radius: var(--r-tag); color: var(--text-2); background: var(--fill); }
/* 第 14 轮：仍有误解、通过率偏低用墨蓝淡底小胶囊（同 3.0），其余中性；误解人数比 7 天前多是提醒，写成赭色小字 */
.tag.pr, .tag.bad { color: var(--accent-text); background: var(--tint-soft); }
.small { font-size: var(--fs-footnote); white-space: nowrap; }
.unc li { display: grid; gap: 2px; }
.q { color: var(--text); font-size: var(--fs-callout); }
.q:hover { color: var(--tint); }
.more { display: flex; justify-content: center; margin-top: 8px; }
</style>
