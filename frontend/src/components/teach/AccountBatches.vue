<script setup lang="ts">
// 生成账号与账号批次（DOC-04 6.1；修复 BUG-009；第 11 轮 U11-03 起不挂课程；第 13 轮 U13-04 重排）：
// 上面一条横排的“生成账号”工具条（数量、批次名、放进班级、有效期、生成；窄时换行），下面一张占满宽度的批次表：
// 批次名（过长省略，悬停看全名）、班级（与批次同名时写“同名班级”）、有效/总数（松绿进度条 + 数字）、登录过、创建时间、有效期、操作。
// 全部停用的批次收在最后的“已停用（N）”里，淡显；刚生成的批次排在最上面、淡墨底渐隐，并自动展开邀请码。
// 邀请码只在生成时返回一次、系统只存哈希：本页生成的批次可以再次下载邀请码；还有没下载的批次时，离开前先提醒（alerts.md：不可恢复的损失先警告）。
// 以前的批次“导出名单”只有账号、状态与最近登录。
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { BatchRow, GroupsOut, InviteBatch, InviteCreated } from '@/api/types'
import { confirmAction, fmtDay, fmtTime, toastError, toastOk } from '@/ui'

const props = defineProps<{ role: 'student' | 'teacher' }>()
const emit = defineEmits<{ changed: []; counts: [{ batches: number; active: number }] }>()
const ROLE = { student: '学生', teacher: '教师' } as const
const isStu = computed(() => props.role === 'student')

