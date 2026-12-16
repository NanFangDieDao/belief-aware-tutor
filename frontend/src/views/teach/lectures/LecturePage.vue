<script setup lang="ts">
// 讲义详情（DOC-07 3.0 第 5.4 节）：导入进度或质量摘要；标签视图“章节 / 知识点 / 待确认”。
// 章节可展开原文；知识点展开为说法、关系、误解、摘录；待确认里集中处理需要老师确认的条目。
// 工具栏末端：重新切分…、上传新版本…、停用讲义（停用可再启用，不算破坏性操作，但仍说明后果）、删除…（不能恢复，U9-06）。
// 调整切分（第 8 轮 N8-04）：章节行的“更多”菜单里改名、与下一节合并、拆开、略过或恢复；先在页面上排好，
// 底部操作条“应用”后一次生成新版本，没变的章节和已确认的说法沿用。目录、前言等已略过的部分淡显在原位置。
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessageBox } from 'element-plus'
import { useRoute, useRouter } from 'vue-router'
import ImportProgress from '@/components/ImportProgress.vue'
import ClaimReview from '@/components/ClaimReview.vue'
import ScopePicker from '@/components/teach/ScopePicker.vue'
import Icon from '@/components/Icon.vue'
import LectureBadge from '@/components/LectureBadge.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StatTile from '@/components/StatTile.vue'
import PageBand from '@/components/PageBand.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import TopicPanel from '@/components/TopicPanel.vue'
import { api, upload } from '@/api/client'
import type { CourseScopeOut, LectureDetail, LectureScope, LectureSummary, SectionOut, SectionRow, TopicOut, TopicRow, UploadOut } from '@/api/types'
import { useLectureImport } from '@/composables/useLectureImport'
import { transient } from '@/composables/usePoll'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'
import { openTo, scopeEmpty, scopeFresh, scopeLabel } from '@/utils/scope'

const route = useRoute()
const router = useRouter()
const auth = useAuth()
const lid = Number(route.params.lid)
const d = ref<LectureDetail | null>(null)
const tab = ref<'sections' | 'topics' | 'pending'>('sections')
const open = reactive<Record<string, boolean>>({})
const sectionText = reactive<Record<number, SectionOut>>({})
const topics = reactive<Record<number, TopicOut>>({})
const pendingRows = ref<TopicRow[] | null>(null)
const picker = ref<HTMLInputElement>()
const sending = ref<number | null>(null)
const { follow, states } = useLectureImport()
const ACTIVE = ['queued', 'parsing', 'building']

const shown = computed(() => d.value?.latest || d.value?.current || null)
const importing = computed(() => (shown.value && ACTIVE.includes(shown.value.status) ? shown.value : null))
const summary = computed(() => (d.value?.current?.summary || null) as LectureSummary | null)
const effective = computed(() => (summary.value ? summary.value.verified_exec + summary.value.verified_source + (summary.value.confirmed || 0) : null))
const pendingCount = computed(() => (summary.value ? summary.value.pending + summary.value.misconceptions_pending : null))
const builtTopics = computed(() => (d.value?.sections || []).filter((s) => s.topic))

async function load(quiet = false) {
  try {
    d.value = await api.get<LectureDetail>(`/lectures/${lid}`)
    if (importing.value && !states[importing.value.id]) follow(importing.value.id, async (type) => {
      await load()
      if (type === 'done') toastOk('导入完成')
    }, refreshSoon)
    if (tab.value === 'pending') loadPending()
  } catch (e) { if (!(quiet && transient(e))) toastError(e) }     // 定时刷新遇到服务重启不弹错（U11-02d）
}
onMounted(() => load())
// 导入中每整理完一节，章节行的状态与“知识点 N”跟着更新（W11-01）；连续几节完成时合并成一次刷新
let refreshTimer: ReturnType<typeof setTimeout> | undefined
function refreshSoon() {
  if (refreshTimer) return
  refreshTimer = setTimeout(() => { refreshTimer = undefined; load(true) }, 800)
}
onBeforeUnmount(() => clearTimeout(refreshTimer))

// 一键处理的意见打开时收起下面的待确认列表（R8-05），可以再展开
const reviewOpen = ref(false)
const showList = ref(false)

// 开放范围（N8-05）：新讲义默认不开放，导入完成后在页首直接选；已开放的显示一句“开放给…”，点开可改
const scopeOpen = ref(false)
const askScope = computed(() => !!d.value?.current && !importing.value && (scopeOpen.value || scopeFresh(d.value.scope)))
function onScope(r: LectureScope | CourseScopeOut) {
  const s = r as LectureScope                          // 讲义的开放范围（ScopePicker 传了 lecture-id）
  if (d.value) d.value.scope = s
  scopeOpen.value = false
  toastOk(s.mode === 'course' ? '已改为随课程' : scopeEmpty(s) ? '已设为不开放' : openTo(scopeLabel(s), '已开放给'))
}

