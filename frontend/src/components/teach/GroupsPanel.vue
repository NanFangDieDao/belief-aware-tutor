<script setup lang="ts">
// 班级（第 8 轮 N8-05，DOC-07 6.1；第 11 轮 U11-03 起不属于某门课，全部教师可见）：建班、改名、加减学生、删除。
// 课程与讲义可以按班级开放；学情和对话记录可以按班级看。每个班级写着开放给它的课程。
// 生成学生账号时选的班级会自动收进新学生。删除班级不影响学生账号，只是按这个班开放的课程与讲义对他们不再开放。
import { computed, reactive, ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { GroupRow, GroupsOut } from '@/api/types'
import { confirmAction, toastError, toastOk } from '@/ui'

const props = defineProps<{ data: GroupsOut | null }>()
const emit = defineEmits<{ update: [GroupsOut] }>()
const open = reactive<Record<number, boolean>>({})
const find = reactive<Record<number, string>>({})
const busy = ref(false)
const names = computed(() => new Map((props.data?.students || []).map((s) => [s.id, s.login_name])))

async function run(p: Promise<GroupsOut>, ok?: string) {
  busy.value = true
  try { emit('update', await p); if (ok) toastOk(ok) } catch (e) { toastError(e) } finally { busy.value = false }
}
async function ask(title: string, value = '') {
  try {
    const r = await ElMessageBox.prompt('', title, {
      inputValue: value, confirmButtonText: '好', cancelButtonText: '取消',
      inputValidator: (v: string) => (!!v.trim() && v.trim().length <= 40) || '班级名为 1 至 40 个字',
    })
    return r.value.trim()
  } catch { return null }
}
async function create() {
  const n = await ask('新建班级')
  if (n) await run(api.post<GroupsOut>('/groups', { name: n }), '已新建')
}
async function rename(g: GroupRow) {
  const n = await ask('班级改名', g.name)
  if (n && n !== g.name) await run(api.patch<GroupsOut>(`/groups/${g.id}`, { name: n }), '已改名')
}
async function remove(g: GroupRow) {
  if (!(await confirmAction(g.courses?.length ? `学生账号不受影响；《${g.courses.map((c) => c.name).join('》《')}》对这个班不再开放。` : '学生账号不受影响。', `删除“${g.name}”？`, '删除班级', '取消', true))) return
  await run(api.del<GroupsOut>(`/groups/${g.id}`), '已删除')
}
const addable = (g: GroupRow) => {
  const k = (find[g.id] || '').trim().toLowerCase()
  if (!k) return []
  return (props.data?.students || []).filter((s) => !g.members.includes(s.id) && s.login_name.toLowerCase().includes(k)).slice(0, 6)
}
async function add(g: GroupRow, id: number) {
  find[g.id] = ''
  await run(api.patch<GroupsOut>(`/groups/${g.id}`, { add: [id] }))
}
const drop = (g: GroupRow, id: number) => run(api.patch<GroupsOut>(`/groups/${g.id}`, { remove: [id] }))
</script>

<template>
  <section class="surface panel groups rise" data-test="groups">
    <div class="panel-head">
      <h2>班级</h2>
      <button class="btn btn-ghost btn-sm" type="button" :disabled="busy" data-test="group-new" @click="create"><Icon name="plus" :size="14" />新建班级</button>
    </div>
    <div v-if="!data" class="skel-rows"><span v-for="i in 2" :key="i" class="skel" /></div>
    <p v-else-if="!data.groups.length" class="dim">还没有班级</p>
    <ul v-else class="g-list">
      <li v-for="g in data.groups" :key="g.id">
        <div class="g-row">
          <button class="disc" type="button" :aria-expanded="!!open[g.id]" @click="open[g.id] = !open[g.id]">
            <Icon name="chevron" :size="13" class="caret" :class="{ on: open[g.id] }" />
            <span class="g-name">{{ g.name }}</span><span class="dim num">{{ g.members.length }} 人</span>
            <span class="g-courses" :class="{ none: !g.courses?.length }">{{ g.courses?.length ? `开放了 ${g.courses.map((c) => c.name).join('、')}` : '还没有开放课程' }}</span>
          </button>
          <button class="icon-btn" type="button" :aria-label="`${g.name}：改名`" :disabled="busy" @click="rename(g)"><Icon name="pencil" :size="14" /></button>
          <button class="icon-btn danger" type="button" :aria-label="`删除 ${g.name}`" :disabled="busy" @click="remove(g)"><Icon name="xmark" :size="14" /></button>
        </div>
        <div v-if="open[g.id]" class="members">
          <span v-for="m in g.members" :key="m" class="chip num">{{ names.get(m) || m }}<button type="button" class="x" :aria-label="`把 ${names.get(m)} 移出`" :disabled="busy" @click="drop(g, m)"><Icon name="xmark" :size="11" /></button></span>
          <span class="adder">
            <input v-model="find[g.id]" class="input num" placeholder="加学生：输入账号" :aria-label="`往 ${g.name} 加学生`"
                   @keydown.enter.prevent="addable(g)[0] && add(g, addable(g)[0].id)" />
            <ul v-if="addable(g).length" class="hits"><li v-for="s in addable(g)" :key="s.id"><button type="button" class="num" @click="add(g, s.id)">{{ s.login_name }}</button></li></ul>
          </span>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.groups { margin-bottom: 16px; }
.g-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.g-row { display: flex; align-items: center; gap: 6px; }
.disc { flex: 1; display: flex; align-items: center; gap: 8px; min-height: 36px; border: none; background: none; padding: 0; font: inherit; color: inherit; cursor: pointer; text-align: left; }
.caret { color: var(--text-dim); transition: transform 0.35s var(--spring); }
.caret.on { transform: rotate(90deg); }
.g-name { font-weight: 600; }
.g-courses { margin-left: 6px; color: var(--text-2); font-size: var(--fs-footnote); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
.g-courses.none { color: var(--text-dim); }
.icon-btn { width: 30px; height: 30px; display: grid; place-items: center; border: none; border-radius: 8px; background: transparent; color: var(--text-dim); cursor: pointer; }
.icon-btn:hover { background: var(--fill); color: var(--text); }
.icon-btn.danger:hover { color: var(--drift-soft); }
.members { display: flex; flex-wrap: wrap; gap: 6px; align-items: flex-start; padding: 4px 0 12px 22px; }
.chip { display: inline-flex; align-items: center; gap: 4px; height: 28px; padding: 0 4px 0 10px; border-radius: var(--r-pill); background: var(--fill); font-size: var(--fs-footnote); }
.x { width: 20px; height: 20px; display: grid; place-items: center; border: none; border-radius: 50%; background: transparent; color: var(--text-dim); cursor: pointer; }
.x:hover { background: var(--fill-strong); color: var(--text); }
.adder { position: relative; }
.adder .input { height: 28px; width: 170px; font-size: var(--fs-footnote); }
.hits { position: absolute; z-index: 4; top: calc(100% + 4px); left: 0; list-style: none; margin: 0; padding: 4px; min-width: 170px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-raised); box-shadow: var(--glass-shadow); }
.hits button { width: 100%; height: 30px; text-align: left; padding: 0 10px; border: none; border-radius: 8px; background: transparent; color: var(--text); font: inherit; cursor: pointer; }
.hits button:hover, .hits button:focus-visible { background: var(--tint); color: var(--on-tint); outline: none; }
</style>
