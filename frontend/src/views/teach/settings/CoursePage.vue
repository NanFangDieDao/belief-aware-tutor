<script setup lang="ts">
// 课程设置（DOC-07 3.0 第 5.4 节，变更 C-017）：导师、审稿、向量模型与检查强度；每次保存生成新版本。
// 检查强度默认“自动（按体检建议）”：按导师模型最近一次体检的建议取完整或按需核对；导师模型还没有体检时，保存后自动发起一次（FR-CHK-09）。
// “关闭”只在“高级”折叠区中出现，并注明仅用于对照实验。
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SemTag from '@/components/SemTag.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import { api } from '@/api/client'
import type { ConfigLevel, CourseConfigView, CourseCreated, LectureOut, ModelRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtTime, toastError, toastInfo, toastOk } from '@/ui'
import { scopeEmpty, scopeLabel } from '@/utils/scope'

const auth = useAuth()
const cid = computed(() => auth.course?.id)
const models = ref<ModelRow[]>([])
const cur = ref<CourseConfigView | null>(null)
const hist = ref<CourseConfigView[]>([])
const form = reactive({ tutor_model_id: 0, reviewer_model_id: 0, embedding_model_id: null as number | null, guard_level: 'auto' as ConfigLevel, note: '', temperature: '' as string | number })
const saving = ref(false)
const advanced = ref(false)
const newCourse = reactive({ open: false, name: '', busy: false, copy: true, sample: false })
const rename = reactive({ open: false, name: '', busy: false })
// 每份讲义开放给谁（N8-05）：在这里一眼看全，点进讲义修改
const lectures = ref<LectureOut[] | null>(null)
async function loadLectures() {
  lectures.value = await api.get<LectureOut[]>(`/courses/${cid.value}/lectures`).catch(() => [])
}
onMounted(loadLectures)

// 新建课程（U4-01、U4-02）：默认沿用当前课程的设置，建完即可给学生用；示例讲义按需勾选，默认不启用
async function createCourse() {
  newCourse.busy = true
  const from = cur.value && newCourse.copy ? cid.value : null
  try {
    const c = await api.post<CourseCreated>('/courses', { name: newCourse.name.trim(), with_sample: newCourse.sample, copy_config_from: from })
    await auth.load()
    auth.selectCourse(c.id)
    if (c.configured) toastOk('已创建')
    else toastInfo('已创建，保存设置后学生才能使用')
    Object.assign(newCourse, { open: false, name: '', copy: true, sample: false })
    window.location.reload()                              // 与切换课程一样整页按新课程取数（U9-01）
  } catch (e) { toastError(e) } finally { newCourse.busy = false }
}
// 修改课程名（U4-11）
function startRename() {
  Object.assign(rename, { open: true, name: auth.course?.name || '' })
}
async function saveRename() {
  rename.busy = true
  try {
    await api.patch(`/courses/${cid.value}`, { name: rename.name.trim() })
    await auth.load()
    rename.open = false
    toastOk('已改名')
  } catch (e) { toastError(e) } finally { rename.busy = false }
}
// 按讲义起名（U10-06）：按已开放的讲义内容重新起名，之后导入讲义也跟着讲义走，直到再手动改名
async function autoRename() {
  rename.busy = true
  try {
    await api.patch(`/courses/${cid.value}`, { auto_name: true })
    await auth.load()
    rename.open = false
    toastOk(`已改为《${auth.course?.name || ''}》`)
  } catch (e) { toastError(e) } finally { rename.busy = false }
}

// 归档与恢复（U9-06）：归档的课程在课程列表里收起，学生端不再列出；可以随时恢复
const archived = computed(() => !!auth.course?.archived)
async function setArchived(on: boolean) {
  const name = auth.course?.name || ''
  if (on && !(await confirmAction('学生将看不到这门课，可以随时恢复。', `归档《${name}》？`, '归档', '取消'))) return
  try {
    await api.patch(`/courses/${cid.value}`, { archived: on })
    toastOk(on ? '已归档' : '已恢复')
    if (on) {
      await auth.load()
      const next = auth.me?.courses.find((x) => !x.archived)
      if (next) auth.selectCourse(next.id)
      window.location.reload()
    } else await auth.load()
  } catch (e) { toastError(e) }
}

