<script setup lang="ts">
// 开放给谁（第 8 轮 N8-05，DOC-07 5.4）：全体学生 / 选班级 / 选学生 / 不开放（U10-08）。选班级与选学生可以同时用；
// 都不选也是不开放。保存后立即生效：不开放的讲义学生看不到，已有的对话也不再从它查阅。
// 第 11 轮 U11-03：课程与讲义共用。讲义多一项“随课程”（新导入的默认），下面写课程现在开放给谁；讲义没有“全体学生”（就是随课程，W11-04）。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import { api } from '@/api/client'
import type { CourseScopeOut, GroupsOut, LectureScope } from '@/api/types'
import { toastError } from '@/ui'

type Scope = LectureScope | CourseScopeOut
const props = defineProps<{ lectureId?: number; courseId?: number; scope: Scope; cancel?: boolean }>()
const emit = defineEmits<{ saved: [Scope]; cancel: [] }>()
const isLecture = computed(() => props.lectureId !== undefined)
const courseLine = computed(() => ('course' in props.scope && props.scope.course) || null)
type Mode = 'course' | 'all' | 'groups' | 'users' | 'none'
const mode = ref<Mode>('all')
const OPTS = computed(() => [
  ...(isLecture.value ? [{ value: 'course', label: '随课程' }] : []),
  ...(isLecture.value ? [] : [{ value: 'all', label: '全体学生' }]), { value: 'groups', label: '选班级' }, { value: 'users', label: '选学生' }, { value: 'none', label: '不开放' },
])
const groups = ref<Set<number>>(new Set())
const users = ref<Map<number, string>>(new Map())
const data = ref<GroupsOut | null>(null)
const q = ref('')
const saving = ref(false)

// 还没开放时不预选任何一项（U9-02）：先给“开放给全体学生”，另可选班级或学生
const unopened = computed(() => isLecture.value && 'mode' in props.scope && props.scope.mode === 'custom'
  && !props.scope.all && !props.scope.groups.length && !props.scope.users.length && !props.scope.closed)
const choosing = ref(false)
function reset() {
  const s = props.scope
  choosing.value = false
  mode.value = 'mode' in s && s.mode === 'course' ? 'course'
    : s.all ? (isLecture.value ? 'course' : 'all') : s.groups.length ? 'groups' : s.users.length ? 'users' : unopened.value ? 'groups' : 'none'
  groups.value = new Set(s.groups.map((x) => x.id))
  users.value = new Map(s.users.map((x) => [x.id, x.login_name]))
}
watch(() => props.scope, reset, { immediate: true })
onMounted(async () => {
  try { data.value = await api.get<GroupsOut>('/groups') } catch (e) { toastError(e) }
})

const matches = computed(() => {
  const k = q.value.trim().toLowerCase()
  if (!k || !data.value) return []
  return data.value.students.filter((x) => x.login_name.toLowerCase().includes(k) && !users.value.has(x.id)).slice(0, 8)
})
function toggleGroup(id: number) {
  const s = new Set(groups.value)
  if (s.has(id)) s.delete(id)
  else s.add(id)
  groups.value = s
}
function addUser(id: number, name: string) {
  users.value = new Map(users.value).set(id, name)
  q.value = ''
}
function dropUser(id: number) {
  const m = new Map(users.value)
  m.delete(id)
  users.value = m
}
const reach = computed(() => {
  if (!data.value || mode.value === 'course') return null
  if (mode.value === 'all') return isLecture.value ? null : data.value.students.length
  if (mode.value === 'none') return 0
  const ids = new Set<number>()
  for (const g of data.value.groups) if (groups.value.has(g.id)) g.members.forEach((m) => ids.add(m))
  users.value.forEach((_, id) => ids.add(id))
  return ids.size
})
function openAll() {
  mode.value = isLecture.value ? 'course' : 'all'
  save()
}
async function save() {
  saving.value = true
  try {
    const body = mode.value === 'course' ? { mode: 'course' }
      : mode.value === 'all' ? { mode: 'custom', all: true }
      : mode.value === 'none' ? { mode: 'custom', all: false, groups: [], users: [] }
      : { mode: 'custom', all: false, groups: [...groups.value], users: [...users.value.keys()] }
    const url = isLecture.value ? `/lectures/${props.lectureId}/scope` : `/courses/${props.courseId}/scope`
    const r = await api.put<Scope>(url, body)
    emit('saved', r)
  } catch (e) { toastError(e) } finally { saving.value = false }
}
</script>

