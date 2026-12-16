<script setup lang="ts">
// 课程详情的“协作教师”标签（第 11 轮 U11-03；第 12 轮 U12-01）：先是名单，下面一个“添加协作教师…”按钮，弹层里点选；
// 首位教师不能移出。没有可以添加的教师时写“其他教师都已加入”，并给出生成教师账号的入口（在“设置 › 教师账号”里）。
import { computed, onMounted, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import PopOver from '@/components/PopOver.vue'
import { api } from '@/api/client'
import type { TeacherAccount, TeacherRow } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'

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
  <div class="tch" data-test="course-teachers">
    <div class="surface list">
      <div v-if="!rows" class="skel-rows panel"><span v-for="i in 2" :key="i" class="skel" /></div>
      <ul v-else class="t-list">
        <li v-for="(t, i) in rows" :key="t.id" class="t-row">
          <span class="av" aria-hidden="true">{{ t.login_name.slice(0, 1) }}</span>
          <span class="who">
            <span class="num strong">{{ t.login_name }}<span v-if="t.id === auth.me?.user.id" class="dim">（你）</span></span>
            <span class="dim">{{ t.disabled ? '已停用' : t.last_login_at ? `最近登录 ${fmtTime(t.last_login_at)}` : '尚未登录' }}</span>
          </span>
          <span v-if="i === 0" class="pill muted">首位</span>
          <button v-if="i > 0 && !admins.has(t.id)" class="icon-round" type="button" :aria-label="`把 ${t.login_name} 移出`" :disabled="busy" @click="remove(t)"><Icon name="xmark" :size="14" /></button>
        </li>
      </ul>
    </div>
    <div v-if="rows" class="add">
      <PopOver v-if="addable.length" label="添加协作教师" menu :width="280">
        <template #trigger="{ attrs }">
          <button class="btn btn-tinted" type="button" data-test="teacher-add" v-bind="attrs"><Icon name="plus" :size="14" />添加协作教师…</button>
        </template>
        <template #default="{ close }">
          <div class="pop-title">选一位教师</div>
          <button v-for="t in addable" :key="t.id" class="pop-mi" role="menuitem" type="button" :disabled="busy" data-test="teacher-pick" @click="add(t, close)">
            <span class="num">{{ t.login_name }}</span>
            <span v-if="t.courses.length" class="mi-sub">{{ t.courses.length === 1 ? t.courses[0].name : `${t.courses.length} 门课` }}</span>
          </button>
        </template>
      </PopOver>
      <span v-else class="dim">其他教师都已加入</span>
      <RouterLink to="/teach/settings/teachers" class="small">生成教师账号</RouterLink>
    </div>
  </div>
</template>

<style scoped>
.tch { display: grid; gap: 14px; max-width: 720px; }
.list { padding: 4px 18px; }
.t-list { list-style: none; margin: 0; padding: 0; display: grid; }
.t-row { display: flex; align-items: center; gap: 12px; min-height: 60px; }
.t-row + .t-row { border-top: 1px solid var(--divider); }
.av { width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0; background: var(--surface-2); box-shadow: inset 0 0 0 1px var(--border); color: var(--text-2); font-weight: 700; font-size: var(--fs-footnote); }
.who { flex: 1; min-width: 0; display: grid; line-height: 1.35; }
.strong { font-weight: 600; }
.small { font-size: var(--fs-footnote); }
.add { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.mi-sub { margin-left: auto; font-size: var(--fs-caption); opacity: 0.72; max-width: 50%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
