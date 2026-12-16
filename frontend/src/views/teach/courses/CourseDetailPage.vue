<script setup lang="ts">
// 课程详情（第 11 轮 U11-03；第 12 轮 U12-01，DOC-07 5.20 第 5.4 节）：
// 页首是课程名（旁边铅笔就地改名）和一行说明（学科 · 有无编程练习 · 开放给谁），末端“···”菜单放按讲义起名与归档。
// 内容按工具栏中部的四个标签切换：讲义 · 开放给 · 导师设置 · 协作教师（默认讲义），标签记在地址的 # 上，可直接打开与分享。
// 学科与编程练习点说明里的那一段，在弹层里改；班级在“学生 › 班级”里管，这里只放链接（一样东西只有一个家）。
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import PopOver from '@/components/PopOver.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StatTile from '@/components/StatTile.vue'
import CourseConfigPanel from '@/components/teach/CourseConfigPanel.vue'
import CourseLectures from '@/components/teach/CourseLectures.vue'
import CourseTeachers from '@/components/teach/CourseTeachers.vue'
import ScopePicker from '@/components/teach/ScopePicker.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { GroupsOut, CourseScopeOut, LectureOut, LectureSummary, Overview } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { confirmAction, toastError, toastOk } from '@/ui'
import { openTo, scopeLabel, withHeadcount } from '@/utils/scope'

const auth = useAuth()
const route = useRoute()
const router = useRouter()
const cid = computed(() => Number(route.params.cid))
const course = computed(() => auth.me?.courses.find((c) => c.id === cid.value) ?? null)

type Tab = 'lectures' | 'scope' | 'tutor' | 'teachers'
const TABS: { value: Tab; label: string }[] = [
  { value: 'lectures', label: '讲义' }, { value: 'scope', label: '开放给' }, { value: 'tutor', label: '导师设置' }, { value: 'teachers', label: '协作教师' },
]
const tab = computed<Tab>(() => (TABS.find((t) => `#${t.value}` === route.hash)?.value ?? 'lectures'))
function setTab(t: Tab) { router.replace({ hash: t === 'lectures' ? '' : `#${t}` }) }