async function loadPending() {
  pendingRows.value = await api.get<TopicRow[]>(`/courses/${auth.course?.id}/topics`, { lecture: lid, status: 'pending' }).catch((e) => { toastError(e); return [] })
  await Promise.all(pendingRows.value.map((t) => loadTopic(t.id)))
}
async function loadTopic(tid: number) {
  if (!topics[tid]) topics[tid] = await api.get<TopicOut>(`/topics/${tid}`)
}
async function toggleRow(r: { key: string; base: SectionRow | null }) {
  const k = `s${r.key}`
  open[k] = !open[k]
  const s = r.base
  if (open[k] && s && !sectionText[s.id]) sectionText[s.id] = await api.get<SectionOut>(`/sections/${s.id}`).catch((e) => { toastError(e); return undefined as never })
}
async function toggleTopic(tid: number) {
  const k = `t${tid}`
  open[k] = !open[k]
  if (open[k]) await loadTopic(tid).catch(toastError)
}
function onChanged(t: TopicOut) {
  topics[t.id] = t
  api.get<LectureDetail>(`/lectures/${lid}`).then((x) => { d.value = x }).catch(() => {})
}
async function onReviewed() {
  for (const k of Object.keys(topics)) delete topics[Number(k)]
  await load()
}
function setTab(t: typeof tab.value) {
  tab.value = t
  if (t === 'pending') loadPending()
}

async function retry(s: SectionRow) {
  try {
    await api.post(`/lecture-versions/${shown.value!.id}/sections/${s.n}/retry`)
    toastOk('正在重新整理')
    await load()
  } catch (e) { toastError(e) }
}
const marking = ref<string | null>(null)
async function markNormal(x: { section: string; n: number; sentence: string }) {
  const sec = x.section.split(' › ').pop()
  if (!(await confirmAction(`“${sec}”这一节会重新整理，已确认的条目需要重新确认。`, '标为正常内容？', '标为正常内容', '取消'))) return
  marking.value = x.sentence
  try {
    await api.post(`/lecture-versions/${shown.value!.id}/sections/${x.n}/injection-ok`, { sentence: x.sentence })
    toastOk('已标记')
    await load()
  } catch (e) { toastError(e) } finally { marking.value = null }
}
async function cancelImport() {
  const v = importing.value
  if (!v?.task) return
  // 取消会丢掉还没整理完的章节（progress-indicators.md：中止有代价时用提示框确认）
  if (!(await confirmAction('已整理的部分也会丢弃。', '取消这次导入？', '取消导入', '继续导入'))) return
  try { await api.post(`/tasks/${v.task.id}/cancel`); await load() } catch (e) { toastError(e) }
}
async function toggleLecture() {
  if (!d.value) return
  const disabling = d.value.status === 'active'
  if (disabling && !(await confirmAction('新的对话将不再使用这份讲义。', '停用这份讲义？', '停用讲义', '取消'))) return
  try {
    await api.patch(`/lectures/${lid}`, { status: disabling ? 'disabled' : 'active' })
    toastOk(disabling ? '已停用' : '已启用')
    await load()
  } catch (e) { toastError(e) }
}
// 删除讲义（U9-06）：不能恢复；学生的对话保留，对它的引用去掉
// 没有代码的课程不显示“代码验证”（U9-04）
const effHint = computed(() => {
  const x = summary.value
  if (!x) return ''
  const parts = [...(auth.course?.has_code !== false ? [`代码验证 ${x.verified_exec}`] : []), `讲义原文 ${x.verified_source}`,
    ...(x.confirmed ? [`你确认 ${x.confirmed}`] : [])]
  return parts.join(' · ')
})
async function removeLecture() {
  if (!d.value) return
  if (!(await confirmAction('删除后不能恢复，学生对话里对它的引用也会去掉。', `删除《${d.value.title}》？`, '删除讲义', '取消', true))) return
  try {
    await api.del(`/lectures/${lid}`)
    toastOk('已删除')
    router.push(`/teach/courses/${auth.course?.id}#lectures`)
  } catch (e) { toastError(e) }
}
async function onPick(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const form = new FormData()
  form.append('file', file)
  sending.value = 0
  try {
    await upload<UploadOut>(`/lectures/${lid}/versions`, form, (p) => { sending.value = p })
    await load()
  } catch (err) { toastError(err) } finally { sending.value = null }
}
const STEP: Record<string, string> = { queued: '排队中', parsing: '读取文件', building: '整理知识点' }
// 排队（U9-11）：新讲义写前面还有几份；大讲义轮转放回队尾时也写“排队中”，进度数字保留
const queued = computed(() => {
  const v = importing.value
  if (!v) return false
  const st = states[v.id]
  if (st && st.status !== 'queued') return false
  if (st && st.total > 0) return true                     // 事件流说放回了队尾
  return v.task?.status === 'queued'                      // 还没收到事件：按任务状态
})
const importStep = computed(() => {
  const v = importing.value!
  if (queued.value) return v.queue_ahead ? `排队中 · 前面还有 ${v.queue_ahead} 份` : '排队中'
  const st = states[v.id]
  if (st && st.status !== 'queued') return st.step
  return v.status === 'queued' && v.task?.status === 'running' ? STEP.parsing : STEP[v.status] || STEP.queued   // 还没收到事件
})
let queuePoll = 0
function pollQueue() {                                     // 排队时隔几秒刷新一次位置
  window.clearTimeout(queuePoll)
  if (queued.value) queuePoll = window.setTimeout(async () => { await load(true); pollQueue() }, 8000)
}
watch(queued, (q) => { if (q) pollQueue() }, { immediate: true })