// 学科与有没有代码（N8-01）：第一份讲义导入后自动填写，可以改；没有代码的课程，学生端不出现代码面板
const subject = reactive({ domain: '', has_code: true, busy: false })
const subjectDirty = computed(() => subject.domain.trim() !== (auth.course?.domain || '') || subject.has_code !== (auth.course?.has_code !== false))
function resetSubject() {
  Object.assign(subject, { domain: auth.course?.domain || '', has_code: auth.course?.has_code !== false })
}
onMounted(resetSubject)
async function saveSubject() {
  subject.busy = true
  try {
    const body: Record<string, unknown> = { has_code: subject.has_code }
    if (subject.domain.trim()) body.domain = subject.domain.trim()
    await api.patch(`/courses/${cid.value}`, body)
    await auth.load()
    resetSubject()
    toastOk('已保存')
  } catch (e) { toastError(e) } finally { subject.busy = false }
}

let timer: number | undefined
const loadingCfg = ref(true)
async function load() {
  loadingCfg.value = true
  models.value = await api.get<ModelRow[]>('/models')
  cur.value = await api.get<CourseConfigView>(`/courses/${cid.value}/config`).catch(() => null)
  hist.value = await api.get<CourseConfigView[]>(`/courses/${cid.value}/config/history`)
  loadingCfg.value = false
  if (cur.value) {
    Object.assign(form, { tutor_model_id: cur.value.tutor_model_id, reviewer_model_id: cur.value.reviewer_model_id,
      embedding_model_id: cur.value.embedding_model_id ?? null, guard_level: cur.value.guard_level,
      note: '', temperature: (cur.value.tutor_params.temperature as number) ?? '' })
    if (cur.value.guard_level === 'off') advanced.value = true
  } else if (chat.value.length) {
    form.tutor_model_id = form.reviewer_model_id = chat.value[0].id
  }
  // 体检进行中时每 5 秒刷新一次进度
  clearTimeout(timer)
  if (cur.value?.tutor_checkup?.running) timer = window.setTimeout(() => load().catch(() => {}), 5000)
}
onMounted(() => load().catch(toastError))
onBeforeUnmount(() => clearTimeout(timer))

const chat = computed(() => models.value.filter((m) => !m.disabled && m.purpose !== 'embedding'))
const embed = computed(() => models.value.filter((m) => !m.disabled && m.purpose === 'embedding'))
const rec = (id: number) => models.value.find((m) => m.id === id)?.latest_checkup
const LEVELS: { value: ConfigLevel; label: string }[] = [
  { value: 'auto', label: '自动' }, { value: 'full', label: '完整核对' }, { value: 'scheduled', label: '按需核对' },
]
const DESC: Record<ConfigLevel, string> = {
  auto: '按体检建议选择',
  full: '每一轮都核对',
  scheduled: '学生坚持或有新说法时核对',
  off: '不核对',
}
const LEVEL_NAME: Record<string, string> = { auto: '自动', full: '完整核对', scheduled: '按需核对', off: '关闭' }
const level = computed({ get: () => (form.guard_level === 'off' ? 'auto' : form.guard_level), set: (v: ConfigLevel) => { form.guard_level = v } })
const tutorChanged = computed(() => !!cur.value && cur.value.tutor_model_id !== form.tutor_model_id)
// 当前所选导师模型的体检状态（已保存的配置给出进度；改选模型时用模型列表中的最近体检）
const state = computed(() => {
  if (cur.value && !tutorChanged.value && cur.value.tutor_checkup) return cur.value.tutor_checkup
  const r = rec(form.tutor_model_id)
  return { latest: r ? { id: r.id, recommendation: r.recommendation, reason: r.reason, finished_at: null } : null, running: null }
})
const effective = computed(() => (form.guard_level !== 'auto' ? form.guard_level : state.value.latest?.recommendation || 'full'))
const mismatch = computed(() => state.value.latest?.recommendation === 'full' && form.guard_level === 'scheduled')