// 改名（铅笔就地改）与按讲义起名（U10-06，在 ··· 菜单里）
const rename = reactive({ open: false, name: '', busy: false })
const nameInput = ref<HTMLInputElement>()
async function startRename() {
  Object.assign(rename, { open: true, name: course.value?.name || '' })
  await nextTick()
  nameInput.value?.select()
}
async function saveRename() {
  const name = rename.name.trim()
  if (!name || name === course.value?.name) { rename.open = false; return }
  rename.busy = true
  try {
    await api.patch(`/courses/${cid.value}`, { name })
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

// 学科与有没有编程练习（N8-01）
const subject = reactive({ domain: '', has_code: true, busy: false })
function resetSubject() { Object.assign(subject, { domain: course.value?.domain || '', has_code: course.value?.has_code !== false }) }
const subjectDirty = computed(() => subject.domain.trim() !== (course.value?.domain || '') || subject.has_code !== (course.value?.has_code !== false))
async function saveSubject(close: () => void) {
  subject.busy = true
  try {
    const body: Record<string, unknown> = { has_code: subject.has_code }
    if (subject.domain.trim()) body.domain = subject.domain.trim()
    await api.patch(`/courses/${cid.value}`, body)
    await auth.load()
    resetSubject()
    close()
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
const roster = ref<GroupsOut | null>(null)
async function loadScope() {
  try {
    ;[scope.value, roster.value] = await Promise.all([api.get<CourseScopeOut>(`/courses/${cid.value}/scope`), api.get<GroupsOut>('/groups')])
  } catch (e) { toastError(e) }
}
// 右栏名单（U13-03）：开放给的班级（人数与账号）和单独开放的学生；开放给全体时列出全部班级和不在班级里的学生
const ROSTER_MAX = 24
const roll = computed(() => {
  const sc = scope.value, r = roster.value
  if (!sc || !r || sc.closed) return null
  const name = new Map(r.students.map((x) => [x.id, x.login_name]))
  const names = (ids: number[]) => ids.map((i) => name.get(i)).filter((x): x is string => !!x).sort()
  const groups = (sc.all ? r.groups : r.groups.filter((g) => sc.groups.some((x) => x.id === g.id)))
    .map((g) => ({ id: g.id, name: g.name, members: names(g.members) }))
  const inGroup = new Set(r.groups.flatMap((g) => g.members))
  const single = sc.all ? names(r.students.map((x) => x.id).filter((i) => !inGroup.has(i))) : sc.users.map((u) => u.login_name).sort()
  return { groups, single, singleTitle: sc.all ? '不在班级里的学生' : '单独开放' }
})
function onScope(s: CourseScopeOut | unknown) {
  scope.value = s as CourseScopeOut
  editScope.value = false
  toastOk(scope.value.closed ? '已设为不开放' : openTo(scopeLabel(scope.value), '已开放给'))
}
const scopeLine = computed(() => (scope.value && !scope.value.closed ? openTo(withHeadcount(scopeLabel(scope.value), scope.value.students)) : ''))

// 墨带上的关键数字（第 13 轮 U13-02）：能进入的学生（墨蓝）· 近 7 天对话（青）· 已生效条目（松绿）· 待确认（赭）
const week = ref<Overview | null>(null)
const lecs = ref<LectureOut[] | null>(null)
async function loadKpi() {
  const iso = (d: Date) => new Date(d.getTime() + 8 * 3600e3).toISOString().slice(0, 10)
  const to = new Date()
  try {
    ;[week.value, lecs.value] = await Promise.all([
      api.get<Overview>(`/courses/${cid.value}/insights/overview`, { from: iso(new Date(to.getTime() - 6 * 86400e3)), to: iso(to) }),
      api.get<LectureOut[]>(`/courses/${cid.value}/lectures`),
    ])
  } catch (e) { toastError(e) }
}
const sums = computed(() => {
  if (!lecs.value) return null
  let eff = 0, pend = 0, pendLectures = 0
  for (const l of lecs.value) {
    const s = (l.current?.summary || null) as LectureSummary | null
    if (!s || l.status === 'disabled') continue
    eff += s.verified_exec + s.verified_source + (s.confirmed || 0)
    const p = s.pending + s.misconceptions_pending
    pend += p
    if (p) pendLectures++
  }
  return { eff, pend, pendLectures, n: lecs.value.filter((l) => l.status !== 'disabled').length }
})
const weekSpark = (k: 'students' | 'conversations') => week.value?.trend.map((d) => d[k])

onMounted(() => { resetSubject(); loadScope(); loadKpi() })
watch(cid, () => { rename.open = false; editScope.value = false; resetSubject(); loadScope(); loadKpi() })
</script>

<template>
  <div v-if="course" :key="cid" class="page course">
    <PageBand class="c-band">
      <template #title>
        <div class="title-row">
          <template v-if="!rename.open">
            <h1 class="cname">{{ course.name }}</h1>
            <button class="icon-round pen" type="button" aria-label="改名" data-test="course-rename" @click="startRename"><Icon name="pencil" :size="15" /></button>
          </template>
          <form v-else class="rename" @submit.prevent="saveRename" @keydown.esc="rename.open = false">
            <input ref="nameInput" v-model="rename.name" class="input name-input" maxlength="60" required aria-label="课程名" />
            <button class="btn btn-tinted btn-sm" type="submit" :disabled="rename.busy || !rename.name.trim()">完成</button>
            <button class="btn btn-plain btn-sm" type="button" @click="rename.open = false">取消</button>
          </form>
        </div>
      </template>
      <template #sub>
        <div class="desc">
          <PopOver label="学科与练习" :width="320">
            <template #trigger="{ attrs }">
              <button class="desc-btn first" type="button" data-test="subject-edit" v-bind="attrs">
                {{ course.domain || '未设学科' }} · {{ course.has_code !== false ? '有编程练习' : '没有编程练习' }}<Icon name="chevron-down" :size="12" />
              </button>
            </template>
            <template #default="{ close }">
              <form class="subject" data-test="subject" @submit.prevent="saveSubject(close)">
                <label class="field"><span>学科</span><input v-model="subject.domain" class="input" maxlength="12" placeholder="导入讲义后自动填写" /></label>
                <label class="sw-row"><input v-model="subject.has_code" type="checkbox" class="switch" role="switch" />有编程练习</label>
                <div class="sub-act">
                  <button class="btn btn-plain btn-sm" type="button" @click="resetSubject(); close()">取消</button>
                  <button class="btn btn-primary btn-sm" type="submit" :disabled="subject.busy || !subjectDirty">保存</button>
                </div>
              </form>
            </template>
          </PopOver>
          <span class="dot" aria-hidden="true">·</span>
          <button class="desc-btn" type="button" data-test="course-scope-line" @click="setTab('scope')">
            <span v-if="!scope" class="skel s-skel" />
            <span v-else-if="scope.closed" class="pill muted">不开放</span>
            <span v-else>{{ scopeLine }}</span>
          </button>
          <span v-if="course.archived" class="pill muted">已归档</span>
        </div>
      </template>
      <template #actions>
        <PopOver label="课程操作" menu align="end">
          <template #trigger="{ attrs }">
            <button class="icon-round more" type="button" aria-label="更多" data-test="course-more" v-bind="attrs"><Icon name="more" :size="20" /></button>
          </template>
          <template #default="{ close }">
            <button class="pop-mi" role="menuitem" type="button" :disabled="rename.busy" data-test="course-auto-name" @click="close(); autoRename()"><Icon name="sparkle" :size="15" />按讲义起名</button>
            <button class="pop-mi" role="menuitem" type="button" @click="close(); startRename()"><Icon name="pencil" :size="15" />改名</button>
            <div class="pop-sep" role="separator" />
            <button v-if="!course.archived" class="pop-mi" role="menuitem" type="button" data-test="course-archive" @click="close(); setArchived(true)"><Icon name="archive" :size="15" />归档…</button>
            <button v-else class="pop-mi" role="menuitem" type="button" data-test="course-restore" @click="close(); setArchived(false)"><Icon name="restore" :size="15" />恢复</button>
          </template>
        </PopOver>
      </template>
      <StatTile band tone="ink" label="学生" icon="person" :value="scope ? (scope.closed ? 0 : scope.students) : null" :hint="scope ? (scope.closed ? '不开放' : '开放中') : ''" :index="0" />
      <StatTile band tone="teal" label="近 7 天对话" icon="bubble" :value="week?.total.conversations" :spark="weekSpark('conversations')" :hint="week ? `${week.total.students} 人参与 · ${week.total.turns} 轮` : ''" :index="1" />
      <StatTile band tone="pine" label="已生效条目" icon="check" :value="sums?.eff" :hint="sums ? `${sums.n} 份讲义` : ''" :index="2" />
      <StatTile band tone="ochre" label="待确认" icon="question" :value="sums?.pend" :hint="sums ? `${sums.pendLectures} 份讲义` : ''" :index="3" />
    </PageBand>

    <ToolbarItems area="center">
      <SegmentedControl :model-value="tab" label="课程" tabs :options="TABS" @update:model-value="setTab" />
    </ToolbarItems>

    <Transition name="tab" mode="out-in">
      <div :key="tab" class="tabpanel" role="tabpanel" :aria-label="TABS.find((t) => t.value === tab)?.label">
        <CourseLectures v-if="tab === 'lectures'" />

        <section v-else-if="tab === 'scope'" class="scope" data-test="course-scope">
          <div class="surface panel s-now">
            <div class="panel-head sem-head sem-ink">
              <h2 class="sem-h"><span class="sem-ic"><Icon name="people" :size="13" /></span>开放范围</h2>
            </div>
            <div v-if="!scope" class="skel-rows"><span class="skel" /></div>
            <div v-else-if="!editScope" class="scope-now">
              <div class="k">现在开放给</div>
              <div class="v">{{ scope.closed ? '不开放' : scopeLabel(scope) }}</div>
              <div class="big num" :class="{ off: scope.closed }"><b>{{ scope.closed ? 0 : scope.students }}</b> 名学生能进入</div>
              <p v-if="scope.closed" class="dim">学生看不到这门课，学过的学生只能查看以前的对话</p>
              <button class="btn btn-tinted" type="button" data-test="course-scope-edit" @click="editScope = true">修改开放范围…</button>
            </div>
            <ScopePicker v-else :course-id="cid" :scope="scope" cancel @saved="onScope" @cancel="editScope = false" />
          </div>
          <div class="surface panel s-roll" data-test="course-roster">
            <div class="panel-head sem-head sem-ink">
              <h2 class="sem-h"><span class="sem-ic"><Icon name="person" :size="13" /></span>名单<span v-if="scope && !scope.closed" class="cnt num">{{ scope.students }} 人</span></h2>
              <RouterLink to="/teach/students/groups" class="small">管理班级</RouterLink>
            </div>
            <div v-if="!scope || (!scope.closed && !roll)" class="skel-rows"><span v-for="i in 3" :key="i" class="skel" /></div>
            <p v-else-if="!roll" class="empty-in">不开放时没有名单</p>
            <template v-else>
              <div v-for="g in roll.groups" :key="g.id" class="r-grp">
                <div class="r-h"><span class="r-name">{{ g.name }}</span><span class="r-n num">{{ g.members.length }} 人</span></div>
                <div v-if="g.members.length" class="r-chips">
                  <span v-for="m in g.members.slice(0, ROSTER_MAX)" :key="m" class="r-chip num">{{ m }}</span>
                  <span v-if="g.members.length > ROSTER_MAX" class="r-more num">另 {{ g.members.length - ROSTER_MAX }} 人</span>
                </div>
                <p v-else class="dim small">班级里还没有学生</p>
              </div>
              <div v-if="roll.single.length" class="r-grp">
                <div class="r-h"><span class="r-name">{{ roll.singleTitle }}</span><span class="r-n num">{{ roll.single.length }} 人</span></div>
                <div class="r-chips">
                  <span v-for="m in roll.single.slice(0, ROSTER_MAX)" :key="m" class="r-chip num">{{ m }}</span>
                  <span v-if="roll.single.length > ROSTER_MAX" class="r-more num">另 {{ roll.single.length - ROSTER_MAX }} 人</span>
                </div>
              </div>
              <p v-if="!roll.groups.length && !roll.single.length" class="empty-in">还没有学生账号</p>
            </template>
          </div>
        </section>

        <CourseConfigPanel v-else-if="tab === 'tutor'" />
        <CourseTeachers v-else :course-id="cid" />
      </div>
    </Transition>
  </div>
  <div v-else class="page"><p class="empty">没有这门课</p></div>
</template>

<style scoped>
.title-row { display: flex; align-items: center; gap: 6px; min-height: 44px; }
.cname { overflow-wrap: anywhere; min-width: 0; }
.pen { opacity: 0; transition: opacity var(--dur-fast), background var(--dur-fast), color var(--dur-fast); }
.title-row:hover .pen, .pen:focus-visible { opacity: 1; }
@media (hover: none) { .pen { opacity: 1; } }
.sp { flex: 1; }
.rename { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; flex: 1; min-width: 0; }
.name-input { max-width: 460px; font-size: var(--fs-title-3); font-weight: 700; font-family: var(--font-display); }
.desc { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; color: var(--text-muted); font-size: var(--fs-callout); }
.desc-btn { display: inline-flex; align-items: center; gap: 4px; min-height: 30px; padding: 0 8px; border: none; border-radius: 8px; background: transparent; color: var(--text-muted); font: inherit; cursor: pointer; transition: background var(--dur-fast), color var(--dur-fast); }
.desc-btn.first { margin-left: -8px; }
/* 窄屏：学科与开放范围各占一行，不留悬空的分隔点（W12-06） */
@media (max-width: 560px) { .desc { flex-direction: column; align-items: flex-start; gap: 0; } .desc .dot { display: none; } .desc > .desc-btn, .desc > :deep(.desc-btn) { margin-left: -8px; } }
.desc-btn:hover, .desc-btn[aria-expanded='true'] { background: var(--fill-strong); color: var(--text); }
.dot { color: var(--text-dim); }
.s-skel { width: 140px; height: 14px; }
.subject { display: grid; gap: 14px; padding: 10px 10px 6px; }
.sw-row { display: inline-flex; align-items: center; gap: 10px; font-size: var(--fs-callout); cursor: pointer; }
.sub-act { display: flex; justify-content: flex-end; gap: 8px; }
.tabpanel { min-width: 0; }
/* 窄窗口时标签条与“上传讲义…”留在页内（ToolbarItems），彼此留出间距 */
.course :deep(.tb-items.inline) { margin-bottom: 14px; }
.course :deep(.tb-items.inline .seg) { width: 100%; }
.scope { display: grid; grid-template-columns: minmax(300px, 0.85fr) minmax(0, 1.6fr); gap: 18px; align-items: start; }
@media (max-width: 1000px) { .scope { grid-template-columns: minmax(0, 1fr); } }
.scope-now { display: grid; gap: 4px; justify-items: start; }
.scope-now .k { font-size: var(--fs-footnote); color: var(--text-muted); }
.scope-now .v { font-family: var(--font-display); font-size: var(--fs-title-2); font-weight: 700; letter-spacing: -0.01em; }
.scope-now .big { margin-top: 6px; font-size: var(--fs-callout); color: var(--text-2); }
.scope-now .big b { font-size: 2rem; font-weight: 700; color: var(--ink-text); margin-right: 4px; letter-spacing: -0.02em; }
.scope-now .big.off b { color: var(--text-dim); }
.scope-now .dim { margin: 2px 0 0; font-size: var(--fs-footnote); }
.scope-now .btn { margin-top: 14px; }
.cnt { margin-left: 4px; font-size: var(--fs-footnote); font-weight: 600; opacity: 0.8; }
.small { font-size: var(--fs-footnote); }
.empty-in { margin: 8px 0 4px; color: var(--text-muted); }
.r-grp { display: grid; gap: 8px; padding: 12px 0; }
.r-grp + .r-grp { border-top: 1px solid var(--divider); }
.r-h { display: flex; align-items: baseline; gap: 10px; }
.r-name { font-weight: 600; }
.r-n { font-size: var(--fs-footnote); font-weight: 600; color: var(--ink-text); }
.r-chips { display: flex; flex-wrap: wrap; gap: 6px; }
.r-chip { padding: 2px 10px; border-radius: var(--r-pill); background: var(--ink-soft); color: var(--ink-text); font-size: var(--fs-footnote); font-weight: 600; }
.r-more { padding: 2px 6px; font-size: var(--fs-footnote); color: var(--text-muted); }
.tab-enter-active { transition: opacity 0.2s var(--ease), transform 0.35s var(--spring-soft); }
.tab-leave-active { transition: opacity 0.1s var(--ease-in); }
.tab-enter-from { opacity: 0; transform: translateY(6px); }
.tab-leave-to { opacity: 0; }
@media (prefers-reduced-motion: reduce) { .tab-enter-active, .tab-leave-active { transition: none; } .tab-enter-from { transform: none; } }
</style>