// ---------------------------------------------------------------- 调整切分
type Op = { op: 'rename' | 'skip' | 'restore' | 'merge' | 'split'; n: number; title?: string; at?: number }
type Row = { key: string; title: string; kind: string; skip_reason: string | null; paras: string[] | null; base: SectionRow | null; edited: boolean }
const draft = ref<Row[] | null>(null)
const ops = ref<Op[]>([])
const applying = ref(false)
const menuFor = ref<string | null>(null)
const bodyCount = computed(() => (d.value?.sections || []).filter((s) => s.kind !== 'skipped').length)
const canAdjust = computed(() => !!d.value?.current && !d.value.is_sample && !importing.value && sending.value === null)
const rows = computed<Row[]>(() => draft.value || (d.value?.sections || []).map((s) => ({
  key: `s${s.id}`, title: s.title, kind: s.kind, skip_reason: s.skip_reason ?? null, paras: sectionText[s.id]?.paragraphs ?? null, base: s, edited: false,
})))
const closeMenu = (e: Event) => { if (!(e.target as HTMLElement).closest?.('.row-menu, .more')) menuFor.value = null }
const onEsc = (e: KeyboardEvent) => { if (e.key === 'Escape' && menuFor.value !== null) { menuFor.value = null; e.stopPropagation() } }
onMounted(() => { document.addEventListener('pointerdown', closeMenu); document.addEventListener('keydown', onEsc, true) })
onBeforeUnmount(() => { document.removeEventListener('pointerdown', closeMenu); document.removeEventListener('keydown', onEsc, true); window.clearTimeout(queuePoll) })

function toggleMenu(key: string) {
  menuFor.value = menuFor.value === key ? null : key
  if (menuFor.value !== null) nextTick(() => document.querySelector<HTMLElement>('.row-menu [role="menuitem"]')?.focus())
}
function stage(): Row[] {
  if (!draft.value) draft.value = rows.value.map((r) => ({ ...r, paras: r.paras ? [...r.paras] : null }))
  menuFor.value = null
  return draft.value
}
async function opRename(i: number) {
  menuFor.value = null
  try {
    const r = await ElMessageBox.prompt('', '改名', {
      inputValue: rows.value[i].title, confirmButtonText: '改名', cancelButtonText: '取消',
      inputValidator: (v: string) => (!!v.trim() && v.trim().length <= 120) || '标题为 1 至 120 个字',
    })
    const t = r.value.trim()
    if (t === rows.value[i].title) return
    const dr = stage()
    Object.assign(dr[i], { title: t, edited: true })
    ops.value.push({ op: 'rename', n: i + 1, title: t })
  } catch (e) { if (e !== 'cancel' && e !== 'close') toastError(e) }
}
function opSkip(i: number) {
  const dr = stage()
  Object.assign(dr[i], { kind: 'skipped', skip_reason: '手动略过', edited: true })
  ops.value.push({ op: 'skip', n: i + 1 })
}
function opRestore(i: number) {
  const dr = stage()
  Object.assign(dr[i], { kind: 'body', skip_reason: null, edited: true })
  ops.value.push({ op: 'restore', n: i + 1 })
}
function opMerge(i: number) {
  const dr = stage()
  const x = dr[i], y = dr[i + 1]
  const cont = y.title === `${x.title}（续）`
  x.paras = x.paras && y.paras ? [...x.paras, ...(cont ? [] : [y.title]), ...y.paras] : null
  Object.assign(x, { title: cont ? x.title : `${x.title}、${y.title}`, kind: 'body', skip_reason: null, edited: true })
  dr.splice(i + 1, 1)
  ops.value.push({ op: 'merge', n: i + 1 })
}
async function startSplit(i: number) {
  menuFor.value = null
  const r = rows.value[i]
  if (!r.paras && r.base) {
    sectionText[r.base.id] = sectionText[r.base.id] || await api.get<SectionOut>(`/sections/${r.base.id}`).catch((e) => { toastError(e); return undefined as never })
    if (draft.value) draft.value[i].paras = [...(sectionText[r.base.id]?.paragraphs || [])]
  }
  open[`p${r.key}`] = true
}
function opSplit(i: number, at: number) {
  const dr = stage()
  const x = dr[i]
  if (!x.paras) return
  dr.splice(i + 1, 0, { ...x, key: `${x.key}+${ops.value.length}`, title: `${x.title}（续）`, paras: x.paras.slice(at - 1), base: null, edited: true })
  x.paras = x.paras.slice(0, at - 1)
  x.edited = true
  open[`p${x.key}`] = false
  ops.value.push({ op: 'split', n: i + 1, at })
}
function discard() { draft.value = null; ops.value = [] }
async function applyLayout() {
  if (!d.value?.current || !ops.value.length) return
  applying.value = true
  try {
    await api.post(`/lecture-versions/${d.value.current.id}/layout`, { ops: ops.value })
    discard()
    toastOk('正在按新的切分整理')
    await load()
  } catch (e) { toastError(e) } finally { applying.value = false }
}
async function resplit() {
  if (!(await confirmAction('没变的章节和你确认过的说法都会保留。', '重新切分这份讲义？', '重新切分', '取消'))) return
  try {
    await api.post(`/lectures/${lid}/resplit`)
    discard()
    await load()
  } catch (e) { toastError(e) }
}
const SKIP_LABEL = (r: string | null) => (r === '手动略过' ? '已略过' : `已略过 · ${r || ''}`)
const reasons = computed(() => Object.entries(summary.value?.pending_reasons || {}).sort((a, b) => b[1] - a[1]))
</script>

