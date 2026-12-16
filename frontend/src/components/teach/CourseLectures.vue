<script setup lang="ts">
// 课程详情的“讲义”标签（DOC-07 5.20 第 5.4 节；第 12 轮 U12-01）：讲义列表。主操作“上传讲义…”在工具栏末端；
// 还没有讲义时才显示大块拖放区，有讲义后把文件拖进窗口任意位置，整页出现“松开即上传”的提示（drag-and-drop.md）。
// 上传完成即进入该讲义的导入进度视图（DOC-04 6.2）。每行写开放范围，只显示，改在讲义页里（一样东西只有一个家）。
// 行右侧只有一个主数字（知识点），已生效写在下面一行小字；有待确认时标题旁一枚淡墨胶囊“N 条待确认”。
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import ImportProgress from '@/components/ImportProgress.vue'
import Icon from '@/components/Icon.vue'
import LectureBadge from '@/components/LectureBadge.vue'
import { api, ApiError, upload } from '@/api/client'
import type { LectureOut, LectureSummary, UploadOut } from '@/api/types'
import { useLectureImport } from '@/composables/useLectureImport'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { chooseAction, fmtTime, toastError, toastOk } from '@/ui'
import { openTo, scopeEmpty, scopeLabel } from '@/utils/scope'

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

// 示例讲义是 Python 的常见误区，只在 Python 课程里提示（W10-08）
const pythonCourse = computed(() => auth.course?.has_code !== false && (!auth.course?.domain || /python/i.test(auth.course.domain)))
// 示例讲义按需启用（FR-LEC-08，U4-02）
const hasSample = computed(() => !!items.value?.some((l) => l.is_sample))
const enabling = ref(false)
async function enableSample() {
  enabling.value = true
  try {
    items.value = await api.post<LectureOut[]>(`/courses/${auth.course?.id}/lectures/sample`)
    toastOk('已启用')
  } catch (e) { toastError(e) } finally { enabling.value = false }
}

