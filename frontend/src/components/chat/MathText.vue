<script setup lang="ts">
// 一行文字里的公式（R10-08）：练习题干、选项等纯文字处，只认行内公式、加粗与行内代码，其余按文字显示。
import { computed, h, type VNode } from 'vue'
import { inline, type Seg } from '@/utils/cite'
import { texHtml } from '@/utils/math'

const props = defineProps<{ text: string | null | undefined; tag?: string }>()
const segs = computed(() => inline(props.text || '', []))
function seg(s: Seg): VNode | string {
  switch (s.kind) {
    case 'math': return h('span', { class: 'math', innerHTML: texHtml(s.tex) })
    case 'code': return h('code', { class: 'ic' }, s.text)
    case 'strong': return h('strong', s.segs.map(seg))
    case 'em': return h('em', s.segs.map(seg))
    case 'text': return s.text
    default: return ''
  }
}
const render = () => h(props.tag || 'span', segs.value.map(seg))
</script>

<template><render /></template>

<style scoped>
:deep(.math) { white-space: nowrap; }
:deep(.ic) { padding: 1px 5px; border-radius: 5px; background: var(--code-bg); border: 1px solid var(--border); font-family: var(--font-mono); font-size: 0.9em; }
</style>
