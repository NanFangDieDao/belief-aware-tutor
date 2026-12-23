<script setup lang="ts">
// 回复正文（DOC-04 6.4 第 3 条）：段落、标题、列表、代码块与上标引用；行内加粗、斜体与行内代码（UX-02，安全的 Markdown 子集）。
// 全部按文字节点渲染；只有公式交给 KaTeX 生成标记（R10-08，不信任模式）。引用是可聚焦的按钮，最小命中区 24px。
import { computed, defineComponent, h, type PropType, type VNode } from 'vue'
import { hoverCite, leaveCite, toggleCite } from '@/composables/useCitePopover'
import { toBlocks, type Cite, type Seg } from '@/utils/cite'
import { texHtml } from '@/utils/math'

const props = defineProps<{ text: string | null; citations: Cite[] }>()
const blocks = computed(() => toBlocks(props.text, props.citations))
const label = (c: Cite) => `出处 ${c.n}：《${c.lecture}》${c.section}${c.page ? `，${c.page}` : ''}`

function seg(s: Seg): VNode | string {
  switch (s.kind) {
    case 'text': return s.text
    case 'code': return h('code', { class: 'ic' }, s.text)
    case 'strong': return h('strong', s.segs.map(seg))
    case 'em': return h('em', s.segs.map(seg))
    case 'math': return h('span', { class: 'math', innerHTML: texHtml(s.tex) })
    case 'cite': return h('sup', [h('button', {
      class: 'cite num', type: 'button', 'aria-label': label(s.cite), 'aria-haspopup': 'dialog',
      onClick: (e: MouseEvent) => toggleCite(s.cite, e.currentTarget as HTMLElement),
      onMouseenter: (e: MouseEvent) => hoverCite(s.cite, e.currentTarget as HTMLElement),
      onMouseleave: leaveCite,
    }, String(s.cite.n))])
  }
}
const Inline = defineComponent({
  props: { segs: { type: Array as PropType<Seg[]>, required: true } },
  setup: (p) => () => p.segs.map(seg),
})
// 回复里的“# 标题”一律降到小标题，不和页面标题抢层级
const tag = (level: number) => (level <= 2 ? 'h4' : 'h5')
</script>

<template>
  <div class="rich">
    <template v-for="(b, i) in blocks" :key="i">
      <pre v-if="b.kind === 'code'" class="code">{{ b.text }}</pre>
      <div v-else-if="b.kind === 'math'" class="math-block" v-html="texHtml(b.tex, true)" />
      <component :is="tag(b.level)" v-else-if="b.kind === 'heading'" class="hd"><Inline :segs="b.segs" /></component>
      <ol v-else-if="b.kind === 'list' && b.ordered" :start="b.start"><li v-for="(it, j) in b.items" :key="j"><Inline :segs="it" /></li></ol>
      <ul v-else-if="b.kind === 'list'"><li v-for="(it, j) in b.items" :key="j"><Inline :segs="it" /></li></ul>
      <p v-else><Inline :segs="b.segs" /></p>
    </template>
  </div>
</template>

<style scoped>
.rich p { margin: 0 0 10px; white-space: pre-wrap; }
.rich > :last-child { margin-bottom: 0; }
.hd { margin: 14px 0 6px; font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 700; letter-spacing: -0.005em; color: var(--text); }
h5.hd { font-size: var(--fs-subhead); color: var(--text-2); }
.rich > .hd:first-child { margin-top: 0; }
.rich ul, .rich ol { margin: 0 0 10px; padding-left: 1.5em; }
.rich li { margin: 3px 0; white-space: pre-wrap; }
.rich li::marker { color: var(--text-muted); font-variant-numeric: tabular-nums; }
.rich :deep(strong) { font-weight: 700; color: var(--text); }
.rich :deep(.ic) { padding: 1px 5px; border-radius: 5px; background: var(--code-bg); border: 1px solid var(--border); font-family: var(--font-mono); font-size: 0.9em; white-space: pre-wrap; word-break: break-word; }
.code { margin: 4px 0 12px; padding: 12px 14px; border-radius: var(--r-input); background: var(--code-bg); border: 1px solid var(--border); white-space: pre-wrap; word-break: break-word; font-family: var(--font-mono); font-size: var(--fs-code); line-height: 1.6; }
.math-block { margin: 4px 0 12px; overflow-x: auto; overflow-y: hidden; }
.rich :deep(.math) { white-space: nowrap; }
.rich :deep(sup) { line-height: 0; vertical-align: super; }
.rich :deep(.cite) {
  position: relative; display: inline-grid; place-items: center; min-width: 18px; height: 17px; margin: 0 1px; padding: 0 5px; border: none; border-radius: 6px;
  background: var(--tint-soft); color: var(--tint); font-family: var(--font-display); font-size: 0.6875rem; font-weight: 700; line-height: 1;
  cursor: pointer; vertical-align: 0.2em; transition: background 0.15s, transform 0.35s var(--spring);
}
/* 视觉很小，命中区补到 24px（accessibility.md › Controls） */
.rich :deep(.cite)::after { content: ''; position: absolute; inset: -4px -3px; }
.rich :deep(.cite:hover) { background: var(--tint); color: var(--on-tint); }
.rich :deep(.cite:active) { transform: scale(0.9); }
</style>
