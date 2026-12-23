<script setup lang="ts">
// 课程详情的“讲义”标签（DOC-07 5.20 第 5.4 节；第 12 轮 U12-01）：讲义列表。主操作“上传讲义…”在工具栏末端；
// 还没有讲义时才显示大块拖放区，有讲义后把文件拖进窗口任意位置，整页出现“松开即上传”的提示（drag-and-drop.md）。
// 上传完成即进入该讲义的导入进度视图（DOC-04 6.2）。开放范围只在课程上设（第 17 轮 U17-01）；每行末尾的开关决定这门课用不用这份讲义。
// 行首的把手拖动（或聚焦后按上下方向键）调整讲义的先后，学生的学习进度按这个顺序（R17-01）；拖动时其余各行让位，示例讲义也能排到前面（R18-01）。
// 行右侧只有一个主数字（知识点），已生效写在下面一行小字；待确认的数目写在右边“条目确认”一栏（第 14 轮：颜色退回 3.0，只用墨蓝与中性）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import ImportProgress from '@/components/ImportProgress.vue'
import Icon from '@/components/Icon.vue'
import LectureBadge from '@/components/LectureBadge.vue'
import { api, ApiError, upload } from '@/api/client'
import type { LectureOut, LectureSummary, Overview, UploadOut } from '@/api/types'
import { useLectureImport } from '@/composables/useLectureImport'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { stagger, useCountUp } from '@/composables/useMotion'
import { useInView } from '@/composables/useChart'
import { useAuth } from '@/stores/auth'
import { chooseAction, fmtTime, toastError, toastOk } from '@/ui'

const ACCEPT = '.pdf,.docx,.pptx,.md,.markdown,.txt'
const MAX = 30 * 1024 * 1024
const auth = useAuth()
const router = useRouter()
const at = (lid: number) => `/teach/courses/${auth.course?.id}/lectures/${lid}`
const items = ref<LectureOut[] | null>(null)
const over = ref(false)
const sending = ref<{ name: string; p: number } | null>(null)
const picker = ref<HTMLInputElement>()
const { follow, states } = useLectureImport()
const ACTIVE = ['queued', 'parsing', 'building']
const emit = defineEmits<{ changed: [LectureOut[]] }>()
// 讲义列表变了（加载、启停、排序）就告诉课程页，页首的条目数跟着变（R17-02）
watch(items, (v) => { if (v) emit('changed', v) }, { deep: true })

async function load() {
  try {
    items.value = await api.get<LectureOut[]>(`/courses/${auth.course?.id}/lectures`)
    for (const l of items.value) {
      const v = l.latest || l.current
      if (v && ACTIVE.includes(v.status) && !states[v.id]) follow(v.id, () => load())
    }
  } catch (e) { toastError(e) }
}
onMounted(load)
// 右栏“近 7 天”：要老师看一眼的几件事（未覆盖的提问 · 改写过的回答 · 参与的学生），点进去是对应的列表
const week = ref<Overview['total'] | null>(null)
onMounted(async () => {
  const iso = (d: Date) => new Date(d.getTime() + 8 * 3600e3).toISOString().slice(0, 10)
  const to = new Date()
  try { week.value = (await api.get<Overview>(`/courses/${auth.course?.id}/insights/overview`, { from: iso(new Date(to.getTime() - 6 * 86400e3)), to: iso(to) })).total } catch { week.value = null }
})

// 正式版不再提供“启用示例讲义”（第 16 轮 R16-15）；以前启用过的示例讲义照常列出

