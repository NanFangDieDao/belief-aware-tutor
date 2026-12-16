<script setup lang="ts">
// 对话记录（DOC-07 3.0 第 5.4 节，FR-DSH-05）：学生、标题、轮数、最近活动、“改写过”标记。
// 页首右侧为时间范围；页首下方一行紧凑筛选（班级、学生、讲义、章节为不带标签的下拉，“只看改写过的”为切换胶囊），
// 窄屏收进“筛选”按钮（第 12 轮 W12-08）。整行可点开对话。从学情页与学生页带着筛选条件跳转过来。
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import GroupFilter from '@/components/teach/GroupFilter.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import { api } from '@/api/client'
import type { ConvRow, Overview, Page, StudentRow, WeakSection } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { useInsights } from '@/stores/insights'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const ins = useInsights()
const route = useRoute()
const router = useRouter()
const cid = computed(() => auth.course?.id)
const data = ref<Page<ConvRow> | null>(null)
const maxTurns = computed(() => Math.max(1, ...(data.value?.items || []).map((c) => c.turns)))
const students = ref<StudentRow[]>([])
const sections = ref<WeakSection[]>([])
const page = ref(1)
const SIZE = 20

const num = (x: unknown) => (x === undefined || x === null || x === '' ? null : Number(x))
ins.student = num(route.query.student) ?? ins.student
ins.section = num(route.query.section) ?? ins.section
if (route.query.rewritten !== undefined) ins.rewritten = route.query.rewritten === '1' || route.query.rewritten === 'true'
if (route.query.section || route.query.student) ins.days = 0

// 浅墨页头右侧的计数（第 13 轮）：对话（青）· 改写（朱，更正）· 讲义未覆盖（青），跟着时间范围与班级
const counts = ref<Overview['total'] | null>(null)
async function loadCounts() {
  try {
    const r = ins.range as { from?: string; to?: string }
    const to = r.to || new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)
    counts.value = (await api.get<Overview>(`/courses/${cid.value}/insights/overview`, { from: r.from || '2000-01-01', to, group: ins.group })).total
  } catch { counts.value = null }
}
async function load() {
  try {
    data.value = await api.get<Page<ConvRow>>(`/courses/${cid.value}/conversations`, {
      ...ins.range, page: page.value, size: SIZE,
      ...(ins.student ? { student: ins.student } : {}), ...(ins.section ? { section: ins.section } : {}),
      ...(ins.rewritten ? { rewritten: 'true' } : {}), group: ins.group, lecture: ins.lecture,
    })
  } catch (e) { toastError(e) }
}
onMounted(async () => {
  load()
  loadCounts()
  ;[students.value, sections.value] = await Promise.all([
    api.get<StudentRow[]>(`/courses/${cid.value}/students`).catch(() => []),
    api.get<WeakSection[]>(`/courses/${cid.value}/insights/weak-sections`).catch(() => []),
  ])
})
watch(() => [ins.days, ins.student, ins.section, ins.rewritten, ins.group, ins.lecture], () => {
  page.value = 1
  router.replace({ query: { ...(ins.student ? { student: ins.student } : {}), ...(ins.section ? { section: ins.section } : {}), ...(ins.rewritten ? { rewritten: '1' } : {}) } })
  load()
})
watch(() => [ins.days, ins.group], loadCounts)
watch(page, load)
const pages = computed(() => Math.max(1, Math.ceil((data.value?.total || 0) / SIZE)))
// 章节下拉按讲义分组、按讲义内顺序
const byLecture = computed(() => {
  const m = new Map<string, WeakSection[]>()
  for (const s of [...sections.value].sort((a, b) => a.lecture_id - b.lecture_id || a.n - b.n)) {
    if (!m.has(s.lecture)) m.set(s.lecture, [])
    m.get(s.lecture)!.push(s)
  }
  return [...m.entries()]
})
const lectures = computed(() => [...new Map(sections.value.map((s) => [s.lecture_id, s.lecture])).entries()])
// 选了讲义时，章节只列这份讲义的；已选的章节不属于它就清掉
const sectionGroups = computed(() => byLecture.value.filter(([, secs]) => !ins.lecture || secs[0].lecture_id === ins.lecture))
watch(() => ins.lecture, (l) => { if (l && ins.section && !sections.value.some((s) => s.section_id === ins.section && s.lecture_id === l)) ins.section = null })
const filtered = computed(() => !!(ins.student || ins.section || ins.rewritten || ins.group || ins.lecture))
const nActive = computed(() => [ins.student, ins.section, ins.rewritten, ins.group, ins.lecture].filter(Boolean).length)
const showFilters = ref(false)
function openRow(e: MouseEvent, id: number) {
  if ((e.target as HTMLElement).closest('a, button')) return
  router.push(`/teach/conversations/${id}`)
}
function clear() { ins.student = null; ins.section = null; ins.rewritten = false; ins.group = null; ins.lecture = null }
</script>

