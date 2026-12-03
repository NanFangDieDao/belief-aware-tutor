<script setup lang="ts" generic="T extends string | number">
// 分段选择（DOC-07 第 5 节）：深色槽内的按钮组，radiogroup 语义，方向键切换
const props = defineProps<{ options: { value: T; label: string }[]; modelValue: T; label: string }>()
const emit = defineEmits<{ 'update:modelValue': [T] }>()
function key(e: KeyboardEvent, i: number) {
  const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
  if (!d) return
  e.preventDefault()
  const n = props.options[(i + d + props.options.length) % props.options.length]
  emit('update:modelValue', n.value)
  ;((e.currentTarget as HTMLElement).parentElement?.children[(i + d + props.options.length) % props.options.length] as HTMLElement)?.focus()
}
</script>

<template>
  <div class="seg" role="radiogroup" :aria-label="label">
    <button v-for="(o, i) in options" :key="String(o.value)" type="button" role="radio" :aria-checked="o.value === modelValue"
            :tabindex="o.value === modelValue ? 0 : -1" :class="{ on: o.value === modelValue }"
            @click="emit('update:modelValue', o.value)" @keydown="key($event, i)">{{ o.label }}</button>
  </div>
</template>

<style scoped>
.seg { display: inline-flex; padding: 4px; gap: 2px; border-radius: 14px; background: var(--inset-deep); border: 1px solid var(--divider); }
button { min-height: 34px; padding: 0 14px; border-radius: 10px; border: none; background: transparent; color: var(--text-muted); font: inherit; font-size: 13px; cursor: pointer; transition: background 0.2s, color 0.2s; }
button:hover { color: var(--text); }
button.on { background: #e8ebf4; color: #0a0f1e; font-weight: 600; }
</style>