// 课程还没有保存导师设置（也就没有选模型）时先不收讲义，免得导入到一半停住（R16-07）
const ready = computed(() => auth.course?.configured !== false)
async function send(file: File | undefined, force = false) {
  if (!file || sending.value || !ready.value) return
  const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
  // 先在本地挡住明显不合要求的文件，省一次上传（feedback.md：在出错的地方立即说明怎么改）
  if (!ACCEPT.split(',').includes(ext)) return toastError(new ApiError(415, { code: 'E_FILE_TYPE', message: '只支持 PDF、Word、PPT、Markdown 和文本文件' }))
  if (file.size > MAX) return toastError(new ApiError(413, { code: 'E_FILE_TOO_LARGE', message: '文件超过 30 MB' }))
  const form = new FormData()
  form.append('file', file)
  if (force) form.append('force', 'true')
  sending.value = { name: file.name, p: 0 }
  let dup: ApiError | null = null
  try {
    const r = await upload<UploadOut>(`/courses/${auth.course?.id}/lectures`, form, (p) => { if (sending.value) sending.value.p = p })
    router.push(at(r.lecture_id))
  } catch (e) {
    if (e instanceof ApiError && e.code === 'E_LECTURE_DUPLICATE') dup = e
    else toastError(e)
  } finally { sending.value = null }
  if (dup) await onDuplicate(file, dup)
}
// 同名或同内容的讲义已在本课程（U4-12）：问是作为那份讲义的新版本，还是另建一份
async function onDuplicate(file: File, e: ApiError) {
  const lid = Number(e.detail.lecture_id)
  const a = await chooseAction(`要把这个文件作为《${e.detail.title}》的新版本上传吗？`,
    '已有这份讲义', '作为新版本上传', '另建一份讲义')
  if (a === 'alt') return send(file, true)
  if (a !== 'ok') return
  const form = new FormData()
  form.append('file', file)
  sending.value = { name: file.name, p: 0 }
  try {
    await upload<UploadOut>(`/lectures/${lid}/versions`, form, (p) => { if (sending.value) sending.value.p = p })
    router.push(at(lid))
  } catch (err) { toastError(err) } finally { sending.value = null }
}
function onDrop(e: DragEvent) {
  over.value = false
  send(e.dataTransfer?.files?.[0])
}
// 整页拖放：只认带文件的拖动；离开窗口或松开时收起
let depth = 0
const hasFiles = (e: DragEvent) => !!e.dataTransfer?.types?.includes('Files')
function winEnter(e: DragEvent) { if (!hasFiles(e) || !items.value?.length || !ready.value) return; e.preventDefault(); depth++; over.value = true }
function winOver(e: DragEvent) { if (hasFiles(e) && over.value) e.preventDefault() }
function winLeave(e: DragEvent) { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) over.value = false }
function winDrop(e: DragEvent) { if (!over.value) return; e.preventDefault(); depth = 0; onDrop(e) }
onMounted(() => {
  window.addEventListener('dragenter', winEnter); window.addEventListener('dragover', winOver)
  window.addEventListener('dragleave', winLeave); window.addEventListener('drop', winDrop)
})
onBeforeUnmount(() => {
  window.removeEventListener('dragenter', winEnter); window.removeEventListener('dragover', winOver)
  window.removeEventListener('dragleave', winLeave); window.removeEventListener('drop', winDrop)
})
function onPick(e: Event) {
  const input = e.target as HTMLInputElement
  send(input.files?.[0])
  input.value = ''
}
const choose = () => picker.value?.click()

