<script setup lang="ts">
// 课程详情（第 11 轮 U11-03，DOC-07 5.4）：一门课的全部配置在一页里，从上到下分块，左侧一列锚点：
// 概况 · 讲义 · 开放给 · 导师设置 · 协作教师。页首是课程名，末端“归档”。
// 讲义行只显示开放范围，改在讲义页里；班级在“学生 › 班级”里管，这里只放链接（一样东西只有一个家）。
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import Icon from '@/components/Icon.vue'
import CourseConfigPanel from '@/components/teach/CourseConfigPanel.vue'
import CourseLectures from '@/components/teach/CourseLectures.vue'
import CourseTeachers from '@/components/teach/CourseTeachers.vue'
import ScopePicker from '@/components/teach/ScopePicker.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { CourseScopeOut } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { confirmAction, toastError, toastOk } from '@/ui'
import { scopeLabel } from '@/utils/scope'

const auth = useAuth()
const route = useRoute()
const cid = computed(() => Number(route.params.cid))
const course = computed(() => auth.me?.courses.find((c) => c.id === cid.value) ?? null)
const SECTIONS = [
  { id: 'overview', label: '概况' }, { id: 'lectures', label: '讲义' }, { id: 'scope', label: '开放给' },
  { id: 'tutor', label: '导师设置' }, { id: 'teachers', label: '协作教师' },
]

// 概况：改名、按讲义起名（U10-06）、学科与有没有编程练习（N8-01）
const rename = reactive({ open: false, name: '', busy: false })
function startRename() { Object.assign(rename, { open: true, name: course.value?.name || '' }) }
async function saveRename() {
  rename.busy = true
  try {
    await api.patch(`/courses/${cid.value}`, { name: rename.name.trim() })
    await auth.load()
    rename.open = false
    toastOk('已改名')
  } catch (e) { toastError(e) } finally { rename.busy = false }
}
async function autoRename() {
  rename.busy = true
  try {
    await api.patch(`/courses/${cid.value}`, { auto_name: true })
    await auth.load()
    rename.open = false
    toastOk(`已改为《${course.value?.name || ''}》`)
  } catch (e) { toastError(e) } finally { rename.busy = false }
}
const subject = reactive({ domain: '', has_code: true, busy: false })
const subjectDirty = computed(() => subject.domain.trim() !== (course.value?.domain || '') || subject.has_code !== (course.value?.has_code !== false))
function resetSubject() { Object.assign(subject, { domain: course.value?.domain || '', has_code: course.value?.has_code !== false }) }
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

// 归档与恢复（U9-06）：归档的课程在课程页默认不列，学生端看不到；可以随时恢复
async function setArchived(on: boolean) {
  const name = course.value?.name || ''
  if (on && !(await confirmAction('学生将看不到这门课，可以随时恢复。', `归档《${name}》？`, '归档', '取消'))) return
  try {
    await api.patch(`/courses/${cid.value}`, { archived: on })
    await auth.load()
    toastOk(on ? '已归档' : '已恢复')
  } catch (e) { toastError(e) }
}

// 开放给（课程开放范围的唯一入口）
const scope = ref<CourseScopeOut | null>(null)
const editScope = ref(false)
async function loadScope() {
  try { scope.value = await api.get<CourseScopeOut>(`/courses/${cid.value}/scope`) } catch (e) { toastError(e) }
}
function onScope(s: CourseScopeOut | unknown) {
  scope.value = s as CourseScopeOut
  editScope.value = false
  toastOk(scope.value.closed ? '已设为不开放' : `已开放给${scopeLabel(scope.value)}`)
}

