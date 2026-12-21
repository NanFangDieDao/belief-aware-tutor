<script setup lang="ts">
// 图表提示框（第 15 轮 R15-05）：跟随指针，放在图表容器里；靠右边时翻到指针左侧。内容是一两句话加数值。
defineProps<{ show: boolean; x: number; y: number; flip?: boolean; below?: boolean }>()
</script>

<template>
  <Transition name="tip">
    <div v-if="show" class="chart-tip" :class="{ flip, below }" :style="{ left: `${x}px`, top: `${y}px` }" role="status" aria-live="polite">
      <slot />
    </div>
  </Transition>
</template>

<style scoped>
.chart-tip {
  position: absolute; z-index: 5; pointer-events: none; width: max-content; max-width: 260px;
  transform: translate(14px, calc(-100% - 10px));
  padding: 9px 12px; border-radius: 12px; background: var(--surface-raised); color: var(--text);
  box-shadow: 0 0 0 1px var(--divider), 0 10px 28px -12px rgba(17, 26, 46, 0.35);
  font-size: var(--fs-footnote); line-height: 1.5;
  transition: left 0.12s var(--ease-out), top 0.12s var(--ease-out);
}
.chart-tip.flip { transform: translate(calc(-100% - 14px), calc(-100% - 10px)); }
/* 靠近页面顶部时放到指针下方，免得被顶栏挡住 */
.chart-tip.below { transform: translate(14px, 18px); }
.chart-tip.flip.below { transform: translate(calc(-100% - 14px), 18px); }
.chart-tip :deep(b) { font-weight: 600; }
.chart-tip :deep(.t) { display: block; font-weight: 600; margin-bottom: 2px; }
.chart-tip :deep(.m) { color: var(--text-muted); }
.chart-tip :deep(.ln) { display: block; }
.chart-tip :deep(.kv) { display: flex; justify-content: space-between; gap: 16px; }
.chart-tip :deep(.kv b) { font-variant-numeric: tabular-nums; }
.chart-tip :deep(.warn) { color: var(--ochre-text); }
.tip-enter-active { transition: opacity 0.14s var(--ease); }
.tip-leave-active { transition: opacity 0.1s var(--ease-in); }
.tip-enter-from, .tip-leave-to { opacity: 0; }
@media (prefers-reduced-motion: reduce) { .chart-tip { transition: none; } }
</style>