const summ = (l: LectureOut) => (l.current?.summary || null) as LectureSummary | null
const effective = (s: LectureSummary) => s.verified_exec + s.verified_source + (s.confirmed || 0)
const inflight = (l: LectureOut) => { const v = l.latest || l.current; return v && ACTIVE.includes(v.status) ? v : null }
const failedLatest = (l: LectureOut) => (l.latest && ['failed', 'cancelled'].includes(l.latest.status) ? l.latest : null)
const pending = (s: LectureSummary) => s.pending + s.misconceptions_pending
// 条目确认进度：已生效 /（已生效 + 待确认），墨蓝填充，余下是浅灰轨道
const ratio = (s: LectureSummary) => { const e = effective(s), p = pending(s); return e + p ? Math.round((100 * e) / (e + p)) : 100 }
const sorted = computed(() => items.value || [])
// 整门课的条目确认情况（停用的讲义不算）
const live = computed(() => sorted.value.filter((l) => l.status !== 'disabled' && summ(l)))
const totals = computed(() => {
  let eff = 0, pend = 0
  for (const l of live.value) { eff += effective(summ(l)!); pend += pending(summ(l)!) }
  const all = eff + pend
  return { eff, pend, all, pct: all ? Math.round((100 * eff) / all) : 0 }
})
// 环形图（第 15 轮 R15-06）：进入视口时已生效一段从 12 点方向扫开，数字跟着数上来；悬停一段或图例，另一段变淡
const donutBox = ref<HTMLElement>()
const donutIn = useInView(donutBox)
const hotSeg = ref<'eff' | 'pend' | null>(null)
const pctShown = useCountUp(computed(() => (donutIn.value ? totals.value.pct : 0)), 900)
const todo = computed(() => live.value.filter((l) => pending(summ(l)!) > 0).sort((a, b) => pending(summ(b)!) - pending(summ(a)!)))
// 行末开关：这门课用不用这份讲义（停用可再启用，开关直接生效；讲义页里的“停用讲义”是同一件事）
// 调整先后（R17-01；第 18 轮 R18-01 改为跟手拖动）：按住行首把手上下拖，这一行 1:1 跟着指针走，
// 其余各行平滑让出位置；松手后落到让出的空位再保存，失败时回到原来的顺序。Esc 或系统打断时回到原位。
// 示例讲义和自建讲义一样可以排到任何位置。把手聚焦后按上下方向键也能调整。
type Drag = { id: number; pid: number; from: number; to: number; y0: number; dy: number; tops: number[]; hs: number[]; gap: number; live: boolean; settling: boolean }
const drag = ref<Drag | null>(null)
const rowEls = new Map<number, HTMLElement>()
const rowRef = (id: number) => (el: unknown) => { if (el) rowEls.set(id, el as HTMLElement); else rowEls.delete(id) }
const REDUCE = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
let before: number[] = []
const ids = () => (items.value || []).map((x) => x.id)
function move(from: number, to: number) {
  const list = items.value
  if (!list || from === to || to < 0 || to >= list.length) return false
  const [x] = list.splice(from, 1)
  list.splice(to, 0, x)
  return true
}
async function saveOrder() {
  const now = ids()
  if (now.join() === before.join()) return
  try {
    items.value = await api.put<LectureOut[]>(`/courses/${auth.course?.id}/lectures/order`, { ids: now })
  } catch (e) {
    const at = new Map((items.value || []).map((x) => [x.id, x]))
    items.value = before.map((id) => at.get(id)!).filter(Boolean)
    toastError(e)
  }
}
function gripDown(e: PointerEvent, i: number, l: LectureOut) {
  if (e.button !== 0 || drag.value) return
  const rects = sorted.value.map((x) => rowEls.get(x.id)?.getBoundingClientRect())
  if (rects.some((r) => !r)) return
  const rs = rects as DOMRect[]
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
  drag.value = { id: l.id, pid: e.pointerId, from: i, to: i, y0: e.clientY, dy: 0, tops: rs.map((r) => r.top), hs: rs.map((r) => r.height),
                 gap: rs.length > 1 ? Math.max(0, rs[1].top - rs[0].bottom) : 0, live: false, settling: false }
}
function gripMove(e: PointerEvent) {
  const d = drag.value
  if (!d || d.settling || e.pointerId !== d.pid) return
  let dy = e.clientY - d.y0
  if (!d.live) {
    if (Math.abs(dy) < 4) return                                       // 4px 以内算点按，不算拖动
    d.live = true
    before = ids()
  }
  e.preventDefault()
  const n = d.tops.length
  const min = d.tops[0] - d.tops[d.from], max = d.tops[n - 1] + d.hs[n - 1] - d.hs[d.from] - d.tops[d.from]
  if (dy < min) dy = min + (dy - min) * 0.3                             // 拖出列表时变沉，不硬停
  else if (dy > max) dy = max + (dy - max) * 0.3
  d.dy = dy
  // 被拖一行的上沿越过上面某行的中线、或下沿越过下面某行的中线，那一行就让位（拖过半行即换）
  const top = d.tops[d.from] + dy, bottom = top + d.hs[d.from]
  let to = 0
  for (let k = 0; k < n; k++) {
    const mid = d.tops[k] + d.hs[k] / 2
    if ((k < d.from && top >= mid) || (k > d.from && bottom > mid)) to++
  }
  d.to = to
}
function settle(d: Drag, to: number) {
  d.to = to
  d.settling = true
  const top = to > d.from ? d.tops[to] + d.hs[to] - d.hs[d.from] : d.tops[to]
  d.dy = top - d.tops[d.from]
  window.setTimeout(() => {
    if (drag.value !== d) return
    drag.value = null                                                   // 去掉位移与重排在同一次更新里，画面不跳
    if (move(d.from, d.to)) saveOrder()
  }, REDUCE ? 0 : 220)
}
function gripUp(e: PointerEvent) {
  const d = drag.value
  if (!d || d.settling || e.pointerId !== d.pid) return
  if (!d.live) { drag.value = null; return }
  settle(d, d.to)
}
function gripCancel(e: PointerEvent) {
  const d = drag.value
  if (!d || d.settling || e.pointerId !== d.pid) return
  if (!d.live) { drag.value = null; return }
  settle(d, d.from)
}
function rowStyle(i: number, l: LectureOut) {
  const d = drag.value
  if (!d || !d.live) return undefined
  if (l.id === d.id) return { transform: `translateY(${d.dy}px)` }
  const step = d.hs[d.from] + d.gap
  if (d.from < d.to && i > d.from && i <= d.to) return { transform: `translateY(${-step}px)` }
  if (d.to < d.from && i >= d.to && i < d.from) return { transform: `translateY(${step}px)` }
  return { transform: 'translateY(0)' }
}
function onGripKey(e: KeyboardEvent, i: number) {
  if (e.key === 'Escape' && drag.value?.live && !drag.value.settling) { e.preventDefault(); settle(drag.value, drag.value.from); return }
  if (e.key !== 'ArrowUp' && e.key !== 'ArrowDown') return
  e.preventDefault()
  if (drag.value) return
  before = ids()
  const el = e.currentTarget as HTMLElement
  if (move(i, i + (e.key === 'ArrowUp' ? -1 : 1))) { nextTick(() => el.focus()); saveOrder() }
}
const toggling = ref<number | null>(null)
async function setUse(l: LectureOut, on: boolean) {
  if (toggling.value) return
  const was = l.status
  toggling.value = l.id
  l.status = on ? 'active' : 'disabled'
  try {
    await api.patch(`/lectures/${l.id}`, { status: l.status })
    toastOk(on ? `已启用《${l.title}》` : `已停用《${l.title}》`)
  } catch (e) { l.status = was; toastError(e) } finally { toggling.value = null }
}
</script>

