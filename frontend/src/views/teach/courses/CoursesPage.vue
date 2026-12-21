<script setup lang="ts">
// 课程（第 11 轮 U11-03；第 12 轮 U12-02，DOC-07 5.20 第 5.4 节）：分组列表（设置式的行），分“开放中”“不开放”两组，
// 已归档的收在最后、默认折叠。每行写课程名和一行说明（学科 · 讲义数 · 学生数），右侧一枚状态胶囊：开放给谁（淡墨）或“不开放”（灰）。
// 整行可点、悬停微微浮起；课程多于 8 门时页首出现搜索框。
// 第 13 轮 U13-03：占满宽度的表格式列表。浅墨页头下一排语义统计块（开放中墨蓝、近 7 天有提问青、待确认赭；R13-13 讲义不借用松绿）；
// 每组一张表，表头淡墨底，列为课程（学科在下，列宽有上限）、讲义、学生（墨蓝）、待确认（赭色胶囊）、近 7 天提问（青色小折线 + 去重人数，
// 为 0 写“—”，R13-12）、开放给、最后更新；余下宽度分给走势和开放给（R13-15）。
// 列表变窄时依次收起最后更新、讲义与开放给；很窄时每门课排成两行。
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import StatTile from '@/components/StatTile.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { CourseCard, CourseCreated } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtDay, toastError, toastInfo, toastOk } from '@/ui'

const auth = useAuth()
const router = useRouter()
const route = useRoute()
const cards = ref<CourseCard[] | null>(null)
const showArchived = ref(false)
const q = ref('')
async function load() {
  try { cards.value = await api.get<CourseCard[]>('/courses', { archived: 1 }) } catch (e) { toastError(e) }
}
onMounted(() => {
  load()
  // 从“开始使用”点进来时直接展开新建表单（R16-17）
  if (route.query.new !== undefined) { nc.open = true; router.replace({ query: {} }) }
})
const live = computed(() => (cards.value || []).filter((c) => !c.archived))
const shelved = computed(() => (cards.value || []).filter((c) => c.archived))
const match = (c: CourseCard) => !q.value.trim() || `${c.name} ${c.domain || ''}`.toLowerCase().includes(q.value.trim().toLowerCase())
const groups = computed(() => [
  { key: 'open', title: '开放中', rows: live.value.filter((c) => !c.closed && match(c)) },
  { key: 'closed', title: '不开放', rows: live.value.filter((c) => c.closed && match(c)) },
].filter((g) => g.rows.length))
const shelvedShown = computed(() => shelved.value.filter(match))
const line = (c: CourseCard) => [c.domain || '学科待定', `${c.lectures} 份讲义`, `${c.students} 名学生`].join(' · ')
const pill = (c: CourseCard) => (c.archived ? '已归档' : c.closed ? '不开放' : c.scope)
const totals = computed(() => ({
  open: live.value.filter((c) => !c.closed).length,
  closed: live.value.filter((c) => c.closed).length,
  asked: live.value.filter((c) => c.active_7d).length,
  today: live.value.filter((c) => (c.active_week || [])[6]).length,
  pending: live.value.reduce((n, c) => n + (c.pending || 0), 0),
  pendingCourses: live.value.filter((c) => c.pending).length,
}))
// 近 7 天小折线：7 个点，最高点贴顶；全是 0 时不画，写“—”
const SW = 96, SH = 24
function spark(v: number[] | undefined) {
  const a = v && v.length ? v : [0, 0, 0, 0, 0, 0, 0]
  const max = Math.max(1, ...a)
  const pts = a.map((x, i) => [(i / (a.length - 1)) * SW, SH - 2 - (x / max) * (SH - 4)])
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')
  return { line: d, area: `${d} L${SW} ${SH} L0 ${SH} Z`, last: pts[pts.length - 1] }
}

