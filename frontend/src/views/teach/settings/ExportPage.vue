<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import { api, ApiError } from '@/api/client'
import { useAuth } from '@/stores/auth'
import { toastError } from '@/ui'

const auth = useAuth()
const since = ref('')
const until = ref('')
const state = ref<'idle' | 'running' | 'done'>('idle')
const href = ref('')
let timer: ReturnType<typeof setTimeout> | null = null
onBeforeUnmount(() => timer && clearTimeout(timer))
const toUtc = (d: string, end = false) => (d ? new Date(`${d}T${end ? '23:59:59' : '00:00:00'}+08:00`).toISOString().replace(/\.\d{3}Z$/, 'Z') : null)

async function start() {
  try {
    const r = await api.post<{ export_id: string; download: string }>('/exports', {
      course_id: auth.course?.id, since: toUtc(since.value), until: toUtc(until.value, true) })
    state.value = 'running'
    href.value = r.download
    poll(r.export_id)
  } catch (e) { toastError(e) }
}
async function poll(eid: string, delay = 800) {
  try {
    const res = await fetch(`/api/v1/exports/${eid}`, { credentials: 'same-origin' })
    if (res.status === 200) { state.value = 'done'; return }
    // 服务给出的错误（导出失败、服务中途重启后“请重新导出”，U11-02f）照实提示；代理在重启时回的 502 等不带错误体，继续等
    const body = res.status >= 400 ? await res.json().catch(() => null) : null
    if (body?.error) {
      state.value = 'idle'
      toastError(new ApiError(res.status, body.error))
      return
    }
    delay = res.status >= 400 ? Math.min(10000, delay * 2) : 800
  } catch { delay = Math.min(10000, delay * 2) }      // 网络断开、服务重启中：静默退避后继续
  timer = setTimeout(() => poll(eid, delay), delay)
}
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <div class="page-head"><div><h1>数据导出</h1><p>文件保留 24 小时</p></div></div>
    <section class="surface panel form rise">
      <div class="grid grid-3">
        <label class="field"><span>课程</span><input class="input" :value="auth.course?.name ?? ''" readonly /></label>
        <label class="field"><span>起始日期（可选）</span><input v-model="since" class="input num" type="date" /></label>
        <label class="field"><span>截止日期（可选）</span><input v-model="until" class="input num" type="date" /></label>
      </div>
      <div class="row">
        <button class="btn btn-primary" type="button" :disabled="state === 'running'" @click="start">{{ state === 'running' ? '生成中…' : '生成导出文件' }}</button>
        <span v-if="state === 'running'" class="row muted"><span class="spinner" />正在打包</span>
        <a v-if="state === 'done'" class="btn btn-ghost" :href="href" download><Icon name="download" :size="16" />下载 zip</a>
      </div>
      <ul class="files muted">
        <li><code>conversations.jsonl</code> 对话</li>
        <li><code>turns.jsonl</code> 轮次</li>
        <li><code>retrievals.jsonl</code> 讲义片段</li>
        <li><code>events.jsonl</code> 核对记录</li>
        <li><code>exercises.jsonl</code> 练习</li>
        <li><code>llm_calls.jsonl</code> 模型调用</li>
        <li><code>kb_versions.jsonl</code> 知识点</li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.form { display: grid; gap: 18px; max-width: 880px; }
.files { margin: 0; padding: 0; list-style: none; border-radius: var(--r-card); background: var(--surface-2); font-size: var(--fs-subhead); }
.files li { padding: 10px 14px; }
.files li + li { border-top: 1px solid var(--divider); }
code { color: var(--text); font-weight: 600; margin-right: 8px; }
</style>