<template>
  <div class="lectures">
    <ToolbarItems area="trailing">
      <button class="btn btn-primary" type="button" :disabled="!!sending || !ready" :title="ready ? undefined : '保存导师设置后才能上传'" data-test="lecture-upload" @click="choose"><Icon name="plus" :size="15" />上传讲义…</button>
    </ToolbarItems>
    <input ref="picker" class="sr-only" type="file" :accept="ACCEPT" tabindex="-1" aria-hidden="true" @change="onPick">

    <section v-if="sending" class="surface panel sending rise">
      <ImportProgress :done="Math.round(sending.p * 100)" :total="100" :step="`正在上传 ${sending.name}`" />
    </section>

    <div v-if="items === null" class="surface list-panel"><div class="skel-rows panel"><span v-for="i in 3" :key="i" class="skel" /></div></div>
    <section v-else-if="!sorted.length && !ready" class="drop wait rise" data-test="lecture-wait">
      <span class="drop-ico"><Icon name="cpu" :size="22" /></span>
      <p class="drop-main">先在导师设置里选好模型，再上传讲义</p>
      <RouterLink class="btn btn-tinted btn-sm" :to="{ hash: '#tutor' }">导师设置</RouterLink>
    </section>
    <section v-else-if="!sorted.length && !sending" class="drop rise" :class="{ over }" @dragenter.prevent="over = true" @dragover.prevent="over = true" @dragleave.self="over = false" @drop.prevent.stop="onDrop">
      <span class="drop-ico"><Icon name="download" :size="22" /></span>
      <p class="drop-main">把讲义文件拖到这里，或 <button class="link" type="button" @click="choose">选择文件…</button></p>
      <p class="dim">PDF、Word、PPT、Markdown，30 MB 以内</p>
    </section>
    <div v-else-if="sorted.length" class="split">
      <section class="surface panel list-panel">
        <div class="panel-head sem-head sem-ink lhead">
          <h2 class="sem-h"><span class="sem-ic"><Icon name="book" :size="13" /></span>讲义</h2>
          <span class="cols" aria-hidden="true"><span>知识点</span><span>条目确认</span><span class="c-use-h">使用</span></span>
        </div>
        <TransitionGroup tag="ul" name="reorder" class="grouped rows" :class="{ sorting: drag?.live, settling: drag?.settling }">
          <li v-for="(l, i) in sorted" :key="l.id" :ref="rowRef(l.id)" class="rise lrow-li"
              :class="{ off: l.status === 'disabled', lifted: drag?.live && drag.id === l.id, movable: sorted.length > 1 }"
              :style="[stagger(i), rowStyle(i, l)]" data-test="lecture-row">
            <button v-if="sorted.length > 1" class="grip" type="button" :aria-label="`调整《${l.title}》的先后`" title="拖动调整先后"
                    data-test="lecture-grip" @pointerdown="gripDown($event, i, l)" @pointermove="gripMove" @pointerup="gripUp"
                    @pointercancel="gripCancel" @lostpointercapture="gripCancel" @keydown="onGripKey($event, i)">
              <Icon name="grip" :size="16" />
            </button>
            <RouterLink class="lrow" :to="at(l.id)" draggable="false">
              <LectureBadge :id="l.id" :type="(l.current || l.latest)?.file_type" />
              <div class="main">
                <div class="title-line">
                  <span class="title" :title="l.title">{{ l.title }}</span>
                  <span v-if="l.is_sample" class="tag">示例</span>
                  <span v-if="l.status === 'disabled'" class="pill muted">已停用</span>
                </div>
                <ImportProgress v-if="inflight(l)" compact :done="states[inflight(l)!.id]?.done || 0" :total="states[inflight(l)!.id]?.total || 0"
                                :step="states[inflight(l)!.id]?.step || '排队中'" :offline="states[inflight(l)!.id]?.offline"
                                :idle="states[inflight(l)!.id]?.status === 'queued'" />
                <p v-else class="dim meta">
                  <template v-if="l.current">第 {{ l.current.version_no }} 版 · 导入于 {{ fmtTime(l.current.finished_at || l.current.created_at) }}</template>
                  <template v-if="failedLatest(l)"><span class="err"> · 第 {{ failedLatest(l)!.version_no }} 版{{ failedLatest(l)!.status === 'cancelled' ? '已取消' : '导入失败' }}</span></template>
                </p>
              </div>
              <template v-if="summ(l)">
                <span class="c-topics"><b class="rounded num">{{ summ(l)!.topics }}</b><small>知识点</small></span>
                <span class="c-conf">
                  <i class="ratio" aria-hidden="true"><i :style="{ width: `${ratio(summ(l)!)}%` }" /></i>
                  <span class="num"><b class="eff">{{ effective(summ(l)!) }}</b> 已生效<template v-if="pending(summ(l)!)"> · <b class="pend">{{ pending(summ(l)!) }}</b> 待确认</template></span>
                </span>
              </template>
            </RouterLink>
            <span class="c-use">
              <input v-if="l.current" class="switch" type="checkbox" role="switch" :checked="l.status === 'active'" :disabled="toggling === l.id"
                     :aria-label="`在本课程中使用《${l.title}》`" :title="l.status === 'active' ? '停用' : '启用'" data-test="lecture-use"
                     @change="setUse(l, ($event.target as HTMLInputElement).checked)">
            </span>
          </li>
        </TransitionGroup>
      </section>

      <div class="side">
      <!-- 右栏：整门课的条目确认情况（墨蓝已生效 / 浅灰待确认）与要处理的讲义 -->
      <aside v-if="totals.all" class="surface panel conf" data-test="course-confirm">
        <div class="panel-head sem-head" :class="totals.pend ? 'sem-ink' : 'sem-mute'">
          <h2 class="sem-h"><span class="sem-ic"><Icon :name="totals.pend ? 'question' : 'check'" :size="13" /></span>条目确认</h2>
        </div>
        <div ref="donutBox" class="donut-row" :class="{ in: donutIn, [`hot-${hotSeg}`]: hotSeg }" @pointerleave="hotSeg = null">
          <svg class="donut" viewBox="0 0 120 120" aria-hidden="true">
            <circle cx="60" cy="60" r="47" class="d-track" />
            <circle v-if="totals.pend" cx="60" cy="60" r="47" class="d-pend" pathLength="100" :style="{ '--len': 100 - totals.pct, '--off': -totals.pct }" @pointerenter="hotSeg = 'pend'" />
            <circle v-if="totals.eff" cx="60" cy="60" r="47" class="d-eff" pathLength="100" :style="{ '--len': totals.pct }" @pointerenter="hotSeg = 'eff'" />
          </svg>
          <div class="d-mid">
            <template v-if="hotSeg === 'pend'"><b class="rounded num">{{ totals.pend }}<small>条</small></b><span>待确认</span></template>
            <template v-else-if="hotSeg === 'eff'"><b class="rounded num">{{ totals.eff }}<small>条</small></b><span>已生效</span></template>
            <template v-else><b class="rounded num">{{ Math.round(pctShown) }}<small>%</small></b><span>已生效</span></template>
          </div>
          <ul class="legend">
            <li class="sem-ink" :class="{ on: hotSeg === 'eff' }" @pointerenter="hotSeg = 'eff'"><i /><span class="num">{{ totals.eff }}</span> 条已生效</li>
            <li class="sem-mute" :class="{ on: hotSeg === 'pend' }" @pointerenter="hotSeg = 'pend'"><i /><span class="num">{{ totals.pend }}</span> 条待确认</li>
          </ul>
        </div>
        <ul v-if="totals.pend" class="todo">
          <li v-for="l in todo" :key="l.id">
            <RouterLink :to="at(l.id)" class="todo-row"><span class="t">{{ l.title }}</span><span class="chip-solid num">{{ pending(summ(l)!) }}</span></RouterLink>
          </li>
        </ul>
        <p v-else class="dim all-done">全部条目都已生效</p>
      </aside>
      <aside v-if="week" class="surface panel wk" data-test="course-week">
        <div class="panel-head sem-head sem-mute"><h2 class="sem-h"><span class="sem-ic"><Icon name="bubble" :size="13" /></span>近 7 天</h2></div>
        <ul class="todo plain">
          <li><RouterLink to="/teach" class="todo-row"><span class="t">讲义没讲到的提问</span><span class="chip-solid num">{{ week.uncovered }}</span></RouterLink></li>
          <li><RouterLink :to="{ path: '/teach/conversations', query: { rewritten: '1' } }" class="todo-row sem-seal"><span class="t">改写过的回答</span><span class="chip-solid num">{{ week.rewritten }}</span></RouterLink></li>
          <li><RouterLink to="/teach/students" class="todo-row"><span class="t">来提问的学生</span><span class="chip-solid num">{{ week.students }}</span></RouterLink></li>
        </ul>
      </aside>
      </div>
    </div>

    <Teleport to="body">
      <Transition name="dropzone">
        <div v-if="over && sorted.length" class="page-drop" aria-hidden="true">
          <div class="page-drop-card">
            <span class="drop-ico"><Icon name="download" :size="24" /></span>
            <b>松开即上传</b>
            <span class="dim">上传到《{{ auth.course?.name }}》</span>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.lectures { display: grid; gap: 14px; }
