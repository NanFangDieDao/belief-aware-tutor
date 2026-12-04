<script setup lang="ts" generic="T extends string | number">
// 分段控件（DOC-07 2.2 第 5 节）：灰色槽内的等宽选项（segmented-controls.md：各段宽度一致），选中项是一块浮起的滑块，切换时带回弹地滑过去；
// 按住时滑块略微收缩。默认 radiogroup 语义；tabs 为真时作为“标签视图”的标签条（tab-views.md），用 tablist 语义。方向键切换。
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps<{ options: { value: T; label: string }[]; modelValue: T; label: string; tabs?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [T] }>()
const root = ref<HTMLElement>()
const thumb = ref<{ x: number; w: number } | null>(null)
const ready = ref(false)
const pressed = ref(false)

function place() {
  const el = root.value?.querySelector<HTMLElement>('button.on')
  thumb.value = el ? { x: el.offsetLeft, w: el.offsetWidth } : null
}
watch(() => [props.modelValue, props.options.length], () => nextTick(place))
let ro: ResizeObserver | undefined
onMounted(() => {
  place()
  requestAnimationFrame(() => { ready.value = true })
  if (root.value && 'ResizeObserver' in window) { ro = new ResizeObserver(place); ro.observe(root.value) }
})
onBeforeUnmount(() => ro?.disconnect())

function key(e: KeyboardEvent, i: number) {
  const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
  if (!d) return
  e.preventDefault()
  const n = props.options[(i + d + props.options.length) % props.options.length]
  emit('update:modelValue', n.value)
  ;((e.currentTarget as HTMLElement).parentElement?.querySelectorAll('button')[(i + d + props.options.length) % props.options.length] as HTMLElement)?.focus()
}
</script>

<template>
  <div ref="root" class="seg" :role="tabs ? 'tablist' : 'radiogroup'" :aria-label="label" @pointerdown="pressed = true" @pointerup="pressed = false" @pointerleave="pressed = false">
    <span v-if="thumb" class="thumb" :class="{ ready, pressed }" :style="{ width: `${thumb.w}px`, transform: `translateX(${thumb.x}px)` }" aria-hidden="true" />
    <button v-for="(o, i) in options" :key="String(o.value)" type="button" v-bind="tabs ? { role: 'tab', 'aria-selected': o.value === modelValue } : { role: 'radio', 'aria-checked': o.value === modelValue }"
            :tabindex="o.value === modelValue ? 0 : -1" :class="{ on: o.value === modelValue }"
            @click="emit('update:modelValue', o.value)" @keydown="key($event, i)">{{ o.label }}</button>
  </div>
</template>

<style scoped>
.seg { position: relative; display: inline-grid; grid-auto-flow: column; grid-auto-columns: 1fr; padding: 2px; border-radius: 10px; background: var(--fill); max-width: 100%; overflow-x: auto; isolation: isolate; }
.thumb {
  position: absolute; z-index: -1; top: 2px; bottom: 2px; left: 0; border-radius: 8px; background: var(--seg-on);
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.12), 0 1px 1px rgba(0, 0, 0, 0.04), 0 0 0 0.5px rgba(0, 0, 0, 0.04);
}
.thumb.ready { transition: transform 0.5s var(--spring), width 0.4s var(--spring), scale 0.25s var(--ease); }
.thumb.pressed { scale: 0.96; }
button {
  position: relative; min-height: calc(var(--ctl-h) - 4px); padding: 0 14px; border-radius: 8px; border: none; background: transparent; color: var(--text);
  font: inherit; font-size: var(--fs-subhead); font-weight: 500; cursor: pointer; white-space: nowrap; transition: color 0.2s, opacity 0.2s;
}
button + button::before { content: ''; position: absolute; left: 0; top: 25%; bottom: 25%; width: 1px; background: var(--divider); transition: opacity 0.2s; }
button.on::before, button.on + button::before { opacity: 0; }
button:not(.on):hover { opacity: 0.7; }
button.on { font-weight: 600; }
</style>
