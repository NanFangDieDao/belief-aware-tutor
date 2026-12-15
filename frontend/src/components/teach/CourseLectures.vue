<script setup lang="ts">
// 课程详情的“讲义”一块（DOC-07 3.0 第 5.4 节；第 11 轮 U11-03 由原“讲义与知识”页并入课程）：上传区 + 讲义列表。
// 上传区可拖入文件，也可点“上传讲义…”（drag-and-drop.md：提供拖放之外的做法；拖到上方时才高亮）。
// 上传完成即进入该讲义的导入进度视图（DOC-04 6.2）。每行写开放范围，只显示，改在讲义页里（一样东西只有一个家）。
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import ImportProgress from '@/components/ImportProgress.vue'
import Icon from '@/components/Icon.vue'
import LectureBadge from '@/components/LectureBadge.vue'
import { api, ApiError, upload } from '@/api/client'
import type { LectureOut, LectureSummary, UploadOut } from '@/api/types'
import { useLectureImport } from '@/composables/useLectureImport'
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
const sorted = computed(() => items.value || [])
</script>

<template>
  <div class="lectures">
    <div class="sec-head">
      <h2>讲义</h2>
      <span class="sp" />
      <button v-if="items && !hasSample && pythonCourse" class="btn btn-ghost btn-sm" type="button" :disabled="enabling" @click="enableSample">{{ enabling ? '启用中…' : '启用示例讲义' }}</button>
      <button class="btn btn-tinted btn-sm" type="button" :disabled="!!sending" data-test="lecture-upload" @click="choose"><Icon name="plus" :size="14" />上传讲义…</button>
    </div>
    <input ref="picker" class="sr-only" type="file" :accept="ACCEPT" tabindex="-1" aria-hidden="true" @change="onPick">

    <section class="drop rise" :class="{ over, busy: !!sending }" @dragenter.prevent="over = true" @dragover.prevent="over = true" @dragleave.self="over = false" @drop.prevent="onDrop">
      <template v-if="sending">
        <ImportProgress :done="Math.round(sending.p * 100)" :total="100" :step="`正在上传 ${sending.name}`" />
      </template>
      <template v-else>
        <span class="drop-ico"><Icon name="download" :size="22" /></span>
        <p class="drop-main">把讲义文件拖到这里，或 <button class="link" type="button" @click="choose">选择文件…</button></p>
        <p class="dim">PDF、Word、PPT、Markdown，30 MB 以内</p>
      </template>
    </section>

    <section class="surface list-panel">
      <div v-if="items === null" class="skel-rows panel"><span v-for="i in 3" :key="i" class="skel" /></div>
      <p v-else-if="!sorted.length" class="empty">还没有讲义</p>
      <ul v-else class="grouped rows">
        <li v-for="(l, i) in sorted" :key="l.id" class="rise" :style="stagger(i)">
          <RouterLink class="lrow" :class="{ off: l.status === 'disabled' }" :to="at(l.id)">
            <LectureBadge :id="l.id" :type="(l.current || l.latest)?.file_type" />
            <div class="main">
              <div class="title-line">
                <span class="title">{{ l.title }}</span>
                <span v-if="l.is_sample" class="tag">示例</span>
                <span v-if="l.status === 'disabled'" class="tag muted-tag">已停用</span>
              </div>
              <ImportProgress v-if="inflight(l)" compact :done="states[inflight(l)!.id]?.done || 0" :total="states[inflight(l)!.id]?.total || 0"
                              :step="states[inflight(l)!.id]?.step || '排队中'" :offline="states[inflight(l)!.id]?.offline"
                              :idle="states[inflight(l)!.id]?.status === 'queued'" />
              <p v-else class="dim meta">
                <template v-if="l.current"><span class="open" :class="{ closed: scopeEmpty(l.scope) }" data-test="lecture-scope">{{ l.scope.mode === 'course' ? '随课程' : scopeEmpty(l.scope) ? scopeLabel(l.scope) : openTo(scopeLabel(l.scope)) }}</span> · 第 {{ l.current.version_no }} 版 · 导入于 {{ fmtTime(l.current.finished_at || l.current.created_at) }}</template>
                <template v-if="failedLatest(l)"><span class="err"> · 第 {{ failedLatest(l)!.version_no }} 版{{ failedLatest(l)!.status === 'cancelled' ? '已取消' : '导入失败' }}</span></template>
              </p>
            </div>
            <div v-if="summ(l)" class="counts">
              <span><b class="rounded">{{ summ(l)!.topics }}</b><small>知识点</small></span>
              <span><b class="rounded">{{ effective(summ(l)!) }}</b><small>已生效</small></span>
              <span :class="{ warn: summ(l)!.pending + summ(l)!.misconceptions_pending > 0 }"><b class="rounded">{{ summ(l)!.pending + summ(l)!.misconceptions_pending }}</b><small>待确认</small></span>
            </div>
            <Icon class="chev" name="arrow" :size="16" />
          </RouterLink>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.lectures { display: grid; gap: 14px; }