<template>
  <div v-if="d" class="page">
    <PageBand light class="lp-band">
      <template #title><div class="head">
        <LectureBadge :id="d.id" :type="shown?.file_type" :size="52" />
        <div>
          <span class="eyebrow">
            <template v-if="d.current || shown">第 {{ (d.current || shown)!.version_no }} 版 · {{ (d.current || shown)!.file_name }}</template>
            <template v-if="d.is_sample && !(d.current || shown)?.file_name?.includes('示例')"> · 示例</template><template v-if="d.status === 'disabled'"> · 已停用</template>
          </span>
          <h1>{{ d.title }}</h1>
          <button v-if="d.current && !scopeFresh(d.scope) && !scopeOpen" class="scope-line" type="button" data-test="scope-line" @click="scopeOpen = true">
            <Icon name="people" :size="14" />{{ d.scope.mode === 'course' ? `开放给：${scopeLabel(d.scope)}` : scopeEmpty(d.scope) ? '不开放' : openTo(scopeLabel(d.scope)) }}<Icon name="pencil" :size="12" class="ed" />
          </button>
        </div>
      </div></template>
    </PageBand>
    <ToolbarItems area="trailing">
        <a v-if="d.current && !d.is_sample" class="btn btn-ghost" :href="api.url(`/lecture-versions/${d.current.id}/file`)"><Icon name="download" :size="16" />下载原件</a>
        <button v-if="!d.is_sample && d.current" class="btn btn-ghost" type="button" data-test="resplit" :disabled="!canAdjust || !!draft" @click="resplit">重新切分…</button>
        <button v-if="!d.is_sample" class="btn btn-ghost" type="button" :disabled="!!importing || sending !== null" @click="picker?.click()">上传新版本…</button>
        <button class="btn btn-ghost" type="button" @click="toggleLecture">{{ d.status === 'active' ? '停用讲义' : '启用讲义' }}</button>
        <button v-if="!d.is_sample" class="btn btn-ghost btn-danger" type="button" data-test="lecture-delete" :disabled="!!importing" @click="removeLecture">删除…</button>
      </ToolbarItems>
    <input ref="picker" class="sr-only" type="file" accept=".pdf,.docx,.pptx,.md,.markdown,.txt" tabindex="-1" aria-hidden="true" @change="onPick">

    <Transition name="drop-in">
      <section v-if="askScope" class="surface panel scope-panel" :class="{ fresh: scopeFresh(d.scope) }" data-test="scope-panel">
        <h2>{{ scopeFresh(d.scope) ? '开放给哪些学生？' : '开放给' }}</h2>
        <ScopePicker :lecture-id="d.id" :course-id="auth.course?.id" :scope="d.scope" :cancel="!scopeFresh(d.scope)" @saved="onScope" @cancel="scopeOpen = false" />
      </section>
    </Transition>
    <section v-if="sending !== null || importing" class="surface panel prog rise">
      <div class="panel-head"><h2>{{ sending !== null ? '正在上传' : `正在导入第 ${importing!.version_no} 版` }}</h2>
        <button v-if="importing?.task" class="btn btn-plain btn-sm" type="button" @click="cancelImport">取消导入</button></div>
      <ImportProgress v-if="sending !== null" :done="Math.round(sending * 100)" :total="100" step="正在上传文件" />
      <ImportProgress v-else :done="states[importing!.id]?.done || importing!.task?.done || 0"
                      :total="states[importing!.id]?.total || (importing!.status === 'building' ? importing!.task?.total : 0) || 0" :step="importStep"
                      :offline="states[importing!.id]?.offline" :idle="states[importing!.id]?.status === 'queued'" data-test="import-progress" />
      <p class="dim note">可以先离开这个页面</p>
    </section>
    <section v-else-if="d.latest && ['failed', 'cancelled'].includes(d.latest.status)" class="surface panel fail rise">
      <h2>第 {{ d.latest.version_no }} 版{{ d.latest.status === 'cancelled' ? '的导入已取消' : '没有导入成功' }}</h2>
      <p>{{ d.latest.error || '导入中断' }}</p>
      <p v-if="d.current" class="dim">辅导仍在使用第 {{ d.current.version_no }} 版</p>
    </section>

    <div v-if="summary" class="grid grid-4 tiles">
      <StatTile label="知识点" :value="summary.topics" :hint="`来自 ${summary.sections} 节${summary.coverage != null ? ` · 原文覆盖 ${Math.round(summary.coverage * 100)}%` : ''}`" icon="book" tone="ink" :index="0" />
      <StatTile label="已生效条目" :value="effective" :hint="effHint" icon="check" tone="pine" :index="1" />
      <StatTile label="待确认" :value="pendingCount" :icon="pendingCount ? 'question' : 'check'" :tone="pendingCount ? 'ochre' : 'neutral'" :hint="pendingCount ? '' : '都已处理'" :index="2" />
      <StatTile label="讲义片段" :value="summary.chunks" icon="page" tone="ink" :index="3" />
    </div>

    <section v-if="summary?.injections?.length" class="surface panel inj rise" data-test="injections">
      <h2><Icon name="alert" :size="16" /> {{ summary.injections.length }} 句可疑内容已忽略</h2>
      <ul>
        <li v-for="(x, i) in summary.injections" :key="i" class="inj-row">
          <span><span class="dim">{{ x.section }}</span>　“{{ x.sentence }}”</span>
          <button v-if="!d.is_sample" class="btn btn-plain btn-sm" type="button" data-test="injection-ok"
                  :disabled="!!importing || marking !== null" @click="markNormal(x)">{{ marking === x.sentence ? '正在提交…' : '不是指令' }}</button>
        </li>
      </ul>
    </section>

    <section v-if="d.sections.length" class="surface panel tabview tabview-body">
      <div class="tabview-tabs">
        <SegmentedControl :model-value="tab" tabs label="讲义内容" :options="[{ value: 'sections', label: `章节 ${bodyCount}` }, { value: 'topics', label: `知识点 ${builtTopics.length}` }, { value: 'pending', label: `待确认 ${pendingCount ?? ''}` }]"
                          @update:model-value="setTab" />
      </div>

      <div v-if="tab === 'sections'">
        <ul class="grouped">
          <li v-for="(r, i) in rows" :key="r.key" class="rise" :class="{ skipped: r.kind === 'skipped', edited: r.edited }" :style="stagger(i % 12)" data-test="section-row">
            <div class="srow">
              <button class="disc" type="button" :aria-expanded="!!open[`s${r.key}`]"
                      @click="toggleRow(r)">
                <Icon name="chevron" :size="14" class="caret" :class="{ on: open[`s${r.key}`] }" />
                <span class="num n">{{ r.kind === 'skipped' ? '' : rows.slice(0, i + 1).filter((x) => x.kind !== 'skipped').length }}</span>
                <span class="st-title">{{ r.title }}</span>
              </button>
              <template v-if="r.kind === 'skipped'"><span class="pill">{{ SKIP_LABEL(r.skip_reason) }}</span></template>
              <template v-else-if="r.edited"><span class="pill tint">待应用</span></template>
              <template v-else-if="r.base">
                <span class="dim loc">{{ r.base.loc_from }}<template v-if="r.base.loc_to && r.base.loc_to !== r.base.loc_from"> – {{ r.base.loc_to }}</template></span>
                <span v-if="r.base.status === 'failed'" class="pill bad">没有整理成功</span>
                <span v-else-if="r.base.status === 'pending'" class="pill">等待整理</span>
                <span v-else-if="!r.base.topic" class="pill">没有可核对的内容</span>
                <template v-else>
                  <span v-if="r.base.pending" class="sem-pill sem-ochre" data-test="section-pending"><i class="pdot" aria-hidden="true" />{{ r.base.pending }} 条待确认</span>
                  <span class="sbar" aria-hidden="true"><i :style="{ width: `${(100 * r.base.effective) / Math.max(1, r.base.effective + r.base.pending)}%` }" /></span>
                  <span class="eff" data-test="section-done">{{ r.base.effective }} 条生效</span>
                </template>
              </template>
              <span v-if="canAdjust" class="menu-wrap">
                <button class="more" type="button" :aria-label="`${r.title}：调整`" aria-haspopup="menu" :aria-expanded="menuFor === r.key" data-test="section-more"
                        @click="toggleMenu(r.key)"><Icon name="ellipsis" :size="18" /></button>
                <Transition name="menu">
                  <div v-if="menuFor === r.key" class="row-menu glass solid" role="menu">
                    <button type="button" role="menuitem" @click="opRename(i)"><Icon name="pencil" :size="15" />改名…</button>
                    <button v-if="i + 1 < rows.length" type="button" role="menuitem" data-test="op-merge" @click="opMerge(i)"><Icon name="merge" :size="15" />与下一节合并</button>
                    <button v-if="r.kind !== 'skipped' && (r.base || (r.paras && r.paras.length > 1))" type="button" role="menuitem" data-test="op-split" @click="startSplit(i)"><Icon name="split" :size="15" />拆开…</button>
                    <button v-if="r.kind !== 'skipped'" type="button" role="menuitem" data-test="op-skip" @click="opSkip(i)"><Icon name="eye-off" :size="15" />略过</button>
                    <button v-else type="button" role="menuitem" data-test="op-restore" @click="opRestore(i)"><Icon name="restore" :size="15" />恢复为章节</button>
                  </div>
                </Transition>
              </span>
            </div>
            <p v-if="r.base && !r.edited && r.base.status === 'failed'" class="why">{{ r.base.error }} <button class="btn btn-plain btn-sm" type="button" @click="retry(r.base)">重新整理</button></p>
            <div v-if="open[`p${r.key}`] && r.paras" class="src cut" data-test="split-picker">
              <template v-for="(para, k) in r.paras" :key="k">
                <button v-if="k > 0" class="cut-at" type="button" data-test="cut-at" @click="opSplit(i, k + 1)"><Icon name="split" :size="13" />从这里拆开</button>
                <p class="para">{{ para }}</p>
              </template>
            </div>
            <div v-else-if="open[`s${r.key}`] && r.base && sectionText[r.base.id] && !r.edited" class="src">{{ sectionText[r.base.id].text }}</div>
            <div v-else-if="open[`s${r.key}`] && r.paras" class="src">{{ r.paras.join('\n\n') }}</div>
          </li>
        </ul>
        <Transition name="bar">
          <div v-if="draft && ops.length" class="adjust-bar glass" role="region" aria-label="切分调整" data-test="adjust-bar">
            <span><b class="num">{{ ops.length }}</b> 处调整</span>
            <span class="sp" />
            <button class="btn btn-plain" type="button" :disabled="applying" @click="discard">放弃</button>
            <button class="btn btn-primary" type="button" data-test="apply-layout" :disabled="applying" @click="applyLayout">{{ applying ? '正在提交…' : '应用' }}</button>
          </div>
        </Transition>
      </div>

      <ul v-else-if="tab === 'topics'" class="grouped">
        <li v-for="(s, i) in builtTopics" :key="s.topic!.id" class="rise" :style="stagger(i % 12)">
          <div class="srow">
            <button class="disc" type="button" :aria-expanded="!!open[`t${s.topic!.id}`]" @click="toggleTopic(s.topic!.id)">
              <Icon name="chevron" :size="14" class="caret" :class="{ on: open[`t${s.topic!.id}`] }" />
              <span class="st-title">{{ s.topic!.name }}</span>
            </button>
            <span class="dim loc">第 {{ s.n }} 节</span>
            <span v-if="s.effective < s.claims" class="pill tint">{{ s.claims - s.effective }} 条待确认</span>
            <span class="dim eff">{{ s.effective }}/{{ s.claims }} 生效</span>
          </div>
          <TopicPanel v-if="open[`t${s.topic!.id}`] && topics[s.topic!.id]" class="tp-in" :topic="topics[s.topic!.id]" @changed="onChanged" />
        </li>
      </ul>

      <div v-else>
        <ClaimReview v-if="d.current && !d.is_sample" :version-id="d.current.id" :pending="(summary?.pending || 0) + (summary?.misconceptions_pending || 0)"
                     @changed="onReviewed" @open="reviewOpen = $event" />
        <button v-if="reviewOpen" class="list-toggle" type="button" :aria-expanded="showList" @click="showList = !showList">
          {{ showList ? '收起待确认列表' : `待确认列表（${pendingRows?.length ?? 0} 个知识点）` }}
        </button>
        <template v-if="!reviewOpen || showList">
        <div v-if="reasons.length" class="reasons">
          <span class="label">待确认的原因</span>
          <span v-for="[r, n] in reasons" :key="r" class="reason">{{ r }} <b class="num">{{ n }}</b></span>
        </div>
        <div v-if="pendingRows === null" class="skel-rows"><span v-for="i in 3" :key="i" class="skel" /></div>
        <p v-else-if="!pendingRows.length" class="empty">没有待确认的条目</p>
        <ul v-else class="grouped">
          <li v-for="t in pendingRows" :key="t.id">
            <h3 class="ptitle">{{ t.name }} <span class="dim">第 {{ t.section.n }} 节</span></h3>
            <TopicPanel v-if="topics[t.id]" :topic="topics[t.id]" pending-only @changed="onChanged" />
          </li>
        </ul>
        </template>
      </div>
    </section>
    <p v-else-if="!importing" class="empty">还没有内容</p>
    <p v-if="d.versions.length > 1" class="dim versions">版本：<template v-for="(v, i) in d.versions" :key="v.id">{{ i ? '，' : '' }}第 {{ v.version_no }} 版（{{ fmtTime(v.created_at) }}{{ v.id === d.current?.id ? '，使用中' : '' }}）</template></p>
  </div>
  <div v-else class="page"><div class="skel-rows"><span v-for="i in 4" :key="i" class="skel" /></div></div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 14px; }
