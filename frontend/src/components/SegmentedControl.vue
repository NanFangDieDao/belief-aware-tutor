<script setup lang="ts" generic="T extends string | number">
// 分段控件（DOC-07 2.0 第 5 节）：灰色槽内的等宽选项，选中项为浮起的白色块；radiogroup 语义，方向键切换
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
.seg { display: inline-flex; padding: 2px; gap: 0; border-radius: 9px; background: var(--fill); max-width: 100%; overflow-x: auto; }
button { min-height: calc(var(--ctl-h) - 6px); padding: 0 14px; border-radius: 7px; border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-subhead); font-weight: 500; cursor: pointer; white-space: nowrap; flex: 1 0 auto; transition: background 0.18s var(--ease), box-shadow 0.18s var(--ease); }
button + button:not(.on) { box-shadow: inset 1px 0 0 var(--divider); }
button.on + button { box-shadow: none; }
button.on { background: var(--seg-on); font-weight: 600; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12), 0 0 0 0.5px rgba(0, 0, 0, 0.04); }
</style>
