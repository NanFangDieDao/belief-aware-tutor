<script setup lang="ts">
// 课程“开放给”标签的左栏（第 13 轮 R13-16）：直接就是编辑面，不再先写一遍现状再弹出选择。
// 三个选项竖排：全体学生 / 指定班级和学生 / 不开放；选“指定”时下面展开班级勾选和单独加学生。
// 改完即保存（选项立即保存，勾选与加减学生停 0.6 秒后保存），面板头右侧写“保存中…/已保存”。
// “指定”但一个都没勾时先不保存，免得一点开就把课程关掉。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { CourseScopeOut, GroupsOut } from '@/api/types'
import { toastError } from '@/ui'

const props = defineProps<{ courseId: number; scope: CourseScopeOut; roster: GroupsOut | null }>()
const emit = defineEmits<{ saved: [CourseScopeOut] }>()
type Mode = 'all' | 'pick' | 'none'
const mode = ref<Mode>('all')
const groups = ref<Set<number>>(new Set())
const users = ref<Map<number, string>>(new Map())
const q = ref('')
const state = ref<'' | 'saving' | 'saved'>('')
let timer: ReturnType<typeof setTimeout> | undefined
onBeforeUnmount(() => clearTimeout(timer))

function init(s: CourseScopeOut) {
  mode.value = s.all ? 'all' : s.groups.length || s.users.length ? 'pick' : 'none'
  groups.value = new Set(s.groups.map((x) => x.id))
  users.value = new Map(s.users.map((x) => [x.id, x.login_name]))
}
watch(() => props.courseId, () => init(props.scope), { immediate: true })

const picked = computed(() => groups.value.size + users.value.size)
const reach = computed(() => {
  const r = props.roster
  if (!r) return null
  const ids = new Set<number>()
  for (const g of r.groups) if (groups.value.has(g.id)) g.members.forEach((m) => ids.add(m))
  users.value.forEach((_, id) => ids.add(id))
  return ids.size
})
const matches = computed(() => {
  const k = q.value.trim().toLowerCase()
  if (!k || !props.roster) return []
  return props.roster.students.filter((x) => x.login_name.toLowerCase().includes(k) && !users.value.has(x.id)).slice(0, 8)
})

function setMode(m: Mode) {
  if (mode.value === m) return
  mode.value = m
  queue(0)
}
function toggleGroup(id: number) {
  const s = new Set(groups.value)
  if (s.has(id)) s.delete(id)
  else s.add(id)
  groups.value = s
  queue()
}
function addUser(id: number, name: string) {
  users.value = new Map(users.value).set(id, name)
  q.value = ''
  queue()
}
function dropUser(id: number) {
  const m = new Map(users.value)
  m.delete(id)
  users.value = m
  queue()
}
function queue(ms = 600) {
  clearTimeout(timer)
  if (mode.value === 'pick' && !picked.value) { state.value = ''; return }
  timer = setTimeout(save, ms)
}
async function save() {
  state.value = 'saving'
  try {
    const body = mode.value === 'all' ? { mode: 'custom', all: true }
      : mode.value === 'none' ? { mode: 'custom', all: false, groups: [], users: [] }
      : { mode: 'custom', all: false, groups: [...groups.value], users: [...users.value.keys()] }
    emit('saved', await api.put<CourseScopeOut>(`/courses/${props.courseId}/scope`, body))
    state.value = 'saved'
  } catch (e) { state.value = ''; toastError(e) }
}
const OPTS: { value: Mode; label: string }[] = [{ value: 'all', label: '全体学生' }, { value: 'pick', label: '指定班级和学生' }, { value: 'none', label: '不开放' }]
const sub = (m: Mode) => m === 'all' ? (props.roster ? `${props.roster.students.length} 名学生，以后新建的账号也能进入` : '')
  : m === 'pick' ? (mode.value === 'pick' && picked.value ? `已选 ${groups.value.size} 个班级、${users.value.size} 名学生，共 ${reach.value ?? '—'} 人` : '勾选班级，或单独加学生')
  : '学生看不到这门课，学过的只能查看以前的对话'