<template>
  <div class="page">
    <PageBand light>
      <template #title><h1>对话记录</h1></template>
      <!-- 时间范围是筛选，放在页首右侧（第 12 轮 U12-06） -->
      <template #actions>
        <span v-if="counts" class="counts" data-test="conv-counts">
          <span class="sem-pill sem-teal num"><Icon name="bubble" :size="13" />对话 {{ counts.conversations }}</span>
          <span class="sem-pill sem-seal num"><Icon name="pencil" :size="13" />改写 {{ counts.rewritten }}</span>
          <span class="sem-pill sem-teal num"><Icon name="question" :size="13" />未覆盖 {{ counts.uncovered }}</span>
        </span>
        <SegmentedControl v-model="ins.days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }, { value: 0, label: '全部' }]" />
      </template>
    </PageBand>

    <div class="fbar rise" role="group" aria-label="筛选">
      <button class="fchip f-toggle" :class="{ on: nActive }" type="button" :aria-expanded="showFilters" @click="showFilters = !showFilters">
        <Icon name="sliders" :size="14" />筛选<span v-if="nActive" class="num"> · {{ nActive }}</span>
      </button>
      <div class="fitems" :class="{ open: showFilters }">
        <GroupFilter chip />
        <select v-model.number="ins.student" class="fchip-sel" :class="{ on: ins.student }" aria-label="学生">
          <option :value="null">全部学生</option>
          <option v-for="s in students" :key="s.id" :value="s.id">{{ s.login_name }}</option>
        </select>
        <select v-if="lectures.length > 1" v-model.number="ins.lecture" class="fchip-sel" :class="{ on: ins.lecture }" aria-label="讲义" data-test="lecture-filter">
          <option :value="null">全部讲义</option>
          <option v-for="[id, name] in lectures" :key="id" :value="id">{{ name }}</option>
        </select>
        <select v-model.number="ins.section" class="fchip-sel" :class="{ on: ins.section }" aria-label="章节">
          <option :value="null">全部章节</option>
          <optgroup v-for="[lec, secs] in sectionGroups" :key="lec" :label="lec">
            <option v-for="s in secs" :key="s.section_id" :value="s.section_id">{{ s.n }}. {{ s.title }}</option>
          </optgroup>
        </select>
        <button class="fchip" :class="{ on: ins.rewritten }" type="button" :aria-pressed="ins.rewritten" data-test="rewritten-filter" @click="ins.rewritten = !ins.rewritten">只看改写过的</button>
        <button v-if="filtered" class="btn btn-plain btn-sm clear" type="button" @click="clear">清除筛选</button>
      </div>
    </div>

    <section class="surface panel table-wrap rise" style="--i: 1">
      <table class="data">
        <thead><tr><th>对话</th><th>学生</th><th class="r">轮数</th><th>标记</th><th>最近活动</th><th /></tr></thead>
        <tbody>
          <tr v-for="(c, i) in data?.items || []" :key="c.id" class="rise row-link" :style="stagger(i % 10)" @click="openRow($event, c.id)">
            <td class="c-title"><span class="t-ic" aria-hidden="true"><Icon name="bubble" :size="13" /></span><RouterLink :to="`/teach/conversations/${c.id}`" class="title">{{ c.title }}</RouterLink></td>
            <td class="c-who"><RouterLink :to="`/teach/students/${c.student.id}`" class="num who"><span class="av" aria-hidden="true">{{ c.student.login_name.slice(0, 1) }}</span>{{ c.student.login_name }}</RouterLink></td>
            <td class="num r c-turns"><span class="tbar" aria-hidden="true"><i :style="{ width: `${Math.max(8, (100 * c.turns) / maxTurns)}%` }" /></span>{{ c.turns }}<span class="u"> 轮</span></td>
            <td class="c-marks"><div class="marks">
              <span v-if="c.rewritten" class="sem-pill sem-seal" :title="`改写 ${c.rewritten} 轮`">改写过 {{ c.rewritten }}</span>
              <span v-if="c.exercises" class="sem-pill sem-pine">练习 {{ c.exercises }}</span>
              <span v-if="c.uncovered" class="sem-pill sem-teal" title="有讲义未覆盖的提问">未覆盖 {{ c.uncovered }}</span>
              <span v-if="c.archived" class="mark arch" title="学生已归档">已归档</span>
            </div></td>
            <td class="num muted c-time">{{ fmtTime(c.last_active_at) }}</td>
            <td class="go"><RouterLink :to="`/teach/conversations/${c.id}`" :aria-label="`打开 ${c.title}`"><Icon name="chevron-right" :size="14" /></RouterLink></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!data" class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div>
      <p v-else-if="!data.items.length" class="empty"><Icon name="bubble" :size="28" /><br />{{ filtered ? '没有符合条件的对话' : '还没有对话' }}</p>
      <div v-if="pages > 1" class="row pager">
        <button class="btn btn-ghost btn-sm" :disabled="page <= 1" type="button" @click="page--">上一页</button>
        <span class="num muted">{{ page }} / {{ pages }}</span>
        <button class="btn btn-ghost btn-sm" :disabled="page >= pages" type="button" @click="page++">下一页</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.counts { display: inline-flex; gap: 6px; flex-wrap: wrap; }