async function save() {
  saving.value = true
  try {
    const params: Record<string, unknown> = {}
    if (form.temperature !== '' && form.temperature !== null) params.temperature = Number(form.temperature)
    const r = await api.put<CourseConfigView>(`/courses/${cid.value}/config`, { tutor_model_id: form.tutor_model_id, reviewer_model_id: form.reviewer_model_id,
      embedding_model_id: form.embedding_model_id, guard_level: form.guard_level, tutor_params: params, note: form.note || null })
    const first = !cur.value
    toastOk(r.checkup_started ? '已保存，正在体检' : '已保存')
    await Promise.all([load(), first ? auth.load() : null])
  } catch (e) { toastError(e) } finally { saving.value = false }
}
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <div class="page-head">
      <div>
        <span class="eyebrow">课程<template v-if="cur"> · 当前设置 <span class="num">v{{ cur.version }}</span></template></span>
        <h1 class="cname">{{ auth.course?.name }}
          <button v-if="!rename.open" class="btn btn-ghost btn-sm" type="button" @click="startRename">改名</button>
          <button v-if="!archived" class="btn btn-ghost btn-sm" type="button" data-test="course-archive" @click="setArchived(true)">归档</button>
        </h1>
      </div>
      <button class="btn btn-ghost btn-sm" type="button" :aria-expanded="newCourse.open" @click="newCourse.open = !newCourse.open">新建课程…</button>
    </div>
    <form v-if="rename.open" class="surface panel row new-course rise" @submit.prevent="saveRename">
      <label class="field grow"><span>课程名</span><input v-model="rename.name" class="input" maxlength="60" required /></label>
      <button class="btn btn-primary" type="submit" :disabled="rename.busy || !rename.name.trim()">保存</button>
      <button class="btn btn-ghost" type="button" :disabled="rename.busy" data-test="course-auto-name" @click="autoRename">按讲义起名</button>
      <button class="btn btn-ghost" type="button" @click="rename.open = false">取消</button>
    </form>
    <form v-if="newCourse.open" class="surface panel new-course nc rise" @submit.prevent="createCourse">
      <div class="row nc-row">
        <label class="field grow"><span>课程名</span><input v-model="newCourse.name" class="input" maxlength="60" required placeholder="如：数据结构（2027 春）" /></label>
        <button class="btn btn-primary" type="submit" :disabled="newCourse.busy || !newCourse.name.trim()">新建</button>
        <button class="btn btn-ghost" type="button" @click="newCourse.open = false">取消</button>
      </div>
      <label v-if="cur" class="sw-row"><input v-model="newCourse.copy" type="checkbox" class="switch" role="switch" />沿用《{{ auth.course?.name }}》的设置</label>
      <label class="sw-row"><input v-model="newCourse.sample" type="checkbox" class="switch" role="switch" />启用示例讲义</label>
    </form>
    <form class="surface panel subject rise" data-test="subject" @submit.prevent="saveSubject">
      <label class="field sub-name"><span>学科</span>
        <input v-model="subject.domain" class="input" maxlength="12" placeholder="导入讲义后自动填写" />
      </label>
      <label class="sw-row"><input v-model="subject.has_code" type="checkbox" class="switch" role="switch" />有编程练习</label>
      <span class="spacer" />
      <Transition name="fade">
        <span v-if="subjectDirty" class="sub-act">
          <button class="btn btn-ghost btn-sm" type="button" @click="resetSubject">还原</button>
          <button class="btn btn-primary btn-sm" type="submit" :disabled="subject.busy">保存</button>
        </span>
      </Transition>
    </form>
    <div v-if="archived" class="notice rise" data-test="course-archived">
      <Icon name="archive" :size="18" />
      <div><b>这门课已归档</b></div>
      <button class="btn btn-tinted btn-sm" type="button" @click="setArchived(false)">恢复</button>
    </div>
    <div v-if="hist.length === 0 && !loadingCfg" class="notice rise" role="alert">
      <Icon name="alert" :size="18" />
      <div><b>保存设置后学生才能使用</b></div>
    </div>
    <div class="grid grid-2">
      <form class="surface panel form rise" @submit.prevent="save">
        <label class="field"><span>导师模型</span>
          <select v-model.number="form.tutor_model_id" class="select">
            <option v-for="m in chat" :key="m.id" :value="m.id">{{ m.name }}{{ m.last_ping_ok === false ? '（连接失败）' : '' }}</option>
          </select>
        </label>
        <div class="rec-line" aria-live="polite">
          <template v-if="state.running">
            <span class="spinner" aria-hidden="true" />
            <span class="muted">体检进行中 <span class="num">{{ state.running.done }}/{{ state.running.total }}</span></span>
            <RouterLink :to="`/teach/settings/checkups/${state.running.id}`" class="small">查看进度</RouterLink>
          </template>
          <template v-else-if="state.latest">
            <span class="dim">体检建议</span>
            <SemTag v-if="state.latest.recommendation" :kind="state.latest.recommendation" :label="LEVEL_NAME[state.latest.recommendation]" />
            <RouterLink :to="`/teach/settings/checkups/${state.latest.id}`" class="small">查看报告</RouterLink>
          </template>
          <span v-else class="dim">尚未体检{{ form.guard_level === 'auto' ? '，保存后自动发起' : '' }}</span>
        </div>
        <label class="field"><span>审稿模型</span>
          <select v-model.number="form.reviewer_model_id" class="select">
            <option v-for="m in chat" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
        </label>
        <label class="field"><span>向量模型</span>
          <select v-model="form.embedding_model_id" class="select">
            <option :value="null">不使用</option>
            <option v-for="m in embed" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
        </label>
        <div class="field"><span>检查强度</span>
          <SegmentedControl v-if="form.guard_level !== 'off'" v-model="level" label="检查强度" :options="LEVELS" />
          <p class="muted small">{{ DESC[form.guard_level] }}</p>
          <p v-if="form.guard_level === 'auto'" class="small">当前生效：<strong>{{ LEVEL_NAME[effective] }}</strong></p>
          <p v-if="mismatch" class="warn small" role="note">该导师模型的体检建议为完整核对。</p>
        </div>
        <details class="adv" :open="advanced" @toggle="advanced = ($event.target as HTMLDetailsElement).open">
          <summary>高级</summary>
          <div class="adv-body">
            <label class="sw-row"><input type="checkbox" role="switch" class="switch" :checked="form.guard_level === 'off'"
                                         @change="form.guard_level = ($event.target as HTMLInputElement).checked ? 'off' : 'auto'" />关闭核对<span class="dim">仅用于对照实验</span></label>
            <div class="grid grid-2">
              <label class="field"><span>导师温度</span><input v-model="form.temperature" class="input num" placeholder="默认" type="number" step="0.1" min="0" max="2" /></label>
              <label class="field"><span>备注</span><input v-model="form.note" class="input" maxlength="200" placeholder="如：试用第二周" /></label>
            </div>
          </div>
        </details>
        <button class="btn btn-primary" type="submit" :disabled="saving || !form.tutor_model_id">{{ saving ? '保存中…' : cur ? '保存为新版本' : '保存设置' }}</button>
      </form>
      <section class="surface panel rise" style="--i: 1">
        <div class="panel-head"><h2>版本历史</h2></div>
        <ol class="hist">
          <li v-for="(h, i) in hist" :key="h.id" class="rise" :style="stagger(i)">
            <span class="ver num">v{{ h.version }}</span>
            <div>
              <div><span class="num">{{ h.tutor_model }}</span> <span class="dim">/ 审稿</span> <span class="num">{{ h.reviewer_model }}</span>
                <template v-if="h.embedding_model"> <span class="dim">/ 向量</span> <span class="num">{{ h.embedding_model }}</span></template>
                <span class="lv">{{ LEVEL_NAME[h.guard_level] }}</span></div>
              <div class="dim">{{ fmtTime(h.created_at) }}<template v-if="h.note"> · {{ h.note }}</template></div>
            </div>
          </li>
        </ol>
        <p v-if="!hist.length" class="empty">还没有配置</p>
      </section>
    </div>
    <section v-if="lectures && lectures.length" class="surface panel rise opens" style="--i: 2" data-test="lecture-scopes">
      <div class="panel-head"><h2>讲义开放给</h2><RouterLink to="/teach/settings/people" class="small">管理班级</RouterLink></div>
      <ul class="op-list">
        <li v-for="l in lectures" :key="l.id">
          <RouterLink :to="`/teach/lectures/${l.id}`" class="op-row">
            <span class="op-title">{{ l.title }}<span v-if="l.status === 'disabled'" class="dim">（已停用）</span></span>
            <span class="op-who" :class="{ closed: scopeEmpty(l.scope) }">{{ scopeLabel(l.scope) }}</span>
            <Icon name="chevron-right" :size="14" class="chev" />
          </RouterLink>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.form { display: grid; gap: 16px; align-content: start; }
