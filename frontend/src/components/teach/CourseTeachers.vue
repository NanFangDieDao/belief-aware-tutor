<script setup lang="ts">
// 课程详情的“协作教师”标签（第 11 轮 U11-03；第 12 轮 U12-01）：先是名单，下面一个“添加协作教师…”按钮，弹层里点选；
// 首位教师不能移出。没有可以添加的教师时写“其他教师都已加入”，并给出生成教师账号的入口（在“设置 › 教师账号”里）。
// 第 13 轮 U13-03：占满宽度的表（账号、最近登录、身份、加入时间、操作），表头是墨蓝淡底的分组标题，添加按钮放在标题右侧。
import { computed, onMounted, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import PopOver from '@/components/PopOver.vue'
import { api } from '@/api/client'
import type { TeacherAccount, TeacherRow } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtDay, fmtTime, toastError, toastOk } from '@/ui'

const props = defineProps<{ courseId: number }>()
const auth = useAuth()
const rows = ref<TeacherRow[] | null>(null)
const all = ref<TeacherAccount[]>([])
const busy = ref(false)
async function load() {
  try {
    ;[rows.value, all.value] = await Promise.all([api.get<TeacherRow[]>(`/courses/${props.courseId}/teachers`), api.get<TeacherAccount[]>('/teachers')])
  } catch (e) { toastError(e) }
}
onMounted(load)
const addable = computed(() => all.value.filter((t) => !t.disabled && !rows.value?.some((r) => r.id === t.id)))
const admins = computed(() => new Set(all.value.filter((t) => t.admin).map((t) => t.id)))
const role = (t: TeacherRow, i: number) => (i === 0 ? '首位教师' : admins.value.has(t.id) ? '管理教师' : '协作教师')
async function add(t: TeacherAccount, close: () => void) {
  busy.value = true
  try {
    rows.value = await api.post<TeacherRow[]>(`/courses/${props.courseId}/teachers`, { user_id: t.id })
    close()
    toastOk(`已添加 ${t.login_name}`)
  } catch (e) { toastError(e) } finally { busy.value = false }
}
async function remove(t: TeacherRow) {
  if (!(await confirmAction('账号照常可用，只是不再管理这门课。', `把 ${t.login_name} 移出这门课？`, '移出', '取消', true))) return
  busy.value = true
  try {
    rows.value = await api.del<TeacherRow[]>(`/courses/${props.courseId}/teachers/${t.id}`)
    toastOk('已移出')
  } catch (e) { toastError(e) } finally { busy.value = false }
}
</script>

<template>
  <div class="tch surface panel" data-test="course-teachers">
    <div class="panel-head sem-head sem-ink">
      <h2 class="sem-h"><span class="sem-ic"><Icon name="people" :size="13" /></span>协作教师<span v-if="rows" class="cnt num">{{ rows.length }} 位</span></h2>
      <div v-if="rows" class="add">
        <RouterLink to="/teach/settings/teachers" class="small">生成教师账号</RouterLink>
        <PopOver v-if="addable.length" label="添加协作教师" menu :width="280">
          <template #trigger="{ attrs }">
            <button class="btn btn-tinted btn-sm" type="button" data-test="teacher-add" v-bind="attrs"><Icon name="plus" :size="14" />添加协作教师…</button>
          </template>
          <template #default="{ close }">
            <div class="pop-title">选一位教师</div>
            <button v-for="t in addable" :key="t.id" class="pop-mi" role="menuitem" type="button" :disabled="busy" data-test="teacher-pick" @click="add(t, close)">
              <span class="num">{{ t.login_name }}</span>
              <span v-if="t.courses.length" class="mi-sub">{{ t.courses.length === 1 ? t.courses[0].name : `${t.courses.length} 门课` }}</span>
            </button>
          </template>
        </PopOver>
        <span v-else title="其他教师都已加入这门课" data-test="teacher-add-none"><button class="btn btn-tinted btn-sm" type="button" disabled aria-label="添加协作教师（其他教师都已加入这门课）"><Icon name="plus" :size="14" />添加协作教师…</button></span>
      </div>
    </div>
    <div v-if="!rows" class="skel-rows"><span v-for="i in 2" :key="i" class="skel" /></div>
    <div v-else class="tbl" role="table" aria-label="协作教师">
      <div class="thead" role="row">
        <span role="columnheader">账号</span><span role="columnheader">最近登录</span><span role="columnheader">身份</span>
        <span role="columnheader" class="c-join">加入这门课</span><span role="columnheader" class="c-op"><span class="sr-only">操作</span></span>
      </div>
      <div v-for="(t, i) in rows" :key="t.id" class="trow" role="row">
        <span class="who" role="cell">
          <span class="av" :class="{ me: t.id === auth.me?.user.id }" aria-hidden="true">{{ t.login_name.slice(0, 1) }}</span>
          <span class="num strong">{{ t.login_name }}</span><span v-if="t.id === auth.me?.user.id" class="dim">（你）</span>
        </span>
        <span role="cell" class="dim" :title="t.last_login_at ? fmtTime(t.last_login_at) : ''">{{ t.disabled ? '已停用' : t.last_login_at ? fmtDay(t.last_login_at) : '尚未登录' }}</span>
        <span role="cell"><span class="pill" :class="{ muted: i > 0 && !admins.has(t.id) }">{{ role(t, i) }}</span></span>
        <span role="cell" class="dim c-join">{{ fmtDay(t.joined_at) }}</span>
        <span role="cell" class="c-op">
          <button v-if="i > 0 && !admins.has(t.id)" class="btn btn-plain btn-sm" type="button" :aria-label="`把 ${t.login_name} 移出`" :disabled="busy" @click="remove(t)">移出</button>
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tch { display: grid; gap: 0; container-type: inline-size; }
.cnt { margin-left: 4px; font-size: var(--fs-footnote); font-weight: 600; color: var(--ink-text); opacity: 0.8; }
.add { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-left: auto; }
.small { font-size: var(--fs-footnote); }
.tbl { display: grid; margin: 4px calc(-1 * var(--pad)) 0; }
.thead, .trow { display: grid; grid-template-columns: minmax(180px, 1.6fr) minmax(110px, 1fr) minmax(110px, 1fr) minmax(110px, 1fr) 96px; gap: 16px; align-items: center; padding: 0 var(--pad); }
.thead { min-height: 34px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }
.trow { min-height: 58px; border-top: 1px solid var(--divider); }
.who { display: inline-flex; align-items: center; gap: 10px; min-width: 0; }
.av { width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0; background: var(--ink-soft); color: var(--ink-text); font-weight: 700; font-size: var(--fs-footnote); }
.av.me { background: var(--ink); color: #fbfcfd; }
.strong { font-weight: 600; }
.c-op { justify-self: end; }
.mi-sub { margin-left: auto; font-size: var(--fs-caption); opacity: 0.72; max-width: 50%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@container (max-width: 640px) {
  .thead { display: none; }
  .thead, .trow { grid-template-columns: minmax(0, 1fr) auto auto; }
  .trow > :nth-child(2), .c-join { display: none; }
}
</style>