.sec-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sec-head h2 { margin: 0; }
.sec-head .sp { flex: 1; }
.drop {
  display: grid; justify-items: center; gap: 6px; padding: 22px 20px; text-align: center;
  border: 1.5px dashed var(--border-strong); border-radius: var(--r-panel); background: transparent;
  transition: border-color 0.2s var(--ease), background 0.2s var(--ease), transform 0.35s var(--spring);
}
.drop.over { border-color: var(--tint); border-style: solid; background: var(--tint-soft); transform: scale(1.012); }
.drop.over .drop-ico { animation: bounce 0.45s var(--spring); }
.drop.busy { justify-items: stretch; text-align: left; }
.drop-ico { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center; color: var(--tint); background: color-mix(in srgb, var(--tint) 12%, transparent); margin-bottom: 4px; }
.drop-main { margin: 0; font-size: var(--fs-callout); }
.link { border: none; background: none; padding: 0; font: inherit; color: var(--tint); cursor: pointer; font-weight: 600; }
.link:hover { text-decoration: underline; }
.drop .dim { margin: 0; max-width: 560px; }
.list-panel { padding: 4px 8px; }
.rows > li { padding: 0; }
.lrow { display: flex; align-items: center; gap: 14px; padding: 14px 12px; border-radius: 16px; color: inherit; text-decoration: none; transition: background 0.15s, transform 0.4s var(--spring); }
.lrow:hover { background: var(--fill); }
.lrow:active { transform: scale(0.985); transition-duration: 0.1s; }
.lrow .chev { transition: transform 0.4s var(--spring), color var(--dur-fast); }
.lrow:hover .chev { transform: translateX(3px); color: var(--tint); }
.lrow.off .main, .lrow.off .counts { opacity: 0.55; }
.main { flex: 1; min-width: 0; display: grid; gap: 6px; }
.title-line { display: flex; align-items: center; gap: 8px; min-width: 0; }
.title { font-weight: 600; font-size: var(--fs-headline); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tag { flex-shrink: 0; height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-caption); font-weight: 600; color: var(--tint); background: color-mix(in srgb, var(--tint) 13%, transparent); }
.muted-tag { color: var(--text-muted); background: var(--fill); }
.meta { margin: 0; }
.open { color: var(--text-2); }
.open.closed { color: var(--pressure); font-weight: 600; }
.err { color: var(--drift-soft); }
.counts { display: flex; gap: 18px; flex-shrink: 0; }
.counts span { display: grid; justify-items: end; line-height: 1.15; }
.counts b { font-size: var(--fs-title-2); font-weight: 300; letter-spacing: -0.03em; }
.counts small { font-size: var(--fs-caption); color: var(--text-muted); }
.counts .warn b { color: var(--pressure); }
.chev { color: var(--text-dim); flex-shrink: 0; }
@media (max-width: 720px) { .counts { display: none; } }
</style>
