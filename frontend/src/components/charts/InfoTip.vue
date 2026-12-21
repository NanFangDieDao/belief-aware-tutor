<script setup lang="ts">
// 指标旁的 ⓘ（第 15 轮 R15-03）：点开是一句话说明和怎么读。用弹层，键盘可达，Esc 关闭。
import PopOver from '@/components/PopOver.vue'

defineProps<{ label: string }>()
</script>

<template>
  <PopOver :label="label" :width="280">
    <template #trigger="{ attrs }">
      <button type="button" class="info" v-bind="attrs" :aria-label="`${label}：说明`">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="8" cy="8" r="6.6" fill="none" stroke="currentColor" stroke-width="1.3" /><path d="M8 7.2v4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" /><circle cx="8" cy="4.9" r="0.95" fill="currentColor" /></svg>
      </button>
    </template>
    <div class="body"><b>{{ label }}</b><slot /></div>
  </PopOver>
</template>

<style scoped>
.info {
  display: inline-grid; place-items: center; width: 22px; height: 22px; margin: -4px 0 -4px 2px; padding: 0; border: none; border-radius: 50%;
  background: none; color: var(--text-muted); cursor: pointer; vertical-align: middle;
  transition: color var(--dur-fast), background var(--dur-fast), transform 0.3s var(--spring);
}
.info:hover, .info[aria-expanded='true'] { color: var(--ink-text); background: var(--ink-soft); }
.info:active { transform: scale(0.88); }
.body { display: grid; gap: 4px; padding: 8px 10px; font-size: var(--fs-footnote); line-height: 1.6; color: var(--text-2); font-weight: 400; text-align: left; white-space: normal; }
.body b { color: var(--text); font-size: var(--fs-subhead); }
.body :deep(p) { margin: 0; }
.body :deep(.read) { color: var(--text-muted); }
</style>
