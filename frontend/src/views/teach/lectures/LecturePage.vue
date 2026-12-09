<script setup lang="ts">
// 讲义详情（DOC-07 3.0 第 5.4 节）：导入进度或质量摘要；标签视图“章节 / 知识点 / 待确认”。
// 章节可展开原文；知识点展开为说法、关系、误解、摘录；待确认里集中处理需要老师确认的条目。
// 工具栏末端：上传新版本…、停用讲义（停用可再启用，不算破坏性操作，但仍说明后果）。
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import ImportProgress from '@/components/ImportProgress.vue'
import Icon from '@/components/Icon.vue'
import LectureBadge from '@/components/LectureBadge.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StatTile from '@/components/StatTile.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import TopicPanel from '@/components/TopicPanel.vue'
import { api, upload } from '@/api/client'
import type { LectureDetail, LectureSummary, SectionOut, SectionRow, TopicOut, TopicRow, UploadOut } from '@/api/types'
import { useLectureImport } from '@/composables/useLectureImport'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'

const route = useRoute()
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
const minutes = computed(() => {
  const v = d.value?.current
  if (!v?.finished_at || d.value?.is_sample) return null
  return Math.max(1, Math.round((Date.parse(v.finished_at) - Date.parse(v.created_at)) / 60000))
})
const builtTopics = computed(() => (d.value?.sections || []).filter((s) => s.topic))

async function load() {
  try {
    d.value = await api.get<LectureDetail>(`/lectures/${lid}`)
    if (importing.value && !states[importing.value.id]) follow(importing.value.id, async (type) => {
      await load()
      if (type === 'done') toastOk('导入完成，新的知识已生效')
    })
    if (tab.value === 'pending') loadPending()
  } catch (e) { toastError(e) }
}
onMounted(load)

