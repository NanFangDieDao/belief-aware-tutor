<script setup lang="ts">
// 课程详情的“协作教师”一块（第 11 轮 U11-03）：从已有的教师账号里添加或移出；首位教师不能移出。
// 教师账号在“设置 › 教师账号”里生成。
import { computed, onMounted, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { TeacherAccount, TeacherRow } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'

const props = defineProps<{ courseId: number }>()
const auth = useAuth()
const rows = ref<TeacherRow[] | null>(null)
const all = ref<TeacherAccount[]>([])
const pick = ref<number | ''>('')
const busy = ref(false)
async function load() {
  try {
    ;[rows.value, all.value] = await Promise.all([api.get<TeacherRow[]>(`/courses/${props.courseId}/teachers`), api.get<TeacherAccount[]>('/teachers')])
  } catch (e) { toastError(e) }
}
onMounted(load)
const addable = computed(() => all.value.filter((t) => !t.disabled && !rows.value?.some((r) => r.id === t.id)))
const admins = computed(() => new Set(all.value.filter((t) => t.admin).map((t) => t.id)))
async function add() {
  if (pick.value === '') return
  busy.value = true
  try {
    rows.value = await api.post<TeacherRow[]>(`/courses/${props.courseId}/teachers`, { user_id: pick.value })
    toastOk('已添加')
    pick.value = ''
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
    <div class="sec-head"><h2>协作教师</h2></div>
    <div class="surface panel">
      <div v-if="!rows" class="skel-rows"><span v-for="i in 2" :key="i" class="skel" /></div>
      <ul v-else class="t-list">
        <li v-for="(t, i) in rows" :key="t.id" class="t-row">
          <span class="num strong">{{ t.login_name }}</span>
          <span v-if="i === 0" class="tag">首位</span>
          <span v-if="t.id === auth.me?.user.id" class="dim">（你）</span>
          <span class="sp" />
          <span class="dim small">{{ t.disabled ? '已停用' : t.last_login_at ? `最近登录 ${fmtTime(t.last_login_at)}` : '尚未登录' }}</span>
          <button v-if="i > 0 && !admins.has(t.id)" class="icon-btn danger" type="button" :aria-label="`把 ${t.login_name} 移出`" :disabled="busy" @click="remove(t)"><Icon name="xmark" :size="14" /></button>
        </li>
      </ul>
      <div v-if="rows" class="add">
        <select v-model="pick" class="select" aria-label="添加协作教师" data-test="teacher-pick">
          <option value="">{{ addable.length ? '选一位教师…' : '没有可以添加的教师' }}</option>
          <option v-for="t in addable" :key="t.id" :value="t.id">{{ t.login_name }}{{ t.courses.length ? `（${t.courses.map((c) => c.name).join('、')}）` : '' }}</option>
        </select>
        <button class="btn btn-tinted btn-sm" type="button" :disabled="busy || pick === ''" data-test="teacher-add" @click="add">添加</button>
        <RouterLink to="/teach/settings/teachers" class="small">生成教师账号</RouterLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tch { display: grid; gap: 14px; }
.sec-head h2 { margin: 0; }
.t-list { list-style: none; margin: 0; padding: 0; display: grid; }
.t-row { display: flex; align-items: center; gap: 8px; min-height: 42px; }
.t-row + .t-row { border-top: 1px solid var(--divider); }
.strong { font-weight: 600; }
.sp { flex: 1; }
.small { font-size: var(--fs-footnote); }
.tag { height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-caption); font-weight: 600; color: var(--tint); background: color-mix(in srgb, var(--tint) 13%, transparent); }
.icon-btn { width: 30px; height: 30px; display: grid; place-items: center; border: none; border-radius: 8px; background: transparent; color: var(--text-dim); cursor: pointer; }
.icon-btn:hover { background: var(--fill); color: var(--text); }
.icon-btn.danger:hover { color: var(--drift-soft); }
.add { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--divider); }
.add .select { min-width: 200px; max-width: 100%; }
</style>