.sending { padding: 18px 22px; }
.drop {
  display: grid; justify-items: center; gap: 6px; padding: 56px 20px; text-align: center;
  border: 1.5px dashed var(--border-strong); border-radius: var(--r-panel); background: transparent;
  transition: border-color 0.2s var(--ease), background 0.2s var(--ease), transform 0.35s var(--spring);
}
.drop.over { border-color: var(--tint); border-style: solid; background: var(--tint-soft); transform: scale(1.012); }
.drop-ico { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center; color: var(--tint); background: var(--tint-soft); margin-bottom: 4px; }
.drop-main { margin: 0; font-size: var(--fs-callout); }
.link { border: none; background: none; padding: 0; font: inherit; color: var(--tint); cursor: pointer; font-weight: 600; }
.link:hover { text-decoration: underline; }
.drop .dim { margin: 0; }
.drop.wait { border-style: solid; border-color: var(--border); background: var(--surface); }
.drop.wait .btn { margin-top: 6px; }
.split { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; align-items: start; }
@media (max-width: 1100px) { .split { grid-template-columns: minmax(0, 1fr); } }
.list-panel { padding-bottom: 8px; container-type: inline-size; }
/* 讲义名优先占宽；待确认的数目写在右边“条目确认”一栏 */
.lhead .cols { display: flex; gap: 14px; font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); }
.lhead .cols span:first-child { width: 96px; text-align: right; }
.lhead .cols span:nth-child(2) { width: 220px; text-align: right; padding-right: 2px; }
.lhead .cols .c-use-h { width: 64px; margin-left: -4px; text-align: center; }
.rows { margin: 0 -10px; }
.rows > li { padding: 0; }
.lrow-li { position: relative; display: flex; align-items: center; border-radius: 14px; transition: background 0.15s, box-shadow 0.2s var(--ease), opacity 0.2s var(--ease); }
.lrow-li.movable .lrow { padding-left: 2px; }
.grip { flex-shrink: 0; display: grid; place-items: center; width: 24px; height: 44px; margin-left: 2px; border: 0; border-radius: 8px; background: transparent; color: var(--text-muted); cursor: grab; opacity: 0; transition: opacity 0.15s var(--ease), background 0.15s var(--ease); touch-action: none; }
.lrow-li:hover .grip, .grip:focus-visible { opacity: 1; }
.grip:hover { background: var(--fill); color: var(--text-2); }
.grip:active { cursor: grabbing; }
/* 拖动（R18-01）：被拖的一行抬起、1:1 跟手（不加过渡）；其余各行带弹簧过渡让位；松手后被拖的一行滑进空位 */
.rows.sorting .lrow-li { transition: transform 0.28s var(--spring-soft), background 0.15s, box-shadow 0.2s var(--ease); }
.rows.sorting .lrow-li.lifted { z-index: 2; transition: box-shadow 0.2s var(--ease), background 0.15s; background: var(--surface-raised);
  box-shadow: 0 10px 28px rgba(17, 26, 46, 0.14), 0 0 0 1px var(--border); cursor: grabbing; }
