<script setup lang="ts">
// 处理卡片（DOC-04 6.3、DOC-07 4.0 第 5.3 节）：界面的标志性时刻。紫青光晕沿卡片边缘缓慢流动，
// 标题旁是三点脉动（MASTER.md › Key Effects：typing indicators），步骤逐个打勾。
// 3.0 的步骤：查阅讲义、运行代码（有代码时）、核对讲解、准备练习（出题时）、整理回复；“重写中”不显示原因。
import { computed } from 'vue'
import Icon from './Icon.vue'
import type { Stage } from '@/stores/conversation'

const props = defineProps<{ stages: Stage[]; hasCode: boolean; attempt?: number; title?: string }>()
const steps = computed(() => {
  const s: { key: Stage; label: string }[] = [{ key: 'retrieving', label: '查阅讲义' }]
  if (props.hasCode || props.stages.includes('run_code')) s.push({ key: 'run_code', label: '运行你的代码' })
  s.push({ key: 'checking', label: '核对讲解' })
  if (props.stages.includes('rewriting')) s.push({ key: 'rewriting', label: props.attempt && props.attempt > 1 ? `重写中（第 ${props.attempt} 次）` : '重写中' })
  if (props.stages.includes('exercise')) s.push({ key: 'exercise', label: '准备练习' })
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
    <div class="edge" aria-hidden="true" />
    <div class="body">
      <div class="head"><span>{{ title || '正在准备回复' }}</span><span class="typing" aria-hidden="true"><i /><i /><i /></span></div>
      <ol class="steps">
        <li v-for="s in steps" :key="s.key" :class="{ done: reached(s.key) && current !== s.key, now: current === s.key }">
          <span class="mark" aria-hidden="true"><Icon v-if="reached(s.key) && current !== s.key" name="check" :size="11" /></span>
          <span>{{ s.label }}</span>
          <span v-if="reached(s.key) && current !== s.key" class="sr-only">（已完成）</span>
          <span v-else-if="current === s.key" class="sr-only">（进行中）</span>
        </li>
      </ol>
    </div>
  </div>
</template>

<style scoped>
.think { position: relative; border-radius: var(--r-card); padding: 1.5px; overflow: hidden; width: min(400px, 100%); background: var(--border); box-shadow: var(--shadow-md); }
.edge { position: absolute; inset: -80%; background: conic-gradient(from 0deg, transparent 0 50%, var(--brand-a) 68%, #6366f1 80%, var(--brand-b) 92%, transparent 100%); animation: spin 3s linear infinite; }
.body { position: relative; border-radius: 10.5px; background: var(--surface); padding: 12px 16px 14px; }
.head { display: flex; align-items: center; gap: 10px; font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 600; color: var(--text); margin-bottom: 10px; }
.steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 7px; font-size: var(--fs-subhead); color: var(--text-muted); }
.steps li { display: flex; align-items: center; gap: 10px; transition: color var(--dur); }
.mark { width: 18px; height: 18px; border-radius: 50%; border: 1.5px solid var(--border-strong); display: grid; place-items: center; transition: background var(--dur), border-color var(--dur); }
.steps li.now { color: var(--text); font-weight: 500; }
.steps li.now .mark { border-color: var(--tint); border-width: 2px; box-shadow: var(--ring); }
.steps li.done .mark { background: var(--tint); border-color: var(--tint); color: var(--on-tint); animation: pop 0.3s var(--spring); }
@media (prefers-reduced-motion: reduce) { .edge { background: var(--brand-grad); inset: 0; } }
</style>
