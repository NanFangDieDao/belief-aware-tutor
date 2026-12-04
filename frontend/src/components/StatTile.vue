<script setup lang="ts">
// 统计块（DOC-07 2.0 第 5 节）：名称在上、数字在中、说明在下；只有带语义的数字着色
import { computed, toRef } from 'vue'
import { stagger, useCountUp } from '@/composables/useMotion'

const props = defineProps<{ label: string; value: number | null | undefined; hint?: string; tone?: string; index?: number; delta?: number | null }>()
const shown = useCountUp(toRef(props, 'value'))
const text = computed(() => (props.value === null || props.value === undefined ? '—' : Math.round(shown.value).toLocaleString('zh-CN')))
</script>

<template>
  <section class="tile surface rise" :style="stagger(index || 0)" :aria-label="`${label}：${value ?? '无数据'}`">
    <div class="lbl">{{ label }}</div>
    <div class="val num" :class="tone">{{ text }}</div>
    <div class="foot">
      <span v-if="delta !== undefined && delta !== null" class="delta num" :class="{ up: delta > 0, down: delta < 0 }">{{ delta > 0 ? '+' : '' }}{{ delta }}</span>
      <span v-if="hint" class="muted">{{ hint }}</span>
    </div>
  </section>
</template>

<style scoped>
.tile { padding: 16px 18px 14px; }
.lbl { font-size: var(--fs-subhead); font-weight: 600; color: var(--text-muted); }
.val { font-size: 34px; font-weight: 700; line-height: 1.15; margin: 4px 0 2px; letter-spacing: -0.02em; }
.val.drift { color: var(--drift-soft); }
.val.fix { color: var(--fix); }
.val.accent { color: var(--tint); }
.foot { display: flex; gap: 8px; font-size: var(--fs-footnote); min-height: 18px; }
.delta { color: var(--text-muted); }
.delta.up { color: var(--pressure); }
.delta.down { color: var(--fix); }
</style>