async function send(file: File | undefined, force = false) {
  if (!file || sending.value) return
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
function winEnter(e: DragEvent) { if (!hasFiles(e) || !items.value?.length) return; e.preventDefault(); depth++; over.value = true }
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
// 条目确认进度：已生效 /（已生效 + 待确认），松绿填充，余下是赭色
const ratio = (s: LectureSummary) => { const e = effective(s), p = pending(s); return e + p ? Math.round((100 * e) / (e + p)) : 100 }
const sorted = computed(() => items.value || [])
const scopeText = (l: LectureOut) => (l.scope.mode === 'course' ? '随课程' : scopeEmpty(l.scope) ? '不开放' : openTo(scopeLabel(l.scope)))
</script>

<template>
  <div class="lectures">
    <ToolbarItems area="trailing">
      <button v-if="items && !hasSample && pythonCourse" class="btn btn-ghost" type="button" :disabled="enabling" @click="enableSample">{{ enabling ? '启用中…' : '启用示例讲义' }}</button>
      <button class="btn btn-primary" type="button" :disabled="!!sending" data-test="lecture-upload" @click="choose"><Icon name="plus" :size="15" />上传讲义…</button>
    </ToolbarItems>
    <input ref="picker" class="sr-only" type="file" :accept="ACCEPT" tabindex="-1" aria-hidden="true" @change="onPick">

    <section v-if="sending" class="surface panel sending rise">
      <ImportProgress :done="Math.round(sending.p * 100)" :total="100" :step="`正在上传 ${sending.name}`" />
    </section>

    <div v-if="items === null" class="surface list-panel"><div class="skel-rows panel"><span v-for="i in 3" :key="i" class="skel" /></div></div>
    <section v-else-if="!sorted.length && !sending" class="drop rise" :class="{ over }" @dragenter.prevent="over = true" @dragover.prevent="over = true" @dragleave.self="over = false" @drop.prevent.stop="onDrop">
      <span class="drop-ico"><Icon name="download" :size="22" /></span>
      <p class="drop-main">把讲义文件拖到这里，或 <button class="link" type="button" @click="choose">选择文件…</button></p>
      <p class="dim">PDF、Word、PPT、Markdown，30 MB 以内</p>
    </section>
    <section v-else-if="sorted.length" class="surface list-panel">
      <ul class="grouped rows">
        <li v-for="(l, i) in sorted" :key="l.id" class="rise" :style="stagger(i)">
          <RouterLink class="lrow" :class="{ off: l.status === 'disabled' }" :to="at(l.id)">
            <LectureBadge :id="l.id" :type="(l.current || l.latest)?.file_type" />
            <div class="main">
              <div class="title-line">
                <span class="title">{{ l.title }}</span>
                <span v-if="l.is_sample" class="tag">示例</span>
                <span v-if="l.status === 'disabled'" class="pill muted">已停用</span>
                <span v-if="summ(l) && pending(summ(l)!) > 0" class="sem-pill sem-ochre num" data-test="lecture-pending">{{ pending(summ(l)!) }} 条待确认</span>
              </div>
              <ImportProgress v-if="inflight(l)" compact :done="states[inflight(l)!.id]?.done || 0" :total="states[inflight(l)!.id]?.total || 0"
                              :step="states[inflight(l)!.id]?.step || '排队中'" :offline="states[inflight(l)!.id]?.offline"
                              :idle="states[inflight(l)!.id]?.status === 'queued'" />
              <p v-else class="dim meta">
                <template v-if="l.current"><span class="open" data-test="lecture-scope">{{ scopeText(l) }}</span> · 第 {{ l.current.version_no }} 版 · 导入于 {{ fmtTime(l.current.finished_at || l.current.created_at) }}</template>
                <template v-if="failedLatest(l)"><span class="err"> · 第 {{ failedLatest(l)!.version_no }} 版{{ failedLatest(l)!.status === 'cancelled' ? '已取消' : '导入失败' }}</span></template>
              </p>
            </div>
            <div v-if="summ(l)" class="count">
              <span class="big"><b class="rounded num">{{ summ(l)!.topics }}</b><small>知识点</small></span>
              <span class="eff num"><i class="ratio" aria-hidden="true"><i :style="{ width: `${ratio(summ(l)!)}%` }" /></i>{{ effective(summ(l)!) }} 条已生效</span>
            </div>
          </RouterLink>
        </li>
      </ul>
    </section>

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
.list-panel { padding: 4px 8px; }
.rows > li { padding: 0; }
.lrow { display: flex; align-items: center; gap: 14px; padding: 14px 12px; border-radius: 14px; color: inherit; text-decoration: none !important; transition: background 0.15s, transform 0.4s var(--spring); }
.lrow:hover { background: var(--surface-2); }
.lrow:active { transform: scale(0.99); transition-duration: 0.1s; }
.lrow.off .main, .lrow.off .count { opacity: 0.55; }
.main { flex: 1; min-width: 0; display: grid; gap: 4px; }
.title-line { display: flex; align-items: center; gap: 8px; min-width: 0; }
.title { font-weight: 600; font-size: var(--fs-headline); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.tag { flex-shrink: 0; height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: 6px; font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); box-shadow: inset 0 0 0 1px var(--border-strong); }
.meta { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.open { color: var(--text-2); }
.err { color: var(--drift-soft); }
.count { display: grid; justify-items: end; gap: 4px; flex-shrink: 0; line-height: 1.2; min-width: 150px; }
.big { display: inline-flex; align-items: baseline; gap: 4px; }
.big b { font-size: var(--fs-title-2); color: var(--ink-text); }
.eff { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-footnote); color: var(--pine-text); font-weight: 600; }
.ratio { display: block; width: 56px; height: 6px; border-radius: 3px; background: var(--ochre); overflow: hidden; }
.ratio > i { display: block; height: 100%; border-radius: 3px; background: var(--pine); transition: width 0.6s var(--ease-out); }
.big small { font-size: var(--fs-caption); color: var(--text-muted); }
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
  .count { min-width: 0; } .count .eff { display: none; }
  /* 窄屏：讲义名占满一行，示例、停用、待确认的胶囊放到第二行（W12-06） */
  .title-line { flex-wrap: wrap; row-gap: 4px; }
  .title { flex: 1 0 100%; white-space: normal; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; }
}
@media (prefers-reduced-motion: reduce) { .dropzone-enter-active .page-drop-card { transition: none; } }
</style>