async function loadPending() {
  pendingRows.value = await api.get<TopicRow[]>(`/courses/${auth.course?.id}/topics`, { lecture: lid, status: 'pending' }).catch((e) => { toastError(e); return [] })
  await Promise.all(pendingRows.value.map((t) => loadTopic(t.id)))
}
async function loadTopic(tid: number) {
  if (!topics[tid]) topics[tid] = await api.get<TopicOut>(`/topics/${tid}`)
}
async function toggleSection(s: SectionRow) {
  const k = `s${s.id}`
  open[k] = !open[k]
  if (open[k] && !sectionText[s.id]) sectionText[s.id] = await api.get<SectionOut>(`/sections/${s.id}`).catch((e) => { toastError(e); return undefined as never })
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
function setTab(t: typeof tab.value) {
  tab.value = t
  if (t === 'pending') loadPending()
}

async function retry(s: SectionRow) {
  try {
    await api.post(`/lecture-versions/${shown.value!.id}/sections/${s.n}/retry`)
    toastOk(`已重新整理“${s.title.split(' › ').pop()}”`)
    await load()
  } catch (e) { toastError(e) }
}
const marking = ref<string | null>(null)
async function markNormal(x: { section: string; n: number; sentence: string }) {
  const sec = x.section.split(' › ').pop()
  if (!(await confirmAction(`这句话会恢复参与知识整理和辅导检索。“${sec}”这一节会重新整理，这一节里已经确认过的条目需要重新确认。`, '标为正常讲义内容？', '标为正常内容', '取消'))) return
  marking.value = x.sentence
  try {
    await api.post(`/lecture-versions/${shown.value!.id}/sections/${x.n}/injection-ok`, { sentence: x.sentence })
    toastOk(`已标为正常内容，正在重新整理“${sec}”`)
    await load()
  } catch (e) { toastError(e) } finally { marking.value = null }
}
async function cancelImport() {
  const v = importing.value
  if (!v?.task) return
  // 取消会丢掉还没整理完的章节（progress-indicators.md：中止有代价时用提示框确认）
  if (!(await confirmAction('还没整理完的章节会丢弃，这一版不会生效；之后可以重新上传。', '取消这次导入？', '取消导入', '继续导入'))) return
  try { await api.post(`/tasks/${v.task.id}/cancel`); await load() } catch (e) { toastError(e) }
}
async function toggleLecture() {
  if (!d.value) return
  const disabling = d.value.status === 'active'
  if (disabling && !(await confirmAction('停用后，新的对话不再依据这份讲义讲解；已经开始的对话不受影响。之后可以随时启用。', '停用这份讲义？', '停用讲义', '取消'))) return
  try {
    await api.patch(`/lectures/${lid}`, { status: disabling ? 'disabled' : 'active' })
    toastOk(disabling ? '已停用' : '已启用，新的对话会依据这份讲义')
    await load()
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
const STEP: Record<string, string> = { queued: '正在排队，马上开始', parsing: '正在读取讲义文件，识别标题、段落与代码', building: '正在整理并核对知识点' }
const reasons = computed(() => Object.entries(summary.value?.pending_reasons || {}).sort((a, b) => b[1] - a[1]))
</script>

<template>
  <div v-if="d" class="page">
    <div class="page-head">
      <div class="head">
        <LectureBadge :id="d.id" :type="shown?.file_type" :size="52" />
        <div>
          <span class="eyebrow">
            <template v-if="d.current">第 {{ d.current.version_no }} 版 · {{ d.current.file_name }}</template><template v-else>尚未导入成功</template>
            <template v-if="d.is_sample"> · 示例</template><template v-if="d.status === 'disabled'"> · 已停用</template>
          </span>
          <h1>{{ d.title }}</h1>
        </div>
      </div>
      <ToolbarItems area="trailing">
        <a v-if="d.current && !d.is_sample" class="btn btn-ghost" :href="api.url(`/lecture-versions/${d.current.id}/file`)"><Icon name="download" :size="16" />下载原件</a>
        <button v-if="!d.is_sample" class="btn btn-ghost" type="button" :disabled="!!importing || sending !== null" @click="picker?.click()">上传新版本…</button>
        <button class="btn btn-ghost" type="button" @click="toggleLecture">{{ d.status === 'active' ? '停用讲义' : '启用讲义' }}</button>
      </ToolbarItems>
    </div>
    <input ref="picker" class="sr-only" type="file" accept=".pdf,.docx,.pptx,.md,.markdown,.txt" tabindex="-1" aria-hidden="true" @change="onPick">

    <section v-if="sending !== null || importing" class="surface panel prog rise">
      <div class="panel-head"><h2>{{ sending !== null ? '正在上传' : `正在导入第 ${importing!.version_no} 版` }}</h2>
        <button v-if="importing?.task" class="btn btn-plain btn-sm" type="button" @click="cancelImport">取消导入</button></div>
      <ImportProgress v-if="sending !== null" :done="Math.round(sending * 100)" :total="100" step="正在上传文件" />
      <ImportProgress v-else :done="states[importing!.id]?.done || importing!.task?.done || 0" :total="states[importing!.id]?.total || 0"
                      :step="states[importing!.id]?.step || STEP[importing!.status] || STEP.queued" />
      <p class="dim note">每一节会整理成一个知识点：能用代码验证的说法自动运行验证，其余说法到讲义原文中找依据；找不到依据的条目留给你确认。可以离开这个页面，导入会在后台继续。</p>
    </section>
    <section v-else-if="d.latest && ['failed', 'cancelled'].includes(d.latest.status)" class="surface panel fail rise">
      <h2>第 {{ d.latest.version_no }} 版{{ d.latest.status === 'cancelled' ? '的导入已取消' : '没有导入成功' }}</h2>
      <p>{{ d.latest.error || '导入中断了，可以重新上传。' }}</p>
      <p v-if="d.current" class="dim">辅导仍在使用第 {{ d.current.version_no }} 版。</p>
    </section>

    <div v-if="summary" class="grid grid-4 tiles">
      <StatTile label="知识点" :value="summary.topics" :hint="`来自 ${summary.sections} 节`" icon="book" tone="series" :index="0" />
      <StatTile label="已生效条目" :value="effective" :hint="`代码验证 ${summary.verified_exec} · 讲义原文 ${summary.verified_source}${summary.confirmed ? ` · 你确认 ${summary.confirmed}` : ''}`" icon="check" tone="fix" :index="1" />
      <StatTile label="待确认" :value="pendingCount" :hint="pendingCount ? '需要你看一下' : '都已处理'" icon="question" tone="pressure" :index="2" />
      <StatTile v-if="minutes !== null" label="导入耗时" :value="minutes" hint="分钟" icon="bolt" tone="evidence" :index="3" />
      <StatTile v-else label="讲义片段" :value="summary.chunks" hint="供检索与引用" icon="bubble" tone="evidence" :index="3" />
    </div>

    <section v-if="summary?.injections?.length" class="surface panel inj rise" data-test="injections">
      <h2><Icon name="alert" :size="16" /> 讲义里有 {{ summary.injections.length }} 句像是写给 AI 的话</h2>
      <p class="dim">这些句子不会整理成知识点，辅导时也不会交给导师看。如果某一句本来就是讲义内容，可以标为正常内容，这一节会重新整理。</p>
      <ul>
        <li v-for="(x, i) in summary.injections" :key="i" class="inj-row">
          <span><span class="dim">{{ x.section }}</span>　“{{ x.sentence }}”</span>
          <button v-if="!d.is_sample" class="btn btn-plain btn-sm" type="button" data-test="injection-ok"
                  :disabled="!!importing || marking !== null" @click="markNormal(x)">{{ marking === x.sentence ? '正在提交…' : '这是正常内容' }}</button>
        </li>
      </ul>
    </section>

    <section v-if="d.sections.length" class="surface panel tabview tabview-body">
      <div class="tabview-tabs">
        <SegmentedControl :model-value="tab" tabs label="讲义内容" :options="[{ value: 'sections', label: `章节 ${d.sections.length}` }, { value: 'topics', label: `知识点 ${builtTopics.length}` }, { value: 'pending', label: `待确认 ${pendingCount ?? ''}` }]"
                          @update:model-value="setTab" />
      </div>

      <ul v-if="tab === 'sections'" class="grouped">
        <li v-for="(s, i) in d.sections" :key="s.id" class="rise" :style="stagger(i % 12)">
          <div class="srow">
            <button class="disc" type="button" :aria-expanded="!!open[`s${s.id}`]" @click="toggleSection(s)">
              <Icon name="chevron" :size="14" class="caret" :class="{ on: open[`s${s.id}`] }" />
              <span class="num n">{{ s.n }}</span>
              <span class="st-title">{{ s.title }}</span>
            </button>
            <span class="dim loc">{{ s.loc_from }}<template v-if="s.loc_to && s.loc_to !== s.loc_from"> – {{ s.loc_to }}</template></span>
            <span v-if="s.status === 'failed'" class="pill bad">没有整理成功</span>
            <span v-else-if="s.status === 'pending'" class="pill">等待整理</span>
            <span v-else-if="!s.topic" class="pill">没有可核对的内容</span>
            <span v-else class="pill ok">{{ s.effective }} 条生效<template v-if="s.pending"> · {{ s.pending }} 条待确认</template></span>
          </div>
          <p v-if="s.status === 'failed'" class="why">{{ s.error }} <button class="btn btn-plain btn-sm" type="button" @click="retry(s)">重新整理</button></p>
          <div v-if="open[`s${s.id}`] && sectionText[s.id]" class="src">{{ sectionText[s.id].text }}</div>
        </li>
      </ul>

      <ul v-else-if="tab === 'topics'" class="grouped">
        <li v-for="(s, i) in builtTopics" :key="s.topic!.id" class="rise" :style="stagger(i % 12)">
          <div class="srow">
            <button class="disc" type="button" :aria-expanded="!!open[`t${s.topic!.id}`]" @click="toggleTopic(s.topic!.id)">
              <Icon name="chevron" :size="14" class="caret" :class="{ on: open[`t${s.topic!.id}`] }" />
              <span class="st-title">{{ s.topic!.name }}</span>
            </button>
            <span class="dim loc">第 {{ s.n }} 节</span>
            <span class="pill ok">{{ s.effective }}/{{ s.claims }} 生效</span>
          </div>
          <TopicPanel v-if="open[`t${s.topic!.id}`] && topics[s.topic!.id]" class="tp-in" :topic="topics[s.topic!.id]" @changed="onChanged" />
        </li>
      </ul>

      <div v-else>
        <div v-if="reasons.length" class="reasons">
          <span class="label">待确认的原因</span>
          <span v-for="[r, n] in reasons" :key="r" class="reason">{{ r }} <b class="num">{{ n }}</b></span>
        </div>
        <div v-if="pendingRows === null" class="skel-rows"><span v-for="i in 3" :key="i" class="skel" /></div>
        <p v-else-if="!pendingRows.length" class="empty">没有待确认的条目。整理出的知识都已核对或由你确认过。</p>
        <ul v-else class="grouped">
          <li v-for="t in pendingRows" :key="t.id">
            <h3 class="ptitle">{{ t.name }} <span class="dim">第 {{ t.section.n }} 节</span></h3>
            <TopicPanel v-if="topics[t.id]" :topic="topics[t.id]" pending-only @changed="onChanged" />
          </li>
        </ul>
      </div>
    </section>
    <p v-else-if="!importing" class="empty">这份讲义还没有可用的内容。</p>
    <p v-if="d.versions.length > 1" class="dim versions">版本：<template v-for="(v, i) in d.versions" :key="v.id">{{ i ? '，' : '' }}第 {{ v.version_no }} 版（{{ fmtTime(v.created_at) }}{{ v.id === d.current?.id ? '，使用中' : '' }}）</template></p>
  </div>
  <div v-else class="page"><div class="skel-rows"><span v-for="i in 4" :key="i" class="skel" /></div></div>
</template>

<style scoped>
.head { display: flex; align-items: center; gap: 14px; }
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
.n { width: 26px; color: var(--text-muted); font-size: var(--fs-footnote); }
.st-title { font-weight: 600; min-width: 0; }
.loc { flex-shrink: 0; }
.pill { flex-shrink: 0; height: 22px; padding: 0 8px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); background: var(--fill); }
.pill.ok { color: var(--fix); background: color-mix(in srgb, var(--fix) 12%, transparent); }
.pill.bad { color: var(--drift-soft); background: color-mix(in srgb, var(--drift-soft) 12%, transparent); }
.why { margin: 6px 0 0 36px; font-size: var(--fs-footnote); color: var(--drift-soft); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.src { margin: 10px 0 4px 36px; padding: 14px 16px; border-radius: var(--r-card); background: var(--surface-2); white-space: pre-wrap; line-height: 1.7; font-size: var(--fs-subhead); max-height: 420px; overflow: auto; }
.tp-in { margin: 12px 0 4px 24px; }
.reasons { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 12px; }
.reason { height: 26px; padding: 0 10px; display: inline-flex; gap: 6px; align-items: center; border-radius: var(--r-pill); background: var(--fill); font-size: var(--fs-footnote); }
.ptitle { margin: 6px 0 10px; font-size: var(--fs-headline); }
.versions { margin-top: 16px; }
@media (max-width: 720px) { .loc { display: none; } .why, .src, .tp-in { margin-left: 0; } }
</style>
