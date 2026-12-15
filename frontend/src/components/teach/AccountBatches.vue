<script setup lang="ts">
// 生成账号与账号批次（DOC-04 6.1；修复 BUG-009；第 11 轮 U11-03 起不挂课程：学生在“学生 › 账号”里生成、选班级，
// 教师在“设置 › 教师账号”里生成、到课程详情里加为协作教师）。邀请码只在生成时返回一次、系统只存哈希，所以本页把这次生成的
// 每一批都保留在列表里（最新的在上），各自可以下载；生成后自动下载 CSV。还有没下载过的批次时，
// 离开页面或关闭窗口前先提醒（accessibility.md › Cognitive 与 alerts.md：不可恢复的损失要先警告）。
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { BatchRow, GroupsOut, InviteBatch, InviteCreated } from '@/api/types'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'

const props = defineProps<{ role: 'student' | 'teacher' }>()
const emit = defineEmits<{ changed: [] }>()
interface Made { data: InviteCreated; role: 'student' | 'teacher'; downloaded: boolean; group: string }
// 学生放进哪个班级：已有班级的 id，或新建（班级名留空时与批次同名）
const form = reactive({ count: props.role === 'student' ? 30 : 1, batch: '', expires: '', group: 'new' as 'new' | number, groupName: '' })
const groups = ref<GroupsOut | null>(null)
async function loadGroups() {
  if (props.role !== 'student') return
  try { groups.value = await api.get<GroupsOut>('/groups') } catch (e) { toastError(e) }
}
onMounted(loadGroups)
const made = ref<Made[]>([])
const lookup = ref('')
const batch = ref<InviteBatch | null>(null)
// 账号批次（U9-07）：列出来点开看，不用记批次名；只列这一种角色的
const batches = ref<BatchRow[] | null>(null)
async function loadBatches() {
  try { batches.value = (await api.get<BatchRow[]>('/invite-batches')).filter((b) => b.role === props.role) } catch (e) { toastError(e); batches.value = [] }
}
onMounted(loadBatches)
async function pick(name: string) {
  if (batch.value?.batch === name) { batch.value = null; return }
  lookup.value = name
  await find()
}
const busy = ref(false)
const ROLE = { student: '学生', teacher: '教师' } as const

