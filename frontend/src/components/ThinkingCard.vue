<script setup lang="ts">
// 处理卡片（DOC-04 6.3）：流光描边 + 逐步点亮的步骤列表。学生端只显示中性阶段，“重写中”不显示原因。
import { computed } from 'vue'
import type { Stage } from '@/stores/session'

const props = defineProps<{ stages: Stage[]; hasCode: boolean; attempt?: number }>()
const steps = computed(() => {
  const s: { key: Stage; label: string }[] = []
  if (props.hasCode || props.stages.includes('run_code')) s.push({ key: 'run_code', label: '运行你的代码' })
  s.push({ key: 'checking', label: '核对讲解' })
  if (props.stages.includes('rewriting')) s.push({ key: 'rewriting', label: props.attempt && props.attempt > 1 ? `重写中（第 ${props.attempt} 次）` : '重写中' })
  s.push({ key: 'composing', label: '整理回复' })
  return s
})
const reached = (k: Stage) => props.stages.includes(k)
const current = computed(() => {
  const r = steps.value.filter((x) => reached(x.key))
  return r.length ? r[r.length - 1].key : null
})
</script>

<template>
  <div class="think" role="status" aria-live="polite">
    <div class="ring" aria-hidden="true" />
    <div class="body">
      <div class="head"><span class="pulse-dot" aria-hidden="true" /><span>导师正在准备回复</span></div>
      <ol class="steps">
        <li v-for="s in steps" :key="s.key" :class="{ done: reached(s.key) && current !== s.key, now: current === s.key }">
          <span class="dot" aria-hidden="true" />
          <span :class="{ 'sweep-text': current === s.key }">{{ s.label }}</span>
          <span v-if="reached(s.key) && current !== s.key" class="sr-only">（已完成）</span>
        </li>
      </ol>
    </div>
  </div>
</template>

<style scoped>
.think { position: relative; border-radius: var(--r-card); padding: 1px; overflow: hidden; max-width: 420px; }
.ring { position: absolute; inset: -60%; background: conic-gradient(from 0deg, transparent 0 62%, rgba(94, 234, 212, 0.9) 75%, rgba(167, 139, 250, 0.9) 85%, transparent 95%); animation: spin 2.6s linear infinite; }
.body { position: relative; border-radius: calc(var(--r-card) - 1px); background: #0d1324; padding: 14px 18px 12px; }
.head { display: flex; align-items: center; gap: 10px; font-size: 14px; color: var(--text-2); margin-bottom: 8px; }
.steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; font-size: 13px; color: var(--text-dim); }
.steps li { display: flex; align-items: center; gap: 10px; transition: color 0.3s; }
.dot { width: 8px; height: 8px; border-radius: 50%; border: 1.5px solid currentColor; transition: background 0.3s, border-color 0.3s; }
.steps li.now { color: var(--text); }
.steps li.now .dot { border-color: var(--accent-a); box-shadow: 0 0 10px rgba(94, 234, 212, 0.7); }
.steps li.done { color: var(--text-muted); }
.steps li.done .dot { background: var(--accent-a); border-color: var(--accent-a); }
</style>