// 新建课程（U4-01、U4-02）：默认沿用当前课程的设置，建完即可给学生用；示例讲义按需勾选
const nc = reactive({ open: false, name: '', busy: false, copy: true })
const from = computed(() => (cards.value || []).find((c) => c.id === auth.course?.id && c.configured) ?? null)
async function create() {
  nc.busy = true
  try {
    const c = await api.post<CourseCreated>('/courses', { name: nc.name.trim(), copy_config_from: from.value && nc.copy ? from.value.id : null })
    await auth.load()
    auth.selectCourse(c.id)
    if (c.configured) toastOk('已创建')
    else toastInfo('已创建，保存导师设置后学生才能使用')
    Object.assign(nc, { open: false, name: '', copy: true })
    router.push(`/teach/courses/${c.id}`)
  } catch (e) { toastError(e) } finally { nc.busy = false }
}
</script>

<template>
  <div class="page">
    <PageBand light act-top>
      <template #title><h1>课程</h1></template>
      <template #sub>{{ cards ? `${live.length} 门课` : ' ' }}</template>
      <template #actions>
        <label v-if="(cards?.length || 0) > 8" class="search">
          <Icon name="search" :size="15" /><span class="sr-only">搜索课程</span>
          <input v-model="q" class="input" type="search" placeholder="搜索课程" data-test="course-search" />
        </label>
      </template>
    </PageBand>
    <div v-if="cards && live.length" class="kpis" data-test="course-counts">
      <StatTile tone="ink" icon="people" label="开放中" unit="门" :value="totals.open" :hint="totals.closed ? `${totals.closed} 门不开放` : '都已开放'" :index="0" />
      <StatTile icon="bubble" label="近 7 天有提问" unit="门" :value="totals.asked" :hint="totals.today ? `今天 ${totals.today} 门课有人来` : '今天还没有人来'" :index="1" />
      <StatTile :tone="totals.pending === 0 ? 'neutral' : 'ochre'" icon="question" label="待确认" unit="条" :value="totals.pending" :hint="totals.pending ? `${totals.pendingCourses} 门课` : '都已确认'" :index="2" />
    </div>
    <ToolbarItems area="trailing">
      <button class="btn btn-primary" type="button" :aria-expanded="nc.open" data-test="course-new" @click="nc.open = !nc.open"><Icon name="plus" :size="16" />新建课程</button>
    </ToolbarItems>
    <Transition name="drop-in">
      <form v-if="nc.open" class="surface panel nc" @submit.prevent="create">
        <div class="nc-row">
          <label class="field grow"><span>课程名</span><input v-model="nc.name" class="input" maxlength="60" placeholder="不填就按讲义起名" /></label>
          <button class="btn btn-tinted" type="submit" :disabled="nc.busy">新建</button>
          <button class="btn btn-plain" type="button" @click="nc.open = false">取消</button>
        </div>
        <label v-if="from" class="sw-row"><input v-model="nc.copy" type="checkbox" class="switch" role="switch" />沿用《{{ from.name }}》的导师设置</label>
      </form>
    </Transition>

    <div v-if="!cards" class="surface list"><div class="skel-rows panel"><span v-for="i in 3" :key="i" class="skel" /></div></div>
    <section v-else-if="!live.length && !shelved.length && !nc.open" class="surface panel" data-test="courses-empty">
      <EmptyState icon="book" title="还没有课程">
        <button class="btn btn-primary" type="button" @click="nc.open = true"><Icon name="plus" :size="16" />新建课程</button>
      </EmptyState>
    </section>
    <template v-else-if="!live.length && !shelved.length" />
    <p v-else-if="q && !groups.length && !shelvedShown.length" class="empty">没有找到“{{ q }}”</p>
    <template v-else>
      <section v-for="(g, gi) in groups" :key="g.key" class="grp">
        <h2 class="g-title">{{ g.title }}<span class="num">{{ g.rows.length }}</span></h2>
        <div class="surface tbl" role="table" :aria-label="`${g.title}的课程`">
          <div class="thead" role="row">
            <span role="columnheader">课程</span>
            <span role="columnheader" class="c-lec">讲义</span>
            <span role="columnheader">学生</span>
            <span role="columnheader" class="cnt">待确认</span>
            <span role="columnheader">近 7 天提问</span>
            <span role="columnheader" class="c-scope">开放给</span>
            <span role="columnheader" class="c-upd">最后更新</span>
          </div>
          <RouterLink v-for="(c, i) in g.rows" :key="c.id" :to="`/teach/courses/${c.id}`" class="trow rise" :style="stagger(gi * 4 + i)" role="row" data-test="course-card">
            <span class="c-main" role="cell">
              <span class="c-name">{{ c.name }}</span>
              <span class="c-line"><span class="c-dom">{{ c.domain || '学科待定' }}</span><span class="c-narrow"> · {{ c.lectures }} 份讲义</span><template v-if="!c.configured"> · <span class="unset">导师还没设置</span></template></span>
            </span>
            <span class="c-lec num" role="cell">{{ c.lectures }}</span>
            <span class="c-stu num" :class="{ dim: !c.students }" role="cell"><b>{{ c.students }}</b><span class="unit">人</span></span>
            <span class="c-pend cnt" role="cell">
              <span v-if="c.pending" class="slot sem-ochre num" data-test="course-pending">{{ c.pending }} 条</span>
              <span v-else class="slot zero num">0</span>
            </span>
            <span v-if="!c.active_7d" class="c-act" role="cell"><span class="dim">—</span></span>
            <span v-else class="c-act" role="cell" :title="`近 7 天每天来提问的学生数：${(c.active_week || []).join('、')}`">
              <svg class="spark" :width="SW" :height="SH" :viewBox="`0 0 ${SW} ${SH}`" aria-hidden="true">
                <path class="sp-area" :d="spark(c.active_week).area" />
                <path class="sp-line" :d="spark(c.active_week).line" />
                <circle class="sp-dot" :cx="spark(c.active_week).last[0]" :cy="spark(c.active_week).last[1]" r="2.5" />
              </svg>
              <span class="num"><b>{{ c.active_7d }}</b> 人</span>
            </span>
            <span class="c-scope" role="cell"><span class="pill" :class="{ muted: c.closed }" :title="pill(c)">{{ pill(c) }}</span></span>
            <span class="c-upd" role="cell" :title="c.updated_at">{{ fmtDay(c.updated_at) }}</span>
          </RouterLink>
        </div>
      </section>
      <section v-if="shelvedShown.length" class="grp">
        <button class="g-title fold" type="button" :aria-expanded="showArchived" data-test="course-archived-toggle" @click="showArchived = !showArchived">
          已归档<span class="num">{{ shelvedShown.length }}</span><Icon name="chevron-down" :size="13" class="chev" />
        </button>
        <Transition name="drop-in">
          <div v-if="showArchived" class="surface tbl off" role="table" aria-label="已归档的课程">
            <RouterLink v-for="c in shelvedShown" :key="c.id" :to="`/teach/courses/${c.id}`" class="trow" role="row" data-test="course-card">
              <span class="c-main" role="cell">
                <span class="c-name">{{ c.name }}</span>
                <span class="c-line">{{ line(c) }}</span>
              </span>
              <span class="c-lec num" role="cell">{{ c.lectures }}</span>
              <span class="c-stu num" role="cell"><b>{{ c.students }}</b><span class="unit">人</span></span>
              <span class="c-pend cnt" role="cell"><span class="slot zero num">—</span></span>
              <span class="c-act" role="cell"><span class="dim">—</span></span>
              <span class="c-scope" role="cell"><span class="pill muted">已归档</span></span>
              <span class="c-upd" role="cell">{{ fmtDay(c.updated_at) }}</span>
            </RouterLink>
          </div>
        </Transition>
      </section>
    </template>
  </div>