async function create() {
  busy.value = true
  try {
    const cls = props.role !== 'student' ? {} : form.group === 'new' ? { group: form.groupName.trim() || form.batch } : { group_id: form.group }
    const gname = props.role !== 'student' ? '' : form.group === 'new' ? form.groupName.trim() || form.batch : groups.value?.groups.find((g) => g.id === form.group)?.name || ''
    const data = await api.post<InviteCreated>('/invite-batches', { role: props.role, count: form.count, batch: form.batch, ...cls,
      expires_at: form.expires ? new Date(form.expires + 'T23:59:59+08:00').toISOString().replace(/\.\d{3}Z$/, 'Z') : null })
    const m = reactive<Made>({ data, role: props.role, downloaded: false, group: gname })
    made.value.unshift(m)
    download(m)
    toastOk(`已生成 ${data.items.length} 个账号`)
    // 下一批要换新的批次名；右侧直接显示刚生成的这一批
    form.batch = ''
    form.groupName = ''
    if (m.role === 'student') await loadGroups()
    lookup.value = data.batch
    await Promise.all([find(), loadBatches()])
    emit('changed')
  } catch (e) { toastError(e) } finally { busy.value = false }
}
function download(m: Made) {
  const csv = 'login_name,role,invite_code\n' + m.data.items.map((x) => `${x.login_name},${m.role},${x.invite_code}`).join('\n') + '\n'
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' }))
  a.download = `invites-${m.data.batch}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  m.downloaded = true
}
const pending = () => made.value.filter((m) => !m.downloaded)
onBeforeRouteLeave(async () => {
  const p = pending()
  if (!p.length) return true
  return confirmAction('离开后就看不到这些邀请码了。', '离开前下载邀请码？', '仍然离开', '留在本页')
})
const onUnload = (e: BeforeUnloadEvent) => { if (pending().length) { e.preventDefault(); e.returnValue = '' } }
onMounted(() => window.addEventListener('beforeunload', onUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', onUnload))

async function find() {
  try { batch.value = await api.get<InviteBatch>(`/invite-batches/${encodeURIComponent(lookup.value)}`) } catch (e) { toastError(e); batch.value = null }
}
async function revoke() {
  if (!batch.value || !(await confirmAction(`批次 ${batch.value.batch} 的账号会立即失效。`, '停用整批账号？', '停用整批', '取消', true))) return
  try {
    const r = await api.post<{ revoked: number }>(`/invite-batches/${encodeURIComponent(batch.value.batch)}/revoke`)
    toastOk(`已停用 ${r.revoked} 个账号`)
    await Promise.all([find(), loadBatches()])
    emit('changed')
  } catch (e) { toastError(e) }
}
</script>

<template>
  <div class="accounts">
    <div class="grid grid-2">
      <form class="surface panel form rise" @submit.prevent="create">
        <h2>生成{{ ROLE[role] }}账号</h2>
        <div class="grid grid-2">
          <label class="field"><span>数量</span><input v-model.number="form.count" class="input num" type="number" min="1" max="200" required /></label>
          <label class="field"><span>批次名</span><input v-model="form.batch" class="input num" required maxlength="40" pattern="[\w\-]+" :placeholder="role === 'student' ? '2026-spring-a' : 'teachers-2026'" /></label>
        </div>
        <label class="field"><span>有效期至（可选）</span><input v-model="form.expires" class="input num" type="date" /></label>
        <div v-if="role === 'student'" class="grid grid-2">
          <label class="field"><span>放进班级</span>
            <select v-model="form.group" class="select" data-test="invite-group">
              <option value="new">新建班级</option>
              <option v-for="g in groups?.groups || []" :key="g.id" :value="g.id">{{ g.name }}（{{ g.members.length }} 人）</option>
            </select>
          </label>
          <label v-if="form.group === 'new'" class="field"><span>班级名</span><input v-model="form.groupName" class="input" maxlength="40" :placeholder="form.batch || '与批次同名'" /></label>
        </div>
        <button class="btn btn-primary" type="submit" :disabled="busy || !form.batch">生成</button>
        <p v-if="made.length" class="dim">邀请码只显示这一次</p>
        <TransitionGroup name="made" tag="div" class="made">
          <div v-for="m in made" :key="m.data.batch" class="created inset">
            <div class="row">
              <strong>批次 <span class="num">{{ m.data.batch }}</span></strong>
              <span class="muted">{{ m.group ? `${m.group} · ` : '' }}{{ ROLE[m.role] }} {{ m.data.items.length }} 个</span>
              <span class="spacer" />
              <span v-if="m.downloaded" class="ok"><Icon name="check" :size="14" />已下载</span>
              <button class="btn btn-ghost btn-sm" type="button" @click="download(m)"><Icon name="download" :size="15" />{{ m.downloaded ? '再次下载' : '下载 CSV' }}</button>
            </div>
            <div class="codes num">
              <span v-for="x in m.data.items.slice(0, 12)" :key="x.login_name">{{ x.login_name }} <span class="muted">{{ x.invite_code }}</span></span>
              <span v-if="m.data.items.length > 12" class="dim">共 {{ m.data.items.length }} 个</span>
            </div>
          </div>
        </TransitionGroup>
      </form>
      <section class="surface panel rise" style="--i: 1">
        <h2>账号批次</h2>
        <div v-if="!batches" class="skel-rows"><span v-for="i in 2" :key="i" class="skel" /></div>
        <p v-else-if="!batches.length" class="dim">还没有生成过账号</p>
        <ul v-else class="b-list" data-test="batches">
          <li v-for="b in batches" :key="b.batch">
            <button class="b-row" type="button" :aria-expanded="batch?.batch === b.batch" @click="pick(b.batch)">
              <Icon name="chevron" :size="13" class="caret" :class="{ on: batch?.batch === b.batch }" />
              <span class="num b-name">{{ b.batch }}</span><span v-if="b.group" class="muted">{{ b.group }}</span>
              <span class="spacer" />
              <span class="muted small num">{{ b.active === b.count ? `${b.count} 个` : `有效 ${b.active} / ${b.count}` }} · {{ fmtTime(b.created_at) }}</span>
            </button>
          </li>
        </ul>
        <template v-if="batch">
          <div class="row"><span class="muted">{{ batch.items.length }} 个账号</span><span class="spacer" /><button class="btn btn-ghost btn-sm btn-danger" type="button" data-test="batch-revoke" @click="revoke">停用整批</button></div>
          <div class="table-wrap">
            <table class="data">
              <thead><tr><th>账号</th><th>状态</th><th>最近登录</th></tr></thead>
              <tbody><tr v-for="x in batch.items" :key="x.login_name"><td class="num">{{ x.login_name }}</td><td :class="x.disabled ? 'off' : 'on'">{{ x.disabled ? '已停用' : '有效' }}</td><td class="num muted">{{ fmtTime(x.last_login_at) }}</td></tr></tbody>
            </table>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.accounts { display: grid; gap: 16px; }
.form { display: grid; gap: 14px; align-content: start; }
.made { display: grid; gap: 10px; }
.created { padding: 12px 14px; display: grid; gap: 8px; }
.ok { display: inline-flex; align-items: center; gap: 4px; color: var(--fix); font-size: var(--fs-footnote); font-weight: 600; }
.made-enter-active { transition: opacity 0.3s var(--ease), transform 0.45s var(--spring); }
.made-enter-from { opacity: 0; transform: translateY(-8px) scale(0.98); }
.made-move { transition: transform 0.45s var(--sheet); }
.codes { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 4px 12px; font-size: var(--fs-subhead); }
.b-list { list-style: none; margin: 10px 0 12px; padding: 0; display: grid; gap: 2px; }
.b-row { width: 100%; display: flex; align-items: center; gap: 8px; min-height: 40px; padding: 0 10px; border: none; border-radius: var(--r-btn);
  background: transparent; color: var(--text); font: inherit; text-align: left; cursor: pointer; transition: background 0.18s var(--ease); }
.b-row:hover { background: var(--fill); }
.b-name { font-weight: 600; }
.caret { transition: transform 0.25s var(--ease); color: var(--text-dim); }
.caret.on { transform: rotate(90deg); }
.off { color: var(--drift-soft); } .on { color: var(--fix); }
</style>
