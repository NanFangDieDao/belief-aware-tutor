<script setup lang="ts">
import { reactive, ref } from 'vue'
import { api } from '@/api/client'
import type { InviteBatch, InviteCreated } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'

const auth = useAuth()
const form = reactive({ role: 'student' as 'student' | 'teacher', count: 30, batch: '', expires: '' })
const created = ref<InviteCreated | null>(null)
const lookup = ref('')
const batch = ref<InviteBatch | null>(null)
const busy = ref(false)

async function create() {
  busy.value = true
  try {
    created.value = await api.post<InviteCreated>('/invites', { role: form.role, course_id: auth.course?.id, count: form.count, batch: form.batch,
      expires_at: form.expires ? new Date(form.expires + 'T23:59:59+08:00').toISOString().replace(/\.\d{3}Z$/, 'Z') : null })
    toastOk(`已生成 ${created.value.items.length} 个账号。邀请码只显示这一次，请立即下载。`)
  } catch (e) { toastError(e) } finally { busy.value = false }
}
function download() {
  if (!created.value) return
  const csv = 'login_name,invite_code\n' + created.value.items.map((x) => `${x.login_name},${x.invite_code}`).join('\n') + '\n'
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' }))
  a.download = `invites-${created.value.batch}.csv`
  a.click()
  URL.revokeObjectURL(a.href)
}
async function find() {
  try { batch.value = await api.get<InviteBatch>('/invites', { batch: lookup.value }) } catch (e) { toastError(e); batch.value = null }
}
async function revoke() {
  if (!batch.value || !(await confirmAction(`作废批次 ${batch.value.batch} 的全部账号？已登录的会话会立即失效。`))) return
  try {
    const r = await api.post<{ revoked: number }>(`/invites/${encodeURIComponent(batch.value.batch)}/revoke`)
    toastOk(`已作废 ${r.revoked} 个账号`)
    await find()
  } catch (e) { toastError(e) }
}
</script>

<template>
  <div class="page">
    <div class="page-head"><div><div class="label">ACCOUNTS</div><h1>账号与邀请码</h1><p>按批次生成匿名账号。邀请码只在生成时显示一次，系统只保存其哈希。</p></div></div>
    <div class="grid grid-2">
      <form class="glass panel form rise" @submit.prevent="create">
        <h2>生成一批账号</h2>
        <div class="grid grid-2">
          <label class="field"><span>角色</span><select v-model="form.role" class="select"><option value="student">学生</option><option value="teacher">教师</option></select></label>
          <label class="field"><span>数量</span><input v-model.number="form.count" class="input num" type="number" min="1" max="200" required /></label>
        </div>
        <div class="grid grid-2">
          <label class="field"><span>批次名</span><input v-model="form.batch" class="input num" required maxlength="40" pattern="[\w\-]+" placeholder="2026-spring-a" /></label>
          <label class="field"><span>有效期至（可选）</span><input v-model="form.expires" class="input num" type="date" /></label>
        </div>
        <button class="btn btn-primary" type="submit" :disabled="busy || !form.batch">生成</button>
        <div v-if="created" class="created inset rise">
          <div class="row"><strong>批次 <span class="num">{{ created.batch }}</span></strong><span class="spacer" /><button class="btn btn-ghost btn-sm" type="button" @click="download">下载 CSV</button></div>
          <div class="codes num">
            <span v-for="x in created.items.slice(0, 12)" :key="x.login_name">{{ x.login_name }} <span class="muted">{{ x.invite_code }}</span></span>
            <span v-if="created.items.length > 12" class="dim">……共 {{ created.items.length }} 个</span>
          </div>
        </div>
      </form>
      <section class="glass panel rise" style="--i: 1">
        <h2>查看批次</h2>
        <form class="row look" @submit.prevent="find">
          <input v-model="lookup" class="input num" placeholder="批次名" required aria-label="批次名" />
          <button class="btn btn-ghost" type="submit">查看</button>
        </form>
        <template v-if="batch">
          <div class="row"><span class="muted">{{ batch.items.length }} 个账号</span><span class="spacer" /><button class="btn btn-ghost btn-sm danger" type="button" @click="revoke">作废整批</button></div>
          <div class="table-wrap">
            <table class="data">
              <thead><tr><th>账号</th><th>角色</th><th>状态</th><th>最近登录</th></tr></thead>
              <tbody><tr v-for="x in batch.items" :key="x.login_name"><td class="num">{{ x.login_name }}</td><td>{{ x.role === 'student' ? '学生' : '教师' }}</td><td :class="x.disabled ? 'off' : 'on'">{{ x.disabled ? '已作废' : '有效' }}</td><td class="num muted">{{ fmtTime(x.last_login_at) }}</td></tr></tbody>
            </table>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.form { display: grid; gap: 14px; align-content: start; }
.created { padding: 12px 14px; display: grid; gap: 8px; }
.codes { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 4px 12px; font-size: 13px; }
.look { margin: 12px 0; flex-wrap: nowrap; }
.danger { color: var(--drift-soft); border-color: rgba(251, 113, 133, 0.35); }
.off { color: var(--drift-soft); } .on { color: var(--accent-a); }
</style>
