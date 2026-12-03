<script setup lang="ts">
import { computed, toRef } from 'vue'
import { stagger, useCountUp } from '@/composables/useMotion'

const props = defineProps<{ label: string; value: number | null | undefined; hint?: string; tone?: string; index?: number; delta?: number | null }>()
const shown = useCountUp(toRef(props, 'value'))
const text = computed(() => (props.value === null || props.value === undefined ? '—' : Math.round(shown.value).toLocaleString('zh-CN')))
</script>

<template>
  <section class="tile glass rise" :style="stagger(index || 0)" :aria-label="`${label}：${value ?? '无数据'}`">
    <div class="lbl">{{ label }}</div>
    <div class="val num" :class="tone">{{ text }}</div>
    <div class="foot">
      <span v-if="delta !== undefined && delta !== null" class="delta num" :class="{ up: delta > 0, down: delta < 0 }">{{ delta > 0 ? '+' : '' }}{{ delta }}</span>
      <span v-if="hint" class="muted">{{ hint }}</span>
    </div>
  </section>
</template>

<style scoped>
.tile { padding: 18px 20px 16px; position: relative; overflow: hidden; }
.tile::after { content: ''; position: absolute; inset: auto -30% -60% auto; width: 70%; height: 120%; background: radial-gradient(circle, rgba(94, 234, 212, 0.08), transparent 70%); pointer-events: none; }
.lbl { font-size: 13px; color: var(--text-muted); }
.val { font-size: 40px; font-weight: 700; line-height: 1.15; margin: 6px 0 2px; letter-spacing: -0.5px; }
.val.drift { color: var(--drift-soft); }
.val.fix { color: var(--fix); }
.val.accent { background: var(--accent-grad); -webkit-background-clip: text; background-clip: text; color: transparent; }
.foot { display: flex; gap: 8px; font-size: 12px; min-height: 18px; }
.delta { color: var(--text-muted); }
.delta.up { color: var(--pressure); }
.delta.down { color: var(--fix); }
</style>