</template>

<style scoped>
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin: -4px 0 22px; }
.search { position: relative; display: inline-flex; align-items: center; width: min(260px, 100%); }
.search .ico { position: absolute; left: 12px; color: var(--text-muted); pointer-events: none; }
.search .input { padding-left: 34px; min-height: 36px; border-radius: var(--r-pill); }
.nc { display: grid; gap: 12px; margin-bottom: 20px; }
.nc-row { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.grow { flex: 1; min-width: 200px; max-width: 560px; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.grp { display: grid; gap: 8px; }
.grp + .grp { margin-top: 26px; }
.g-title { display: inline-flex; align-items: center; gap: 8px; margin: 0 4px; font-size: var(--fs-footnote); font-weight: 700; color: var(--text-muted); font-family: var(--font-sans); letter-spacing: 0; }
.g-title .num { font-weight: 600; color: var(--text-dim); }
.fold { width: fit-content; padding: 4px 8px; margin: 0 -4px; border: none; border-radius: 8px; background: none; cursor: pointer; }
.fold:hover { background: var(--fill); color: var(--text); }
.fold .chev { transition: transform 0.4s var(--spring); }
.fold[aria-expanded='true'] .chev { transform: rotate(180deg); }

/* 表：表头淡墨底，行用同一套列宽；列表变窄时按容器宽度收列 */
.tbl { container-type: inline-size; padding: 0 0 4px; overflow: hidden; }
.tbl { --cols: minmax(220px, 380px) 56px 76px 96px minmax(170px, 1fr) minmax(150px, 1.2fr) 88px; }
.thead, .trow { display: grid; grid-template-columns: var(--cols); align-items: center; gap: 16px; padding: 0 20px; }
.thead { min-height: 38px; color: var(--text-muted); font-size: var(--fs-footnote); font-weight: 600; border-bottom: 1px solid var(--border); }
.trow {
  position: relative; min-height: 66px; margin: 0 4px; padding: 10px 16px; border-radius: 14px; color: inherit; text-decoration: none !important;
  transition: background var(--dur-fast), transform 0.45s var(--spring-soft), box-shadow var(--dur) var(--ease);
}
.trow + .trow::before { content: ''; position: absolute; top: 0; left: 16px; right: 16px; border-top: 1px solid var(--divider); }
.thead + .trow { margin-top: 4px; }
@media (hover: hover) and (pointer: fine) {
  .trow:hover { background: var(--surface-raised); transform: translateY(-1px); box-shadow: var(--shadow-lift); z-index: 1; }
  .trow:hover::before, .trow:hover + .trow::before { opacity: 0; }
}
.trow:active { transform: scale(0.995); transition-duration: 0.1s; }
.off .trow { opacity: 0.62; }
.c-main { min-width: 0; display: grid; gap: 1px; }
.c-name { font-weight: 600; font-size: var(--fs-headline); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.c-line { font-size: var(--fs-subhead); color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.c-narrow { display: none; }
.unset { color: var(--ochre-text); font-weight: 600; }
.c-lec { color: var(--text-2); }
.c-stu b { color: var(--ink-text); font-size: var(--fs-headline); font-weight: 700; }
.unit { margin-left: 2px; font-size: var(--fs-footnote); color: var(--text-muted); }
.c-act { display: inline-flex; align-items: center; gap: 10px; white-space: nowrap; font-size: var(--fs-footnote); color: var(--text-muted); }
.c-act b { color: var(--ink-text); font-size: var(--fs-callout); font-weight: 700; }
.c-pend .slot { min-width: 52px; }
.dim { color: var(--text-dim); }
.dim b { color: var(--text-dim); }
.spark { flex-shrink: 0; overflow: visible; }
.sp-area { fill: var(--ink-soft); }
.sp-line { fill: none; stroke: var(--ink); stroke-width: 1.75; stroke-linejoin: round; stroke-linecap: round; }
.sp-dot { fill: var(--ink); }
.c-scope { min-width: 0; }
.pill { max-width: 100%; overflow: hidden; text-overflow: ellipsis; display: inline-block; line-height: 22px; vertical-align: middle; }
.c-upd { font-size: var(--fs-footnote); color: var(--text-muted); white-space: nowrap; }

@container (max-width: 900px) {
  .tbl { --cols: minmax(200px, 2fr) 56px 76px 96px 170px minmax(120px, 1.3fr); }
  .c-upd { display: none; }
}
@container (max-width: 800px) {
  .tbl { --cols: minmax(200px, 2fr) 76px 96px 170px minmax(120px, 1.3fr); }
  .c-lec { display: none; }
  .c-narrow { display: inline; }
}
@container (max-width: 720px) {
  .tbl { --cols: minmax(0, 1fr) 64px 88px 150px; }
  .c-scope { display: none; }
}
@container (max-width: 500px) {
  .thead { display: none; }
  .trow { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: 'main main' 'stu pend' 'act act'; gap: 6px 12px; }
  .c-main { grid-area: main; }
  .c-stu { grid-area: stu; }
  .c-pend { grid-area: pend; justify-self: end; }
  .c-act { grid-area: act; }
}
@media (prefers-reduced-motion: reduce) { .trow { transition: background var(--dur-fast); } .trow:hover { transform: none; } }
</style>