// 锚点：滚动时高亮当前一块
const active = ref('overview')
let io: IntersectionObserver | undefined
onMounted(async () => {
  resetSubject()
  await loadScope()
  await nextTick()
  if ('IntersectionObserver' in window) {
    io = new IntersectionObserver((es) => {
      const top = es.filter((e) => e.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
      if (top) active.value = top.target.id
    }, { rootMargin: '-20% 0px -60% 0px' })
    SECTIONS.forEach((x) => { const el = document.getElementById(x.id); if (el) io!.observe(el) })
  }
  const h = route.hash.slice(1)
  if (h) document.getElementById(h)?.scrollIntoView({ block: 'start' })
})
onBeforeUnmount(() => io?.disconnect())
function jump(id: string) {
  active.value = id
  document.getElementById(id)?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' })
}
</script>

<template>
  <div v-if="course" :key="cid" class="page course">
    <div class="page-head">
      <div>
        <span class="eyebrow">课程<template v-if="course.archived"> · 已归档</template></span>
        <h1 v-if="!rename.open" class="cname">{{ course.name }}</h1>
        <form v-else class="rename" @submit.prevent="saveRename">
          <input v-model="rename.name" class="input" maxlength="60" required aria-label="课程名" />
          <button class="btn btn-primary btn-sm" type="submit" :disabled="rename.busy || !rename.name.trim()">保存</button>
          <button class="btn btn-ghost btn-sm" type="button" @click="rename.open = false">取消</button>
        </form>
      </div>
      <ToolbarItems area="trailing">
        <button v-if="!course.archived" class="btn btn-ghost" type="button" data-test="course-archive" @click="setArchived(true)">归档</button>
        <button v-else class="btn btn-tinted" type="button" data-test="course-restore" @click="setArchived(false)">恢复</button>
      </ToolbarItems>
    </div>

    <div class="layout">
      <nav class="anchors" aria-label="本页">
        <button v-for="x in SECTIONS" :key="x.id" type="button" :class="{ on: active === x.id }" :aria-current="active === x.id ? 'true' : undefined" @click="jump(x.id)">{{ x.label }}</button>
      </nav>
      <div class="blocks">
        <section id="overview" class="block">
          <div class="sec-head"><h2>概况</h2></div>
          <div class="surface panel ov">
            <div class="ov-row">
              <span class="k">名称</span>
              <span class="v">{{ course.name }}</span>
              <button class="btn btn-ghost btn-sm" type="button" @click="startRename">改名</button>
              <button class="btn btn-ghost btn-sm" type="button" :disabled="rename.busy" data-test="course-auto-name" @click="autoRename">按讲义起名</button>
            </div>
            <form class="ov-row" data-test="subject" @submit.prevent="saveSubject">
              <label class="k" for="subj">学科</label>
              <input id="subj" v-model="subject.domain" class="input sub" maxlength="12" placeholder="导入讲义后自动填写" />
              <label class="sw-row"><input v-model="subject.has_code" type="checkbox" class="switch" role="switch" />有编程练习</label>
              <span class="sp" />
              <Transition name="fade">
                <span v-if="subjectDirty" class="sub-act">
                  <button class="btn btn-ghost btn-sm" type="button" @click="resetSubject">还原</button>
                  <button class="btn btn-primary btn-sm" type="submit" :disabled="subject.busy">保存</button>
                </span>
              </Transition>
            </form>
          </div>
        </section>

        <section id="lectures" class="block"><CourseLectures /></section>

        <section id="scope" class="block" data-test="course-scope">
          <div class="sec-head">
            <h2>开放给</h2>
            <span v-if="scope && !scope.closed" class="dim num">{{ scope.students }} 名学生</span>
            <span class="sp" />
            <RouterLink to="/teach/students/groups" class="small">管理班级<Icon name="chevron-right" :size="12" /></RouterLink>
          </div>
          <div class="surface panel">
            <div v-if="!scope" class="skel-rows"><span class="skel" /></div>
            <button v-else-if="!editScope" class="scope-now" type="button" data-test="course-scope-edit" @click="editScope = true">
              <span :class="{ closed: scope.closed }">{{ scope.closed ? '不开放' : scopeLabel(scope) }}</span>
              <span class="dim small">{{ scope.closed ? '没学过的学生看不到，学过的只能看' : '' }}</span>
              <span class="sp" /><Icon name="pencil" :size="13" />
            </button>
            <ScopePicker v-else :course-id="cid" :scope="scope" cancel @saved="onScope" @cancel="editScope = false" />
          </div>
        </section>

        <section id="tutor" class="block"><CourseConfigPanel /></section>
        <section id="teachers" class="block"><CourseTeachers :course-id="cid" /></section>
      </div>
    </div>
  </div>
  <div v-else class="page"><p class="empty">没有这门课</p></div>
</template>

<style scoped>
.cname { overflow-wrap: anywhere; }
.rename { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 6px; }
.rename .input { min-width: 240px; font-size: var(--fs-title-3); }
.layout { display: grid; grid-template-columns: 132px minmax(0, 1fr); gap: 28px; align-items: start; }
.anchors { position: sticky; top: 84px; display: grid; gap: 2px; }
.anchors button {
  height: 34px; padding: 0 12px; border: none; border-radius: var(--r-btn); background: transparent; color: var(--text-muted);
  font: inherit; font-size: var(--fs-subhead); text-align: left; cursor: pointer; position: relative;
  transition: background 0.2s var(--ease), color 0.2s var(--ease);
}
.anchors button::before { content: ''; position: absolute; left: 0; top: 9px; bottom: 9px; width: 2px; border-radius: 2px; background: var(--tint); transform: scaleY(0); transition: transform 0.35s var(--spring); }
.anchors button:hover { color: var(--text); background: var(--fill); }
.anchors button.on { color: var(--text); font-weight: 600; }
.anchors button.on::before { transform: scaleY(1); }
.blocks { display: grid; gap: 36px; min-width: 0; }
.block { scroll-margin-top: 84px; display: grid; gap: 14px; }
.sec-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.sec-head h2 { margin: 0; }
.sp { flex: 1; }
.small { font-size: var(--fs-footnote); display: inline-flex; align-items: center; gap: 2px; }
.ov { display: grid; gap: 4px; }
.ov-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; min-height: 46px; }
.ov-row + .ov-row { border-top: 1px solid var(--divider); }
.k { width: 56px; color: var(--text-muted); font-size: var(--fs-subhead); flex-shrink: 0; }
.v { font-weight: 600; }
.sub { width: 200px; max-width: 100%; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.sub-act { display: inline-flex; gap: 8px; }
.scope-now { width: 100%; display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 0 4px; border: none; background: none; font: inherit; color: var(--text); text-align: left; cursor: pointer; border-radius: var(--r-btn); }
.scope-now:hover { background: var(--fill); }
.scope-now > :first-child { font-weight: 600; font-size: var(--fs-headline); }
.scope-now .closed { color: var(--pressure); }
.fade-enter-active, .fade-leave-active { transition: opacity 0.16s var(--ease); }
.fade-enter-from, .fade-leave-to { opacity: 0; }
@media (max-width: 860px) {
  .layout { grid-template-columns: minmax(0, 1fr); gap: 16px; }
  .anchors { position: sticky; top: 64px; z-index: 5; display: flex; gap: 4px; overflow-x: auto; padding: 6px; border-radius: var(--r-pill); background: color-mix(in srgb, var(--surface) 88%, transparent); backdrop-filter: blur(12px); }
  .anchors button { flex-shrink: 0; height: 30px; border-radius: var(--r-pill); }
  .anchors button::before { display: none; }
  .anchors button.on { background: var(--tint-soft); color: var(--accent-text); }
}
@media (prefers-reduced-motion: reduce) { .anchors button::before { transition: none; } }
</style>