.scope-line { display: inline-flex; align-items: center; gap: 6px; margin-top: 4px; padding: 2px 8px 2px 6px; border: none; border-radius: var(--r-pill); background: transparent; color: var(--text-muted); font: inherit; font-size: var(--fs-footnote); cursor: pointer; transition: background 0.15s var(--ease), color 0.15s var(--ease); }
.scope-line .ed { opacity: 0; transition: opacity 0.15s var(--ease); }
.scope-line:hover, .scope-line:focus-visible { background: var(--fill); color: var(--text); }
.scope-line:hover .ed, .scope-line:focus-visible .ed { opacity: 1; }
.scope-panel { margin-bottom: 20px; }
.scope-panel h2 { margin-bottom: 12px; }
.scope-panel.fresh { border-color: color-mix(in srgb, var(--tint) 35%, transparent); box-shadow: 0 0 0 4px color-mix(in srgb, var(--tint) 8%, transparent); }
.drop-in-enter-active { transition: opacity 0.22s var(--ease), transform 0.5s var(--spring-soft); }
.drop-in-leave-active { transition: opacity 0.15s var(--ease), transform 0.15s var(--ease-in); }
.drop-in-enter-from { opacity: 0; transform: translateY(-10px) scale(0.985); }
.drop-in-leave-to { opacity: 0; transform: translateY(-6px); }
.prog { margin-bottom: 20px; display: grid; gap: 10px; }
.prog .panel-head { margin-bottom: 0; }
.note { margin: 0; }
.fail, .inj { margin-bottom: 20px; }
.inj h2 { display: flex; gap: 8px; align-items: center; color: var(--pressure, var(--drift-soft)); font-size: 16px; }
.inj p { margin: 6px 0 8px; }
.inj ul { margin: 0; padding-left: 18px; display: grid; gap: 4px; font-size: 14px; }
.inj-row { display: list-item; }
.inj-row > span { margin-right: 10px; }
.inj-row .btn { vertical-align: baseline; }
.fail h2 { color: var(--drift-soft); }
.fail p { margin: 6px 0 0; }
.tiles { margin-bottom: 36px; }
.srow { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.disc { display: flex; align-items: center; gap: 10px; flex: 1; min-width: 200px; padding: 4px 0; border: none; background: none; font: inherit; color: inherit; text-align: left; cursor: pointer; }
.caret { color: var(--text-dim); transition: transform 0.35s var(--spring); flex-shrink: 0; }
.caret.on { transform: rotate(90deg); }
.n { width: 24px; height: 24px; flex-shrink: 0; display: grid; place-items: center; border-radius: 50%; background: var(--ink); color: var(--ink-on); font-size: var(--fs-footnote); font-weight: 700; }
.st-title { font-weight: 600; min-width: 0; }
.loc { flex-shrink: 0; }
.pill { flex-shrink: 0; height: 22px; padding: 0 8px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); background: var(--fill); }
.eff { flex-shrink: 0; white-space: nowrap; color: var(--pine-text); font-size: var(--fs-footnote); font-weight: 600; }
.sbar { width: 96px; height: 8px; flex-shrink: 0; border-radius: 4px; background: var(--ochre); overflow: hidden; }
.sbar > i { display: block; height: 100%; border-radius: inherit; background: var(--pine); }
.pdot { width: 7px; height: 7px; border-radius: 50%; background: var(--ochre); }
.lp-band :deep(.b-title) { align-items: center; }
.lp-band .eyebrow { color: var(--text-muted); }
.pill.bad { color: var(--drift-soft); background: color-mix(in srgb, var(--drift-soft) 12%, transparent); }
.why { margin: 6px 0 0 36px; font-size: var(--fs-footnote); color: var(--drift-soft); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.src { margin: 10px 0 4px 36px; padding: 14px 16px; border-radius: var(--r-card); background: var(--surface-2); white-space: pre-wrap; line-height: 1.7; font-size: var(--fs-subhead); max-height: 420px; overflow: auto; }
.tp-in { margin: 12px 0 4px 24px; }
.list-toggle { justify-self: start; margin: 0 0 12px; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); cursor: pointer; }
.list-toggle:hover { color: var(--tint); }
.reasons { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 12px; }
.reason { height: 26px; padding: 0 10px; display: inline-flex; gap: 6px; align-items: center; border-radius: var(--r-pill); background: var(--fill); font-size: var(--fs-footnote); }
.ptitle { margin: 6px 0 10px; font-size: var(--fs-headline); }
.versions { margin-top: 16px; }
li.skipped .st-title { font-weight: 500; color: var(--text-muted); }
li.skipped .n { visibility: hidden; }
.pill.tint { color: var(--tint); background: color-mix(in srgb, var(--tint) 12%, transparent); }
.menu-wrap { position: relative; flex-shrink: 0; }
.more { width: 32px; height: 32px; display: grid; place-items: center; border: none; border-radius: 9px; background: transparent; color: var(--text-dim); cursor: pointer; }
.more:hover, .more[aria-expanded='true'] { background: var(--fill); color: var(--text); }
.row-menu { position: absolute; right: 0; top: calc(100% + 4px); z-index: 6; display: grid; min-width: 168px; padding: 5px; border-radius: 14px; }
.row-menu button { display: flex; align-items: center; gap: 8px; min-height: 34px; padding: 0 10px; border: none; border-radius: 9px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-subhead); cursor: pointer; text-align: left; }
.row-menu button:hover, .row-menu button:focus-visible { background: var(--tint); color: var(--on-tint); outline: none; }
.menu-enter-active { transition: transform 0.4s var(--spring-soft); transform-origin: top right; }
.menu-leave-active { transition: opacity 0.14s var(--ease), transform 0.14s var(--ease-in); transform-origin: top right; }
.menu-enter-from { transform: scale(0.85); }
.menu-leave-to { opacity: 0; transform: scale(0.95); }
.cut { white-space: normal; display: grid; gap: 2px; }
.cut .para { margin: 0; white-space: pre-wrap; }
.cut-at { justify-self: start; display: inline-flex; align-items: center; gap: 6px; height: 26px; margin: 4px 0; padding: 0 10px; border: 1px dashed var(--line-strong, var(--line)); border-radius: var(--r-pill); background: transparent; color: var(--text-dim); font: inherit; font-size: var(--fs-footnote); cursor: pointer; opacity: 0.55; transition: opacity 0.2s var(--ease), color 0.2s var(--ease), border-color 0.2s var(--ease); }
.cut-at:hover, .cut-at:focus-visible { opacity: 1; color: var(--vermilion, var(--drift-soft)); border-color: currentColor; outline: none; }
.adjust-bar { position: sticky; bottom: 16px; z-index: 5; margin-top: 16px; display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 18px; border-radius: 16px; }
.adjust-bar .sp { flex: 1; }
.bar-enter-active { transition: opacity 0.2s var(--ease), transform 0.45s var(--spring-soft); }
.bar-leave-active { transition: opacity 0.15s var(--ease), transform 0.15s var(--ease-in); }
.bar-enter-from, .bar-leave-to { opacity: 0; transform: translateY(12px); }
@media (prefers-reduced-motion: reduce) { .bar-enter-active, .bar-leave-active, .menu-enter-active, .menu-leave-active { transition: opacity 0.15s linear; } .bar-enter-from, .bar-leave-to, .menu-enter-from, .menu-leave-to { transform: none; } }
@media (max-width: 720px) { .loc, .sbar { display: none; } .why, .src, .tp-in { margin-left: 0; } }
</style>