.rows.sorting.settling .lrow-li.lifted { transition: transform 0.22s var(--ease-out), box-shadow 0.22s var(--ease); box-shadow: 0 2px 8px rgba(17, 26, 46, 0.08), 0 0 0 1px var(--border); }
.rows.sorting .lrow-li.lifted .grip { opacity: 1; cursor: grabbing; }
.rows.sorting .lrow-li:not(.lifted):hover { background: transparent; }
.rows.sorting .lrow { pointer-events: none; }
.reorder-move { transition: transform 0.32s var(--spring-soft); }
@media (prefers-reduced-motion: reduce) { .rows.sorting .lrow-li, .rows.sorting.settling .lrow-li.lifted, .reorder-move { transition: none; } }
@media (hover: none) { .grip { opacity: 1; } }
.lrow-li:hover { background: var(--surface-2); }
.lrow { flex: 1; min-width: 0; display: flex; align-items: center; gap: 14px; padding: 12px 10px; border-radius: 14px; color: inherit; text-decoration: none !important; transition: transform 0.4s var(--spring); }
.lrow:active { transform: scale(0.99); transition-duration: 0.1s; }
.lrow-li.off .main, .lrow-li.off .c-topics, .lrow-li.off .c-conf { opacity: 0.55; transition: opacity 0.25s var(--ease); }
.c-use { width: 64px; flex-shrink: 0; display: flex; justify-content: center; padding-right: 10px; box-sizing: content-box; }
.main { flex: 1; min-width: 0; display: grid; gap: 4px; }
.title-line { display: flex; align-items: center; gap: 8px; min-width: 0; }
.title { font-weight: 600; font-size: var(--fs-headline); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.tag { flex-shrink: 0; height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: 6px; font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); box-shadow: inset 0 0 0 1px var(--border-strong); }
.meta { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.err { color: var(--drift-soft); }
.c-topics { width: 96px; flex-shrink: 0; display: inline-flex; align-items: baseline; justify-content: flex-end; gap: 4px; }
.c-topics b { font-size: var(--fs-title-2); color: var(--ink-text); font-weight: 400; }
.c-topics small { font-size: var(--fs-caption); color: var(--text-muted); }
.c-conf { width: 220px; flex-shrink: 0; display: grid; justify-items: end; gap: 6px; padding-right: 2px; font-size: var(--fs-footnote); color: var(--text-muted); }
.c-conf .eff { color: var(--ink-text); } .c-conf .pend { color: var(--ochre-text); }
.ratio { display: block; width: 100%; max-width: 200px; height: 6px; border-radius: 3px; background: var(--fill-strong); overflow: hidden; }
.ratio > i { display: block; height: 100%; border-radius: 3px; background: var(--ink); transition: width 0.6s var(--ease-out); }
/* 右栏：环形图（墨蓝已生效、浅灰待确认）+ 要处理的讲义 */
/* R13-20：右栏和清单的轨道都按 minmax(0, 1fr)，长讲义名只省略、不把右栏撑出主区（1290 边栏展开时曾横向滚动） */
.side { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; position: sticky; top: 84px; min-width: 0; }
.side > * { min-width: 0; }
.todo.plain { margin: 0; padding: 0; border: none; }
.todo-row.sem-seal .chip-solid { background: var(--seal-soft); color: var(--drift-soft); }
/* 图例数字到四位（3803）也不折行：图例按内容宽度排，放不下时整块换到环形图下面 */
.donut-row { display: flex; flex-wrap: wrap; align-items: center; gap: 14px 16px; position: relative; }
.donut { flex: none; width: 132px; height: 132px; transform: rotate(-90deg); }
.donut circle { fill: none; stroke-width: 20; }
.d-track { stroke: var(--fill); }
/* 两段都从 0 长到各自长度：已生效先扫，待确认接在它后面 */
.d-eff, .d-pend { stroke-linecap: butt; stroke-dasharray: 0 100; transition: opacity 0.2s var(--ease), stroke-width 0.25s var(--spring); cursor: default; }
.d-eff { stroke: var(--ink); }
.d-pend { stroke: var(--fill-strong); stroke-dashoffset: calc(var(--off) * 1px); }
.in .d-eff { animation: d-sweep 0.8s var(--ease-out) forwards; }
.in .d-pend { animation: d-sweep 0.5s var(--ease-out) 0.55s forwards; }
@keyframes d-sweep { from { stroke-dasharray: 0px 100px; } to { stroke-dasharray: calc(var(--len) * 1px) 100px; } }
.hot-eff .d-pend, .hot-pend .d-eff { opacity: 0.3; }
.hot-eff .d-eff, .hot-pend .d-pend { stroke-width: 24; }
.legend li { transition: opacity 0.2s var(--ease); cursor: default; }
.hot-eff .legend li:not(.on), .hot-pend .legend li:not(.on) { opacity: 0.4; }
@media (prefers-reduced-motion: reduce) { .d-eff, .d-pend, .in .d-eff, .in .d-pend { animation: none; stroke-dasharray: calc(var(--len) * 1px) 100px; } }
.d-mid { position: absolute; left: 0; top: 0; width: 132px; height: 132px; display: grid; place-content: center; text-align: center; line-height: 1.1; }
.d-mid b { font-size: 1.625rem; font-weight: 400; color: var(--ink-text); }
.d-mid b small { font-size: var(--fs-footnote); }
.d-mid span { font-size: var(--fs-caption); color: var(--text-muted); }
.legend { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; font-size: var(--fs-subhead); color: var(--text-2); }
.legend li { display: flex; align-items: center; gap: 8px; white-space: nowrap; }
.legend i { width: 10px; height: 10px; border-radius: 3px; background: var(--c); }
.legend .num { font-weight: 700; color: var(--c-text); }
.todo { list-style: none; margin: 16px 0 0; padding: 12px 0 0; border-top: 1px solid var(--divider); display: grid; grid-template-columns: minmax(0, 1fr); gap: 2px; }
.todo > li { min-width: 0; }
.todo-row { display: flex; align-items: center; gap: 10px; padding: 8px 8px; margin: 0 -8px; border-radius: 10px; color: var(--text); text-decoration: none !important; font-size: var(--fs-subhead); }
.todo-row:hover { background: var(--fill); }
.todo-row .t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.chip-solid { min-width: 30px; height: 24px; padding: 0 9px; border-radius: 12px; display: grid; place-items: center; background: var(--fill); color: var(--text-2); font-size: var(--fs-caption); font-weight: 700; }
.all-done { margin: 14px 0 0; }
.page-drop { position: fixed; inset: 0; z-index: 200; display: grid; place-items: center; background: color-mix(in srgb, var(--tint-soft) 70%, transparent); backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px); pointer-events: none; }
.page-drop::before { content: ''; position: absolute; inset: 16px; border: 2px dashed var(--tint); border-radius: var(--r-window); }
.page-drop-card { display: grid; justify-items: center; gap: 4px; padding: 28px 40px; border-radius: var(--r-panel); background: var(--surface); box-shadow: var(--shadow-float); }
.page-drop-card b { font-size: var(--fs-title-3); font-family: var(--font-display); }
.dropzone-enter-active { transition: opacity 0.18s var(--ease); }
.dropzone-enter-active .page-drop-card { transition: transform 0.45s var(--spring); }
.dropzone-leave-active { transition: opacity 0.12s var(--ease-in); }
.dropzone-enter-from, .dropzone-leave-to { opacity: 0; }
.dropzone-enter-from .page-drop-card { transform: scale(0.92); }
@media (max-width: 560px) {
  .c-conf, .lhead .cols { display: none; } .c-topics { width: auto; }
  /* 窄屏：讲义名占满一行，示例、停用、待确认的胶囊放到第二行（W12-06） */
  .title-line { flex-wrap: wrap; row-gap: 4px; }
  .title { flex: 1 0 100%; white-space: normal; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; }
}
@media (prefers-reduced-motion: reduce) { .dropzone-enter-active .page-drop-card { transition: none; } }
@container (max-width: 640px) {
  .c-conf, .lhead .cols span:nth-child(2) { width: 150px; }
  .lhead .cols span:first-child, .c-topics { width: 72px; }
}
</style>
