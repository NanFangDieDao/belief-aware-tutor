<script setup lang="ts">
// 处理卡片（DOC-04 6.3、DOC-07 5.0 第 5.3 节）：导师正在工作的时刻。标题前是一滴正在化开的墨，上沿一道墨线往复，
// 步骤逐个打勾（勾被“画”出来）。
// C-020：只列这一轮真正做了的动作，按发生顺序出现——用到讲义（附节名）、运行代码、出练习、写回复、核对、改写。
// 闲聊这类轮次只有“写回复”一步，与标题说的是一件事，这时不列步骤（第 7 轮审查 R7-05）。
import { computed } from 'vue'
import Icon from './Icon.vue'
import type { Stage } from '@/stores/conversation'

const props = defineProps<{ stages: Stage[]; sections?: string[]; attempt?: number; title?: string; slow?: boolean; offline?: boolean }>()
const LABEL: Record<Exclude<Stage, 'queued'>, string> = {
  retrieving: '查阅讲义', run_code: '运行你的代码', exercise: '出练习', drafting: '写回复', checking: '核对讲解', rewriting: '修改回复',
}
const label = (k: Exclude<Stage, 'queued'>) => {
  if (k === 'retrieving' && props.sections?.length) return `查阅讲义：${props.sections.join('、')}`
  if (k === 'rewriting' && props.attempt && props.attempt > 1) return `修改回复（第 ${props.attempt} 次）`
  return LABEL[k]
}
const steps = computed(() => props.stages.filter((k): k is Exclude<Stage, 'queued'> => k !== 'queued' && k in LABEL)
  .map((key) => ({ key, label: label(key) })))
const shown = computed(() => steps.value.length > 1 || (steps.value.length === 1 && steps.value[0].key !== 'drafting'))
const current = computed(() => steps.value.length ? steps.value[steps.value.length - 1].key : null)
</script>

<template>
  <div class="think" role="status" aria-live="polite">
    <div class="edge" aria-hidden="true" />
    <div class="body">
      <div class="head"><span class="ink-mark live" aria-hidden="true" /><span>{{ title || '正在准备回复' }}</span></div>
      <TransitionGroup v-if="shown" tag="ol" name="step" class="steps">
        <li v-for="s in steps" :key="s.key" :class="{ done: current !== s.key, now: current === s.key }">
          <span class="mark" aria-hidden="true"><Icon v-if="current !== s.key" name="check" :size="11" /></span>
          <span class="lbl">{{ s.label }}</span>
          <span v-if="current !== s.key" class="sr-only">（已完成）</span>
          <span v-else class="sr-only">（进行中）</span>
        </li>
      </TransitionGroup>
      <p v-if="offline" class="slow off" role="status">连接断了，正在重连</p>
      <p v-else-if="slow" class="slow">有点慢，再等一下</p>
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
.head { display: flex; align-items: center; gap: 10px; font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 700; color: var(--text); }
.steps { margin-top: 12px !important; }
.lbl { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 新的一步从下方浮起（动作真正发生时才出现） */
.step-enter-active { transition: opacity 0.3s var(--ease-out), transform 0.3s var(--ease-out); }
.step-enter-from { opacity: 0; transform: translateY(6px); }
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
.slow.off { color: var(--pressure); }
@media (prefers-reduced-motion: reduce) { .edge { animation: none; background: var(--tint); opacity: 0.2; } .step-enter-active { transition: none; } }
</style>