.new-course { align-items: flex-end; margin-bottom: 16px; gap: 10px; }
.grow { flex: 1; min-width: 200px; }
.nc { display: grid; gap: 12px; }
.nc-row { align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.nc .sw-row { display: flex; flex-wrap: wrap; }
@media (max-width: 600px) { .nc .sw-row .dim { flex-basis: 100%; margin-left: 52px; } }
.cname { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; overflow-wrap: anywhere; }
.notice { display: flex; gap: 12px; align-items: flex-start; margin-bottom: 16px; padding: 14px 16px; border-radius: var(--r-card);
  background: color-mix(in srgb, var(--pressure) 10%, var(--surface)); color: var(--text); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--pressure) 35%, transparent); }
.notice > :first-child { color: var(--pressure); flex-shrink: 0; margin-top: 2px; }
.notice div { display: grid; gap: 2px; }
.notice span { color: var(--text-muted); font-size: var(--fs-subhead); }
.notice > .btn { margin-left: auto; align-self: center; }
.rec-line { display: flex; gap: 10px; align-items: center; margin-top: -8px; }
.small { font-size: var(--fs-footnote); margin: 0; }
.warn { color: var(--pressure); }
.adv { border-top: 1px solid var(--divider); padding-top: 12px; }
.adv summary { cursor: pointer; font-size: var(--fs-subhead); font-weight: 600; color: var(--text-muted); width: fit-content; }
.adv summary:hover { color: var(--text); }
.adv-body { display: grid; gap: 14px; margin-top: 12px; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.sw-row .dim { font-size: var(--fs-footnote); }
.lv { margin-left: 6px; font-size: var(--fs-footnote); font-weight: 600; color: var(--tint); }
.hist { list-style: none; margin: 0; padding: 0; border-radius: var(--r-card); background: var(--surface-2); overflow: hidden; }
.hist li { display: flex; gap: 14px; align-items: flex-start; padding: 10px 14px; }
.hist li + li { border-top: 1px solid var(--divider); }
.opens { margin-top: 16px; }
.subject { display: flex; align-items: flex-end; gap: 18px; flex-wrap: wrap; margin-bottom: 16px; padding-top: 14px; padding-bottom: 14px; }
.sub-name { width: 220px; max-width: 100%; }
.subject .sw-row { padding-bottom: 8px; }
.subject .spacer { flex: 1; }
.sub-act { display: inline-flex; gap: 8px; padding-bottom: 2px; }
.op-list { list-style: none; margin: 0; padding: 0; border-radius: var(--r-card); background: var(--surface-2); overflow: hidden; }
.op-list li + li { border-top: 1px solid var(--divider); }
.op-row { display: flex; align-items: center; gap: 12px; padding: 11px 14px; color: inherit; text-decoration: none; transition: background 0.15s var(--ease); }
.op-row:hover { background: var(--fill); }
.op-title { flex: 1; min-width: 0; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.op-who { color: var(--text-2); font-size: var(--fs-subhead); flex-shrink: 0; max-width: 50%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.op-who.closed { color: var(--pressure); font-weight: 600; }
.chev { color: var(--text-dim); flex-shrink: 0; }
.ver { font-size: var(--fs-headline); font-weight: 700; color: var(--tint); min-width: 36px; }
</style>