function onKey(e: KeyboardEvent, i: number) {
  const d = e.key === 'ArrowDown' || e.key === 'ArrowRight' ? 1 : e.key === 'ArrowUp' || e.key === 'ArrowLeft' ? -1 : 0
  if (!d) return
  e.preventDefault()
  const n = OPTS[(i + d + OPTS.length) % OPTS.length]
  setMode(n.value)
  ;((e.currentTarget as HTMLElement).parentElement?.querySelectorAll<HTMLElement>('[role=radio]')[OPTS.indexOf(n)])?.focus()
}
</script>

<template>
  <div class="surface panel ed" data-test="course-scope-editor">
    <div class="panel-head sem-head sem-ink">
      <h2 class="sem-h"><span class="sem-ic"><Icon name="people" :size="13" /></span>开放范围</h2>
      <span class="st" :class="state" aria-live="polite" data-test="scope-status">
        <template v-if="state === 'saving'"><span class="spinner xs" aria-hidden="true" />保存中…</template>
        <template v-else-if="state === 'saved'"><Icon name="check" :size="13" />已保存</template>
      </span>
    </div>
    <div class="opts" role="radiogroup" aria-label="开放给">
      <div v-for="(o, i) in OPTS" :key="o.value" class="opt" :class="[o.value, { on: mode === o.value }]">
        <div class="o-row" role="radio" :aria-checked="mode === o.value" :tabindex="mode === o.value ? 0 : -1" :aria-label="o.label"
             @click="setMode(o.value)" @keydown="onKey($event, i)" @keydown.space.prevent="setMode(o.value)" @keydown.enter.prevent="setMode(o.value)">
          <span class="dot" aria-hidden="true" />
          <span class="o-txt"><span class="o-label">{{ o.label }}</span><span class="o-sub">{{ sub(o.value) }}</span></span>
        </div>
        <div v-if="o.value === 'pick'" class="pick" :class="{ open: mode === 'pick' }" :aria-hidden="mode !== 'pick'">
          <div class="pick-in">
            <div class="p-sec">
              <div class="p-h">班级</div>
              <div v-if="roster && roster.groups.length" class="g-list">
                <label v-for="g in roster.groups" :key="g.id" class="g-row" :class="{ on: groups.has(g.id) }">
                  <input type="checkbox" :checked="groups.has(g.id)" :tabindex="mode === 'pick' ? 0 : -1" data-test="scope-group" @change="toggleGroup(g.id)" />
                  <span class="g-name">{{ g.name }}</span><span class="g-n num">{{ g.members.length }} 人</span>
                </label>
              </div>
              <p v-else-if="roster" class="dim small">还没有班级。<RouterLink to="/teach/students/groups">去建班级</RouterLink></p>
            </div>
            <div class="p-sec">
              <div class="p-h">单独加学生</div>
              <div class="picked">
                <span v-for="[id, name] in users" :key="id" class="u-chip num">{{ name }}<button type="button" class="x" :tabindex="mode === 'pick' ? 0 : -1" :aria-label="`移除 ${name}`" @click="dropUser(id)"><Icon name="xmark" :size="12" /></button></span>
                <input v-model="q" class="input num find" placeholder="输入账号查找" aria-label="查找学生" :tabindex="mode === 'pick' ? 0 : -1" data-test="scope-find"
                       @keydown.enter.prevent="matches[0] && addUser(matches[0].id, matches[0].login_name)" />
              </div>
              <ul v-if="matches.length" class="hits">
                <li v-for="m in matches" :key="m.id"><button type="button" class="num" @click="addUser(m.id, m.login_name)">{{ m.login_name }}</button></li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ed { display: grid; gap: 0; }