// ---------------------------------------------------------------- 生成
const form = reactive({ count: props.role === 'student' ? 30 : 1, batch: '', expires: '', group: 'new' as 'new' | number, groupName: '' })
const groups = ref<GroupsOut | null>(null)
async function loadGroups() {
  if (!isStu.value) return
  try { groups.value = await api.get<GroupsOut>('/groups') } catch (e) { toastError(e) }
}
interface Made { data: InviteCreated; downloaded: boolean }
const made = reactive(new Map<string, Made>())
const fresh = ref('')
const busy = ref(false)
async function create() {
  busy.value = true
  try {
    const cls = !isStu.value ? {} : form.group === 'new' ? { group: form.groupName.trim() || form.batch } : { group_id: form.group }
    const data = await api.post<InviteCreated>('/invite-batches', { role: props.role, count: form.count, batch: form.batch, ...cls,
      expires_at: form.expires ? new Date(form.expires + 'T23:59:59+08:00').toISOString().replace(/\.\d{3}Z$/, 'Z') : null })
    const m = reactive<Made>({ data, downloaded: false })
    made.set(data.batch, m)
    download(m)
    form.batch = ''
    form.groupName = ''
    fresh.value = data.batch
    open.value = data.batch
    await Promise.all([loadBatches(), loadGroups()])
    emit('changed')
  } catch (e) { toastError(e) } finally { busy.value = false }
}
function csv(name: string, head: string, lines: string[]) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['﻿' + head + '\n' + lines.join('\n') + '\n'], { type: 'text/csv;charset=utf-8' }))
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function download(m: Made) {
  csv(`invites-${m.data.batch}.csv`, 'login_name,role,invite_code', m.data.items.map((x) => `${x.login_name},${props.role},${x.invite_code}`))
  m.downloaded = true
}
const pending = () => [...made.values()].filter((m) => !m.downloaded)
onBeforeRouteLeave(async () => {
  if (!pending().length) return true
  return confirmAction('离开后就看不到这些邀请码了。', '离开前下载邀请码？', '仍然离开', '留在本页')
})
const onUnload = (e: BeforeUnloadEvent) => { if (pending().length) { e.preventDefault(); e.returnValue = '' } }
onMounted(() => window.addEventListener('beforeunload', onUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', onUnload))

// ---------------------------------------------------------------- 批次
const batches = ref<BatchRow[] | null>(null)
async function loadBatches() {
  try { batches.value = (await api.get<BatchRow[]>('/invite-batches')).filter((b) => b.role === props.role) } catch (e) { toastError(e); batches.value = [] }
}
onMounted(() => { loadBatches(); loadGroups() })
const live = computed(() => (batches.value || []).filter((b) => b.active > 0 || made.has(b.batch)))
// 页头计数（R13-26c）：有效批次数与有效账号数
watch(live, (l) => { if (batches.value) emit('counts', { batches: l.length, active: l.reduce((n, b) => n + b.active, 0) }) }, { immediate: true })
const dead = computed(() => (batches.value || []).filter((b) => b.active === 0 && !made.has(b.batch)))
const showDead = ref(false)
const open = ref('')
const detail = ref<InviteBatch | null>(null)
async function toggle(b: BatchRow) {
  if (open.value === b.batch) { open.value = ''; return }
  open.value = b.batch
  if (!made.has(b.batch)) await fetchDetail(b.batch)
}
async function fetchDetail(name: string) {
  detail.value = null
  try { detail.value = await api.get<InviteBatch>(`/invite-batches/${encodeURIComponent(name)}`) } catch (e) { toastError(e) }
}
async function exportList(b: BatchRow) {
  try {
    const d = await api.get<InviteBatch>(`/invite-batches/${encodeURIComponent(b.batch)}`)
    csv(`accounts-${b.batch}.csv`, 'login_name,status,last_login_at', d.items.map((x) => `${x.login_name},${x.disabled ? 'disabled' : 'active'},${x.last_login_at || ''}`))
  } catch (e) { toastError(e) }
}
async function revoke(b: BatchRow) {
  if (!(await confirmAction(`批次 ${b.batch} 的 ${b.active} 个账号会立即失效。`, '停用整批账号？', '停用整批', '取消', true))) return
  try {
    const r = await api.post<{ revoked: number }>(`/invite-batches/${encodeURIComponent(b.batch)}/revoke`)
    toastOk(`已停用 ${r.revoked} 个账号`)
    if (open.value === b.batch && !made.has(b.batch)) await fetchDetail(b.batch)
    await loadBatches()
    emit('changed')
  } catch (e) { toastError(e) }
}
const cls = (b: BatchRow) => (!b.group ? '—' : b.group === b.batch ? '同名班级' : b.group)
const expiry = (b: BatchRow) => {
  if (!b.expires_at) return { text: '不限期', off: false }
  const t = new Date(b.expires_at).getTime()
  const d = new Date(b.expires_at).toLocaleDateString('zh-CN', { year: 'numeric', month: 'numeric', day: 'numeric' })
  return { text: t < Date.now() ? `${d} 已过期` : `至 ${d}`, off: t < Date.now() }
}
</script>

<template>
  <div class="accounts">
    <form class="surface gen rise" data-test="invite-form" @submit.prevent="create">
      <div class="g-title"><span class="sem-ic sem-ink"><Icon name="plus" :size="13" /></span>生成{{ ROLE[role] }}账号</div>
      <label class="field f-count"><span>数量</span><input v-model.number="form.count" class="input num" type="number" min="1" max="200" required /></label>
      <label class="field f-batch"><span>批次名</span><input v-model="form.batch" class="input num" required maxlength="40" pattern="[\w\-]+" :placeholder="isStu ? '2026-spring-a' : 'teachers-2026'" /></label>
      <label v-if="isStu" class="field f-group"><span>放进班级</span>
        <select v-model="form.group" class="select" data-test="invite-group">
          <option value="new">新建班级</option>
          <option v-for="g in groups?.groups || []" :key="g.id" :value="g.id">{{ g.name }}（{{ g.members.length }} 人）</option>
        </select>
      </label>
      <label v-if="isStu && form.group === 'new'" class="field f-gname"><span>班级名</span><input v-model="form.groupName" class="input" maxlength="40" :placeholder="form.batch || '与批次同名'" /></label>
      <label class="field f-exp"><span>有效期至</span><input v-model="form.expires" class="input num" type="date" /></label>
      <button class="btn btn-primary f-go" type="submit" :disabled="busy || !form.batch">{{ busy ? '生成中…' : '生成' }}</button>
    </form>

    <section class="surface panel bt rise" style="--i: 1" data-test="batches">
      <div class="panel-head sem-head sem-ink">
        <h2 class="sem-h"><span class="sem-ic"><Icon name="people" :size="13" /></span>账号批次<span v-if="batches && !isStu" class="cnt num">{{ live.length }} 批</span></h2>
        <span v-if="pending().length" class="warn-note" role="status">有 {{ pending().length }} 批邀请码还没下载</span>
      </div>
      <div v-if="!batches" class="skel-rows"><span v-for="i in 3" :key="i" class="skel" /></div>
      <p v-else-if="!batches.length" class="empty-in">还没有生成过账号</p>
      <div v-else class="tbl" :class="{ stu: isStu }" role="table" :aria-label="`${ROLE[role]}账号批次`">
        <div class="thead" role="row">
          <span role="columnheader">批次</span>
          <span v-if="isStu" role="columnheader" class="c-grp">班级</span>
          <span role="columnheader">有效 / 总数</span>
          <span role="columnheader" class="c-log">登录过</span>
          <span role="columnheader" class="c-time">创建</span>
          <span role="columnheader" class="c-exp">有效期</span>
          <span role="columnheader" class="c-op"><span class="sr-only">操作</span></span>
        </div>
        <template v-for="b in live" :key="b.batch">
          <div class="trow" :class="{ fresh: b.batch === fresh, open: open === b.batch }" role="row" data-test="batch-row">
            <span class="c-name" role="cell">
              <button class="b-name num" type="button" :title="b.batch" :aria-expanded="open === b.batch" @click="toggle(b)">
                <Icon name="chevron" :size="12" class="caret" />{{ b.batch }}
              </button>
              <span v-if="made.has(b.batch)" class="sem-pill sem-ink new">新</span>
            </span>
            <span v-if="isStu" class="c-grp" role="cell" :title="b.group || ''">{{ cls(b) }}</span>
            <span class="c-act" role="cell">
              <span class="meter" aria-hidden="true"><i :style="{ width: `${(100 * b.active) / Math.max(1, b.count)}%` }" /></span>
              <span class="num"><b>{{ b.active }}</b><span class="dim"> / {{ b.count }}</span></span>
            </span>
            <span class="c-log num" role="cell" :class="{ dim: !b.logged_in }">{{ b.logged_in }}</span>
            <span class="c-time" role="cell" :title="fmtTime(b.created_at)">{{ fmtDay(b.created_at) }}</span>
            <span class="c-exp" role="cell" :class="{ late: expiry(b).off }">{{ expiry(b).text }}</span>
            <span class="c-op" role="cell">
              <button class="btn btn-plain btn-sm" type="button" :aria-expanded="open === b.batch" @click="toggle(b)">{{ open === b.batch ? '收起' : '查看账号' }}</button>
              <button v-if="made.has(b.batch)" class="btn btn-tinted btn-sm" type="button" data-test="batch-download" @click="download(made.get(b.batch)!)"><Icon name="download" :size="14" />{{ made.get(b.batch)!.downloaded ? '再次下载' : '下载邀请码' }}</button>
              <button v-else class="btn btn-plain btn-sm" type="button" @click="exportList(b)">导出名单</button>
              <button v-if="b.active" class="btn btn-plain btn-sm danger" type="button" data-test="batch-revoke" @click="revoke(b)">停用</button>
            </span>
          </div>
          <div v-if="open === b.batch" class="detail" role="row">
            <div role="cell" class="d-in">
              <template v-if="made.has(b.batch)">
                <p class="d-note">邀请码只显示这一次<span v-if="made.get(b.batch)!.downloaded" class="ok"><Icon name="check" :size="13" />已下载</span></p>
                <div class="codes num">
                  <span v-for="x in made.get(b.batch)!.data.items" :key="x.login_name" class="code"><b>{{ x.login_name }}</b>{{ x.invite_code }}</span>
                </div>
              </template>
              <div v-else-if="!detail" class="skel-rows"><span class="skel" /></div>
              <div v-else class="accs num">
                <span v-for="x in detail.items" :key="x.login_name" class="acc" :class="{ off: x.disabled }" :title="x.last_login_at ? `最近登录 ${fmtTime(x.last_login_at)}` : '尚未登录'">
                  <b>{{ x.login_name }}</b><span>{{ x.disabled ? '已停用' : x.last_login_at ? fmtDay(x.last_login_at) : '尚未登录' }}</span>
                </span>
              </div>
            </div>
          </div>
        </template>
        <template v-if="dead.length">
          <button class="dead-toggle" type="button" :aria-expanded="showDead" data-test="batches-dead" @click="showDead = !showDead">
            已停用（{{ dead.length }}）<Icon name="chevron-down" :size="13" class="chev" />
          </button>
          <template v-if="showDead">
            <div v-for="b in dead" :key="b.batch" class="trow dead" role="row">
              <span class="c-name" role="cell"><span class="b-name num plain" :title="b.batch">{{ b.batch }}</span></span>
              <span v-if="isStu" class="c-grp" role="cell">{{ cls(b) }}</span>
              <span class="c-act" role="cell"><span class="num">0<span class="dim"> / {{ b.count }}</span></span></span>
              <span class="c-log num" role="cell">{{ b.logged_in }}</span>
              <span class="c-time" role="cell">{{ fmtDay(b.created_at) }}</span>
              <span class="c-exp" role="cell">已停用</span>
              <span class="c-op" role="cell"><button class="btn btn-plain btn-sm" type="button" @click="exportList(b)">导出名单</button></span>
            </div>
          </template>
        </template>
      </div>
    </section>
  </div>
</template>

<style scoped>
.accounts { display: grid; gap: 16px; }
/* 生成工具条：一行排开，窄时换行；左端是标题 */
.gen { display: flex; flex-wrap: wrap; align-items: flex-end; gap: 12px 14px; padding: 16px 20px; border-radius: var(--r-panel);
  background: linear-gradient(100deg, var(--ink-tint) 0%, var(--ink-soft) 46%, var(--surface) 100%); }
.g-title { flex: 1 0 100%; display: flex; align-items: center; gap: 9px; font-weight: 700; color: var(--ink-text); white-space: nowrap; }
.g-title .sem-ic { background: var(--ink); }
.gen .field { min-width: 0; }
.gen .input, .gen .select { background-color: var(--surface); height: 44px; }
.f-count { width: 88px; }
.f-batch { flex: 1.3 1 150px; max-width: 300px; }
.f-group { flex: 1 1 130px; max-width: 260px; }
.f-gname { flex: 1 1 120px; max-width: 240px; }
.f-exp { width: 168px; }
/* R13-26b：生成按钮与输入框同高、底边对齐；没填好时仍是墨色，只是变淡，不变成一块灰 */
.f-go { min-width: 120px; height: 44px; margin-left: auto; }
.f-go:disabled { background: var(--ink); color: var(--on-tint); opacity: 0.4; box-shadow: none; }
.cnt { margin-left: 4px; font-size: var(--fs-footnote); font-weight: 600; opacity: 0.8; }
.warn-note { font-size: var(--fs-footnote); font-weight: 600; color: var(--ochre-text); background: var(--ochre-soft); padding: 3px 10px; border-radius: var(--r-pill); }
.empty-in { margin: 8px 0 4px; color: var(--text-muted); }
/* 批次表 */
.bt { container-type: inline-size; }
.tbl { display: grid; margin: 0 calc(-1 * var(--pad)) calc(-1 * var(--pad) + 4px); }
.tbl { --cols: minmax(160px, 1.4fr) minmax(160px, 1.2fr) 80px 104px 150px 268px; }
.tbl.stu { --cols: minmax(160px, 1.3fr) minmax(110px, 1fr) minmax(160px, 1.2fr) 80px 104px 150px 268px; }
.thead, .trow { display: grid; grid-template-columns: var(--cols); gap: 14px; align-items: center; padding: 0 var(--pad); }
.thead { min-height: 34px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }
.trow { min-height: 56px; border-top: 1px solid var(--divider); font-size: var(--fs-subhead); }
.trow.open { background: var(--surface-2); }
.trow.fresh { animation: fresh 3s var(--ease) both; }
@keyframes fresh { 0%, 40% { background: var(--ink-tint); } 100% { background: var(--ink-soft); } }
.c-name { display: flex; align-items: center; gap: 8px; min-width: 0; }
.b-name { display: inline-flex; align-items: center; gap: 6px; min-width: 0; max-width: 100%; padding: 0; border: none; background: none; color: var(--text); font: inherit; font-weight: 600; cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; }
.b-name:hover { color: var(--ink-text); }
.b-name.plain { cursor: default; display: block; }
.caret { flex-shrink: 0; color: var(--text-dim); transition: transform 0.25s var(--ease); }
.open .caret { transform: rotate(90deg); color: var(--ink-text); }
.new { flex-shrink: 0; }
.c-grp { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); }
.c-act { display: flex; align-items: center; gap: 10px; }
.meter { flex: 1; max-width: 96px; height: 6px; border-radius: 3px; background: var(--pine-soft); overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: inherit; background: var(--pine); transition: width 0.6s var(--ease); }
.c-act b { color: var(--pine-text); font-weight: 700; }
.c-time, .c-exp { color: var(--text-muted); font-size: var(--fs-footnote); white-space: nowrap; }
.c-exp.late { color: var(--ochre-text); font-weight: 600; }
.c-op { display: flex; justify-content: flex-end; gap: 4px; }
.danger { color: var(--drift-soft); }
.dim { color: var(--text-dim); }
.detail { padding: 0 var(--pad) 16px; background: var(--surface-2); }
.d-in { display: grid; gap: 10px; padding: 12px 14px; border-radius: 12px; background: var(--surface); box-shadow: inset 0 0 0 1px var(--border); }
.d-note { margin: 0; display: flex; align-items: center; gap: 12px; font-size: var(--fs-footnote); font-weight: 600; color: var(--ochre-text); }
.ok { display: inline-flex; align-items: center; gap: 4px; color: var(--pine-text); }
.codes, .accs { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 4px 16px; font-size: var(--fs-subhead); max-height: 280px; overflow: auto; }
.code, .acc { display: flex; gap: 10px; align-items: baseline; padding: 3px 0; }
.code b, .acc b { font-weight: 700; min-width: 4.5em; }
.code { color: var(--ink-text); }
.acc span { font-size: var(--fs-footnote); color: var(--text-muted); }
.acc.off { opacity: 0.5; }
.dead-toggle { justify-self: start; display: inline-flex; align-items: center; gap: 6px; margin: 10px var(--pad) 6px; padding: 4px 8px; border: none; border-radius: 8px; background: none; color: var(--text-muted); font: inherit; font-size: var(--fs-footnote); font-weight: 600; cursor: pointer; }
.dead-toggle:hover { background: var(--fill); color: var(--text); }
.dead-toggle .chev { transition: transform 0.35s var(--spring); }
.dead-toggle[aria-expanded='true'] .chev { transform: rotate(180deg); }
.trow.dead { opacity: 0.55; }
@container (max-width: 1180px) {
  .tbl { --cols: minmax(150px, 1.4fr) minmax(150px, 1.2fr) 80px 150px 268px; }
  .tbl.stu { --cols: minmax(150px, 1.3fr) minmax(100px, 1fr) minmax(150px, 1.2fr) 80px 150px 268px; }
  .c-time { display: none; }
}
@container (max-width: 960px) {
  .tbl { --cols: minmax(140px, 1.4fr) minmax(130px, 1fr) minmax(100px, 0.8fr) 250px; }
  .tbl.stu { --cols: minmax(140px, 1.3fr) minmax(90px, 0.9fr) minmax(130px, 1fr) minmax(100px, 0.8fr) 250px; }
  .c-log, .c-time { display: none; }
}
@container (max-width: 840px) {
  .thead { display: none; }
  .tbl, .tbl.stu { --cols: minmax(0, 1fr) auto; }
  .trow { grid-template-areas: 'name op' 'act act'; padding-block: 8px; gap: 6px 10px; }
  .c-name { grid-area: name; } .c-op { grid-area: op; } .c-act { grid-area: act; }
  .c-grp, .c-log, .c-time, .c-exp { display: none; }
}
@media (prefers-reduced-motion: reduce) { .trow.fresh { animation: none; background: var(--ink-soft); } .caret, .meter i { transition: none; } }
</style>
