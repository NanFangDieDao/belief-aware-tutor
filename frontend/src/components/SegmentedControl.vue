<script setup lang="ts" generic="T extends string | number">
// 分段控件（DOC-07 5.0 第 5.2 节）：浅灰槽内的等宽选项，选中项是一块近白滑块，切换时以弹簧滑过去，按住时微缩。
// 默认 radiogroup 语义；tabs 为真时作为“标签视图”的标签条，用 tablist 语义。方向键切换。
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
.seg { position: relative; display: inline-grid; grid-auto-flow: column; grid-auto-columns: 1fr; padding: 3px; border-radius: 12px; background: var(--fill); max-width: 100%; overflow-x: auto; isolation: isolate; }
.thumb { position: absolute; z-index: -1; top: 3px; bottom: 3px; left: 0; border-radius: 9px; background: var(--seg-on); box-shadow: 0 1px 2px rgba(17, 26, 46, 0.08), 0 3px 8px -2px rgba(17, 26, 46, 0.14), 0 0 0 0.5px rgba(17, 26, 46, 0.06); transition: scale 0.3s var(--spring); }
.thumb.ready { transition: transform 0.5s var(--spring-soft), width 0.35s var(--ease-out), scale 0.3s var(--spring); }
.thumb.pressed { scale: 0.95; }
button {
  position: relative; min-height: calc(var(--ctl-h) - 6px); padding: 0 14px; border-radius: 9px; border: none; background: transparent; color: var(--text-muted);
  font: inherit; font-size: var(--fs-subhead); font-weight: 600; cursor: pointer; white-space: nowrap; transition: color var(--dur-fast);
}
button:not(.on):hover { color: var(--text); }
button.on { color: var(--text); font-weight: 700; }
</style>