.st { display: inline-flex; align-items: center; gap: 5px; font-size: var(--fs-footnote); font-weight: 600; color: var(--ink-text); min-height: 18px; transition: opacity 0.3s var(--ease); }
.st.saved { color: var(--pine-text); }
.spinner.xs { width: 11px; height: 11px; border-width: 1.5px; }
.opts { display: grid; gap: 8px; }
.opt { border-radius: 14px; box-shadow: inset 0 0 0 1px var(--border); transition: box-shadow 0.2s var(--ease), background 0.2s var(--ease); }
.opt.on { background: var(--ink-soft); box-shadow: inset 0 0 0 1.5px color-mix(in srgb, var(--ink) 55%, transparent); }
.opt.none.on { background: var(--surface-2); box-shadow: inset 0 0 0 1.5px var(--border-strong); }
.o-row { display: flex; align-items: flex-start; gap: 12px; padding: 13px 14px; cursor: pointer; border-radius: inherit; }
.o-row:focus-visible { outline-offset: -2px; border-radius: 14px; }
.opt:not(.on):hover { background: var(--fill); }
.dot { width: 18px; height: 18px; border-radius: 50%; flex-shrink: 0; margin-top: 2px; box-shadow: inset 0 0 0 1.5px var(--border-strong); background: var(--surface); transition: box-shadow 0.25s var(--spring); }
.on .dot { box-shadow: inset 0 0 0 5px var(--ink); }
.none.on .dot { box-shadow: inset 0 0 0 5px var(--text-muted); }
.o-txt { display: grid; gap: 2px; min-width: 0; }
.o-label { font-weight: 600; }
.on .o-label { color: var(--ink-text); }
.none.on .o-label { color: var(--text); }
.o-sub { font-size: var(--fs-footnote); color: var(--text-muted); }
.pick { display: grid; grid-template-rows: 0fr; transition: grid-template-rows 0.4s var(--spring-soft); }
.pick.open { grid-template-rows: 1fr; }
.pick-in { overflow: hidden; min-height: 0; }
.p-sec { display: grid; gap: 8px; padding: 0 14px 14px 44px; }
.p-h { font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }
.g-list { display: grid; gap: 2px; border-radius: 12px; background: var(--surface); padding: 4px; box-shadow: inset 0 0 0 1px var(--border); }
.g-row { display: flex; align-items: center; gap: 10px; min-height: 36px; padding: 0 10px; border-radius: 9px; cursor: pointer; font-size: var(--fs-subhead); }
.g-row:hover { background: var(--fill); }
.g-row.on { background: var(--ink-soft); }
.g-row input { width: 16px; height: 16px; accent-color: var(--ink); margin: 0; }
.g-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.g-n { font-size: var(--fs-footnote); color: var(--text-muted); }
.g-row.on .g-n { color: var(--ink-text); font-weight: 600; }
.picked { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.u-chip { display: inline-flex; align-items: center; gap: 2px; height: 28px; padding: 0 4px 0 10px; border-radius: var(--r-pill); background: var(--ink); color: #fbfcfd; font-size: var(--fs-footnote); font-weight: 600; }
.x { width: 20px; height: 20px; display: grid; place-items: center; border: none; border-radius: 50%; background: transparent; color: inherit; cursor: pointer; }
.x:hover { background: rgba(251, 252, 253, 0.18); }
.find { flex: 1; min-width: 140px; height: 32px; background: var(--surface); }
.hits { list-style: none; margin: 0; padding: 4px; display: grid; border-radius: 12px; background: var(--surface-raised); box-shadow: var(--shadow-float), inset 0 0 0 1px var(--border); max-width: 320px; }
.hits button { width: 100%; text-align: left; height: 32px; padding: 0 10px; border: none; border-radius: 8px; background: transparent; color: var(--text); font: inherit; cursor: pointer; }
.hits button:hover, .hits button:focus-visible { background: var(--ink); color: #fbfcfd; outline: none; }
.small { font-size: var(--fs-footnote); margin: 0; }
@media (prefers-reduced-motion: reduce) { .pick, .opt, .dot { transition: none; } }
</style>