.fbar { margin: -4px 0 16px; }
.fitems { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
/* 1290 宽展开边栏时一行放下（R13 复看）：下拉框给上限、超出省略 */
.fitems :deep(.fchip-sel), .fitems .fchip-sel { max-width: 168px; text-overflow: ellipsis; }
.f-toggle { display: none; }
.clear { margin-left: 2px; }
.row-link { cursor: pointer; }
.who { color: var(--text); }
.who:hover { color: var(--tint); }
.u { display: none; }
/* 窄屏：每条对话排成两行（标题；学生 · 轮数 · 标记 · 时间），不再挤成窄列 */
@media (max-width: 560px) {
  table.data thead { display: none; }
  table.data tr.row-link { display: grid; grid-template-columns: auto auto minmax(0, 1fr) auto; align-items: center; column-gap: 10px; row-gap: 6px; padding: 12px 4px; border-bottom: 1px solid var(--divider); }
  table.data tr.row-link td { padding: 0; border: none; }
  .c-title { grid-column: 1 / -1; }
  .c-turns { text-align: left; color: var(--text-muted); }
  .tbar { display: none; }
  .u { display: inline; }
  .c-time { grid-column: 4; }
  .go { display: none; }
}
/* 窄屏：筛选收进一个按钮，点开再换行展开 */
@media (max-width: 720px) {
  .f-toggle { display: inline-flex; }
  .fitems { display: none; margin-top: 10px; }
  .fitems.open { display: flex; }
}
.r { text-align: right; }
.title { color: var(--text); font-weight: 600; }
.title:hover { color: var(--tint); }
.marks { display: flex; flex-wrap: wrap; gap: 6px; }
.mark { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 9px; border-radius: var(--r-pill); white-space: nowrap; color: var(--text-2); background: var(--fill); }
/* 第 13 轮 U13-05：标记按语义着色（改写过朱、练习松绿、未覆盖青），标题前一枚青色对话图标 */
.t-ic { display: inline-grid; place-items: center; width: 24px; height: 24px; margin-right: 10px; border-radius: 50%; background: var(--teal); color: #f5f7fc; vertical-align: middle; box-shadow: 0 4px 10px -6px var(--teal); }
.av { display: inline-grid; place-items: center; width: 22px; height: 22px; margin-right: 8px; border-radius: 50%; background: var(--ink); color: #f5f7fc; font-size: 11px; font-weight: 700; vertical-align: middle; }
.c-turns { white-space: nowrap; color: var(--teal-text); font-weight: 600; }
.tbar { display: inline-block; width: 56px; height: 6px; margin-right: 10px; border-radius: 3px; background: var(--teal-soft); vertical-align: middle; overflow: hidden; }
.tbar i { display: block; height: 100%; border-radius: inherit; background: var(--teal); }
.pager { justify-content: center; margin-top: 12px; }
.go a { display: inline-grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; color: var(--text-muted); }
.go a:hover { background: var(--fill); color: var(--text); }
.empty .ico { color: var(--text-dim); margin-bottom: 6px; }
</style>
