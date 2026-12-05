<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import { api } from '@/api/client'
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
async function poll(eid: string) {
  try {
    const res = await fetch(`/api/v1/exports/${eid}`, { credentials: 'same-origin' })
    if (res.status === 200) { state.value = 'done'; return }
    if (res.status >= 400) { state.value = 'idle'; toastError(new Error('导出失败')); return }
  } catch { /* 网络抖动时继续轮询 */ }
  timer = setTimeout(() => poll(eid), 800)
}
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <div class="page-head"><div><h1>数据导出</h1><p>导出轮次、事件与调用记录，供评估分析使用。学生账号会替换为本次导出内一致的随机编号；文件保留 24 小时。</p></div></div>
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
        <li><code>conversations.jsonl</code> 对话：标题、检查强度、所用模型、配置与课程知识版本</li>
        <li><code>turns.jsonl</code> 轮次：学生消息、回复、规划与课程上下文、判别与路由、完整的核对记录</li>
        <li><code>retrievals.jsonl</code> 每轮检索到的讲义片段与是否被引用</li>
        <li><code>events.jsonl</code> 核对事件（改写、更正、讲义未覆盖等）</li>
        <li><code>exercises.jsonl</code> 练习与提交结果</li>
        <li><code>llm_calls.jsonl</code> 模型调用：用途、耗时、令牌数、成败（不含提示词）</li>
        <li><code>kb_versions.jsonl</code> 所涉课程知识版本的知识点快照</li>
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
