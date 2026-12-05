<script setup lang="ts">
// 导入进度（DOC-07 3.0 第 5 节；progress-indicators.md › Best practices）：
// 解析阶段不知道总数时用不确定的横条，知道章节总数后改为确定进度；下方一行写正在做的具体事情，不写“处理中”。
// 横条本身是 progressbar，读屏读出当前步骤文字。
import { computed } from 'vue'

const props = defineProps<{ done: number; total: number; step: string; compact?: boolean }>()
const known = computed(() => props.total > 0)
const pct = computed(() => (known.value ? Math.min(100, (props.done / props.total) * 100) : 0))
</script>

<template>
  <div class="ip" :class="{ compact }">
    <div class="bar" role="progressbar" :aria-valuemin="0" :aria-valuemax="known ? total : undefined" :aria-valuenow="known ? done : undefined" :aria-valuetext="step">
      <span v-if="known" class="fill" :style="{ width: `${pct}%` }" />
      <span v-else class="sweep" />
    </div>
    <p class="step"><span>{{ step }}</span><span v-if="known" class="num muted">{{ done }}/{{ total }}</span></p>
  </div>
</template>

<style scoped>
.ip { display: grid; gap: 6px; min-width: 0; }
.bar { position: relative; height: 6px; border-radius: 3px; background: var(--fill-strong); overflow: hidden; }
.compact .bar { height: 4px; }
.fill { position: absolute; inset: 0 auto 0 0; border-radius: inherit; background: linear-gradient(90deg, color-mix(in srgb, var(--tint) 60%, var(--surface)), var(--tint)); transition: width 0.6s var(--ease-out); }
.sweep { position: absolute; top: 0; bottom: 0; width: 32%; border-radius: inherit; background: linear-gradient(90deg, transparent, var(--tint), transparent); animation: sweep 1.4s var(--ease) infinite; }
@keyframes sweep { from { left: -32%; } to { left: 100%; } }
.step { display: flex; gap: 8px; justify-content: space-between; margin: 0; font-size: var(--fs-footnote); color: var(--text-2); min-width: 0; }
.step span:first-child { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* 减少动态效果：不确定状态改为静止的半透明满条 */
@media (prefers-reduced-motion: reduce) { .sweep { animation: none; left: 0; width: 100%; opacity: 0.35; } .fill { transition: none; } }
</style>
