<script setup lang="ts">
// 处理卡片（DOC-04 6.3、DOC-07 5.0 第 5.3 节）：导师正在工作的时刻。标题前是一滴正在化开的墨，上沿一道墨线往复，
// 步骤逐个打勾（勾被“画”出来）。
// 3.0 的步骤：查阅讲义、运行代码（有代码时）、核对讲解、准备练习（出题时）、整理回复；“重写中”不显示原因。
import { computed } from 'vue'
import Icon from './Icon.vue'
import type { Stage } from '@/stores/conversation'

const props = defineProps<{ stages: Stage[]; hasCode: boolean; attempt?: number; title?: string; slow?: boolean }>()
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
      <div class="head"><span class="ink-mark live" aria-hidden="true" /><span>{{ title || '正在准备回复' }}</span></div>
      <ol class="steps">
        <li v-for="s in steps" :key="s.key" :class="{ done: reached(s.key) && current !== s.key, now: current === s.key }">
          <span class="mark" aria-hidden="true"><Icon v-if="reached(s.key) && current !== s.key" name="check" :size="11" /></span>
          <span>{{ s.label }}</span>
          <span v-if="reached(s.key) && current !== s.key" class="sr-only">（已完成）</span>
          <span v-else-if="current === s.key" class="sr-only">（进行中）</span>
        </li>
      </ol>
      <p v-if="slow" class="slow">模型响应较慢，还在等待。超过一分半仍没有回复会自动结束，届时可以重发。</p>
    </div>
  </div>
</template>

<style scoped>
/* 一张浮起的纸片：标题前是正在化开的墨滴（全页唯一的持续动画），完成的步骤打勾时勾被画出来 */
.think { position: relative; width: min(400px, 100%); border-radius: var(--r-card); background: var(--surface); box-shadow: var(--shadow-card), var(--shadow-md); padding: 14px 18px 16px; overflow: hidden; }
/* 一道墨色细线沿卡片上沿往复，表示仍在进行 */
.edge { position: absolute; left: 0; right: 0; top: 0; height: 2px; background: linear-gradient(90deg, transparent, var(--tint) 50%, transparent); background-size: 40% 100%; background-repeat: no-repeat; animation: sweep 1.8s var(--ease) infinite; opacity: 0.6; }
@keyframes sweep { from { background-position: -60% 0; } to { background-position: 160% 0; } }
.body { position: relative; }
.head { display: flex; align-items: center; gap: 10px; font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 700; color: var(--text); margin-bottom: 12px; }
.head .ink-mark { width: 16px; height: 16px; }
.steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; font-size: var(--fs-subhead); color: var(--text-muted); }
.steps li { display: flex; align-items: center; gap: 10px; transition: color var(--dur); }
.mark { width: 18px; height: 18px; border-radius: 50%; border: 1.5px solid var(--border-strong); display: grid; place-items: center; transition: background var(--dur), border-color var(--dur); }
.mark :deep(svg) { stroke-dasharray: 24; --len: 24; animation: draw 0.4s var(--ease-out) 0.12s backwards; }
.steps li.now { color: var(--text); font-weight: 600; }
.steps li.now .mark { border-color: var(--tint); border-width: 2px; box-shadow: var(--ring); }
.steps li.done .mark { background: var(--tint); border-color: var(--tint); color: var(--on-tint); animation: pop 0.35s var(--spring); }
/* 等待过久时的说明（U4-04） */
.slow { margin: 12px 0 0; font-size: var(--fs-footnote); color: var(--text-muted); animation: rise 0.4s var(--ease-out); }
@media (prefers-reduced-motion: reduce) { .edge { animation: none; background: var(--tint); opacity: 0.2; } }
</style>
