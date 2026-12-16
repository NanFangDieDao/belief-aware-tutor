<script setup lang="ts">
// 邀请码分格输入（第 13 轮 U13-01）：8 格，四格一组，中间一道短横（XXXX-XXXX）。
// 底下是一个真实的输入框（透明地铺在格子上），所以粘贴、自动填充、读屏、输入法都照常工作；
// 自动转大写、只留字母和数字；粘贴整串（带不带短横都行）会拆进各格；退格回到前一格；新落进来的字有一下弹簧。
import { computed, nextTick, ref, watch } from 'vue'

defineOptions({ inheritAttrs: false })
const props = defineProps<{ modelValue: string; invalid?: boolean; disabled?: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [string]; complete: []; enter: [] }>()
const N = 8
const el = ref<HTMLInputElement>()
const focused = ref(false)
const clean = (v: string) => v.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, N)
const chars = computed(() => clean(props.modelValue).split(''))
const at = computed(() => Math.min(chars.value.length, N - 1))
// 最近一次落进来的格子，用来放弹簧动效
const dropped = ref(-1)
watch(() => chars.value.length, (n, o) => { dropped.value = n > (o ?? 0) ? n - 1 : -1 })

function onInput(e: Event) {
  const t = e.target as HTMLInputElement
  const v = clean(t.value)
  if (t.value !== v) t.value = v
  emit('update:modelValue', v)
  if (v.length === N) emit('complete')
  toEnd()
}
// 光标始终在末尾：格子按顺序填，退格从最后一格删
function toEnd() { nextTick(() => { const i = el.value; if (i) i.setSelectionRange(i.value.length, i.value.length) }) }
function onKey(e: KeyboardEvent) {
  if (['ArrowLeft', 'ArrowRight', 'Home', 'End', 'ArrowUp', 'ArrowDown'].includes(e.key)) { e.preventDefault(); toEnd() }
  if (e.key === 'Enter') { e.preventDefault(); emit('enter') }
}
defineExpose({ focus: () => { el.value?.focus(); toEnd() } })
</script>

<template>
  <div class="cells" :class="{ focused, invalid, disabled }">
    <template v-for="i in N" :key="i">
      <span v-if="i === 5" class="dash" aria-hidden="true" />
      <span class="cell" :class="{ filled: chars[i - 1], cur: focused && i - 1 === at && chars.length < N, all: focused && chars.length === N && i === N }" aria-hidden="true">
        <b v-if="chars[i - 1]" :key="`${i}-${chars[i - 1]}`" :class="{ drop: dropped === i - 1 }">{{ chars[i - 1] }}</b>
      </span>
    </template>
    <input ref="el" class="real num" :value="clean(modelValue)" inputmode="text" autocapitalize="characters" autocomplete="current-password" spellcheck="false"
           :maxlength="24" :disabled="disabled" aria-label="邀请码" data-test="invite-code" v-bind="$attrs"
           @input="onInput" @keydown="onKey" @focus="focused = true; toEnd()" @blur="focused = false" @click="toEnd" />
  </div>
</template>

<style scoped>
.cells { position: relative; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)) 14px repeat(4, minmax(0, 1fr)); gap: 6px; align-items: center; cursor: text; }
.cell {
  position: relative; display: grid; place-items: center; height: 50px; border-radius: 11px; background: var(--surface); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--ink) 26%, var(--input-border));
  font-family: var(--font-mono); font-size: 1.25rem; font-weight: 600; color: var(--text); transition: box-shadow 0.25s var(--ease-out), background 0.25s var(--ease-out), transform 0.4s var(--spring);
}
.cell.filled { background: var(--surface-raised); box-shadow: inset 0 0 0 1px var(--border-strong); }
/* 当前格：墨色描边与光圈，里面一根闪动的竖线 */
.cell.cur, .cell.all { box-shadow: inset 0 0 0 1.5px var(--ink), 0 0 0 4px rgba(31, 58, 147, 0.14); transform: translateY(-1px); }
.cell.cur::after { content: ''; width: 2px; height: 22px; border-radius: 1px; background: var(--ink); animation: caret 1.05s steps(1) infinite; }
.dash { height: 2px; border-radius: 1px; background: var(--border-strong); }
.invalid .cell { box-shadow: inset 0 0 0 1.5px var(--seal); }
.invalid .cell.cur, .invalid .cell.all { box-shadow: inset 0 0 0 1.5px var(--seal), 0 0 0 4px rgba(178, 60, 40, 0.14); }
.disabled { opacity: 0.6; cursor: default; }
.drop { display: inline-block; animation: drop 0.42s var(--spring); }
@keyframes drop { from { transform: translateY(-10px) scale(0.7); opacity: 0; } }
@keyframes caret { 50% { opacity: 0; } }
/* 真实输入框：铺满整排格子，字与光标都透明 */
.real { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0.001; border: none; padding: 0; background: transparent; color: transparent; caret-color: transparent; font-size: 16px; letter-spacing: 0; cursor: text; }
.real::selection { background: transparent; }
@media (max-width: 380px) { .cells { gap: 4px; grid-template-columns: repeat(4, minmax(0, 1fr)) 8px repeat(4, minmax(0, 1fr)); } .cell { height: 44px; font-size: 1.125rem; } }
@media (prefers-reduced-motion: reduce) { .drop { animation: none; } .cell { transition: none; transform: none !important; } .cell.cur::after { animation: none; } }
</style>