<template>
  <div v-if="unopened && !choosing" class="scope quick" data-test="scope-picker">
    <span class="dim">还没有开放给学生</span>
    <span class="sp" />
    <button v-if="cancel" class="btn btn-plain" type="button" :disabled="saving" @click="emit('cancel')">取消</button>
    <button class="btn btn-ghost" type="button" data-test="scope-choose" :disabled="saving" @click="choosing = true">选班级或学生…</button>
    <button class="btn btn-primary" type="button" data-test="scope-all" :disabled="saving" @click="openAll">{{ saving ? '正在开放…' : isLecture ? '随课程开放' : '开放给全体学生' }}</button>
  </div>
  <div v-else class="scope" data-test="scope-picker">
    <SegmentedControl v-model="mode" label="开放给" :options="OPTS" />
    <Transition name="fade" mode="out-in">
      <div v-if="mode === 'course'" key="c" class="pane">
        <p class="follow" data-test="scope-follow">课程现在开放给<b :class="{ closed: courseLine?.closed }">{{ courseLine?.label || '—' }}</b>
          <RouterLink v-if="courseId" :to="`/teach/courses/${courseId}#scope`" class="small">改课程的开放范围</RouterLink></p>
      </div>
      <div v-else-if="mode === 'groups'" key="g" class="pane">
        <div v-if="data && data.groups.length" class="chips" role="group" aria-label="班级">
          <button v-for="g in data.groups" :key="g.id" class="chip" type="button" :aria-pressed="groups.has(g.id)" data-test="scope-group" @click="toggleGroup(g.id)">
            <Icon v-if="groups.has(g.id)" name="check" :size="13" />{{ g.name }}<span class="n num">{{ g.members.length }}</span>
          </button>
        </div>
        <p v-else-if="data" class="dim">还没有班级。<RouterLink to="/teach/students/groups">去建班级</RouterLink></p>
        <p v-if="users.size" class="also dim">另加 {{ users.size }} 名学生</p>
      </div>
      <div v-else-if="mode === 'users'" key="u" class="pane">
        <div class="picked">
          <span v-for="[id, name] in users" :key="id" class="chip on num">{{ name }}<button type="button" class="x" :aria-label="`移除 ${name}`" @click="dropUser(id)"><Icon name="xmark" :size="12" /></button></span>
          <input v-model="q" class="input num find" placeholder="输入账号查找" aria-label="查找学生" data-test="scope-find" @keydown.enter.prevent="matches[0] && addUser(matches[0].id, matches[0].login_name)" />
        </div>
        <ul v-if="matches.length" class="hits">
          <li v-for="m in matches" :key="m.id"><button type="button" class="num" @click="addUser(m.id, m.login_name)">{{ m.login_name }}</button></li>
        </ul>
        <p v-if="groups.size" class="also dim">另含 {{ groups.size }} 个班级</p>
      </div>
    </Transition>
    <div class="foot">
      <span class="dim">{{ mode === 'none' ? (isLecture ? '学生看不到这份讲义' : '') : reach ? `${reach} 名学生可以用` : '' }}</span>
      <span class="sp" />
      <button v-if="cancel || choosing" class="btn btn-plain" type="button" :disabled="saving" @click="choosing ? reset() : emit('cancel')">取消</button>
      <button class="btn btn-primary" type="button" data-test="scope-save" :disabled="saving" @click="save">{{ saving ? '正在保存…' : '保存' }}</button>
    </div>
  </div>
</template>

<style scoped>
.scope { display: grid; gap: 14px; }
.scope.quick { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.scope.quick .sp { flex: 1; }
.scope > :first-child { max-width: 440px; }
.pane { display: grid; gap: 10px; min-height: 40px; }
.chips, .picked { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.chip {
  display: inline-flex; align-items: center; gap: 6px; height: 32px; padding: 0 12px; border: 1px solid var(--border); border-radius: var(--r-pill);
  background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-subhead); cursor: pointer;
  transition: background 0.18s var(--ease), border-color 0.18s var(--ease), color 0.18s var(--ease), transform 0.35s var(--spring);
}
.chip:hover { border-color: var(--border-strong); }
.chip:active { transform: scale(0.96); }
.chip[aria-pressed='true'], .chip.on { background: var(--tint-soft); border-color: color-mix(in srgb, var(--tint) 40%, transparent); color: var(--accent-text); }
.chip .n { font-size: var(--fs-caption); color: var(--text-dim); }
.chip.on { cursor: default; padding-right: 6px; }
.x { width: 20px; height: 20px; display: grid; place-items: center; border: none; border-radius: 50%; background: transparent; color: inherit; cursor: pointer; }
.x:hover { background: color-mix(in srgb, var(--tint) 16%, transparent); }
.find { flex: 1; min-width: 160px; height: 32px; }
.hits { list-style: none; margin: 0; padding: 4px; display: grid; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-raised); max-width: 320px; }
.hits button { width: 100%; text-align: left; height: 32px; padding: 0 10px; border: none; border-radius: 8px; background: transparent; color: var(--text); font: inherit; cursor: pointer; }
.hits button:hover, .hits button:focus-visible { background: var(--tint); color: var(--on-tint); outline: none; }
.also { margin: 0; font-size: var(--fs-footnote); }
.follow { margin: 0; display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; color: var(--text-2); }
.follow b { color: var(--text); font-weight: 600; }
.follow b.closed { color: var(--pressure); }
.small { font-size: var(--fs-footnote); }
.foot { display: flex; align-items: center; gap: 10px; }
.foot .sp { flex: 1; }
.fade-enter-active, .fade-leave-active { transition: opacity 0.16s var(--ease); }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
