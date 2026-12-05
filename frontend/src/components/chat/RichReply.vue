<script setup lang="ts">
// 回复正文（DOC-04 6.4 第 3 条）：段落、代码块与上标引用。引用是可聚焦的按钮，最小命中区 24px。
import { computed } from 'vue'
import { hoverCite, leaveCite, toggleCite } from '@/composables/useCitePopover'
import { toBlocks, type Cite } from '@/utils/cite'

const props = defineProps<{ text: string | null; citations: Cite[] }>()
const blocks = computed(() => toBlocks(props.text, props.citations))
const label = (c: Cite) => `出处 ${c.n}：《${c.lecture}》${c.section}${c.page ? `，${c.page}` : ''}`
</script>

<template>
  <div class="rich">
    <template v-for="(b, i) in blocks" :key="i">
      <pre v-if="b.kind === 'code'" class="code">{{ b.text }}</pre>
      <p v-else><template v-for="(s, j) in b.segs" :key="j"><template v-if="s.kind === 'text'">{{ s.text }}</template><sup v-else><button
        class="cite num" type="button" :aria-label="label(s.cite)" aria-haspopup="dialog"
        @click="toggleCite(s.cite, $event.currentTarget as HTMLElement)"
        @mouseenter="hoverCite(s.cite, $event.currentTarget as HTMLElement)" @mouseleave="leaveCite">{{ s.cite.n }}</button></sup></template></p>
    </template>
  </div>
</template>

<style scoped>
.rich p { margin: 0 0 10px; white-space: pre-wrap; }
.rich p:last-child { margin-bottom: 0; }
.code { margin: 4px 0 12px; padding: 12px 14px; border-radius: var(--r-input); background: var(--code-bg); border: 1px solid var(--border); white-space: pre-wrap; word-break: break-word; font-family: var(--font-mono); font-size: var(--fs-code); line-height: 1.6; }
sup { line-height: 0; vertical-align: super; }
.cite {
  position: relative; display: inline-grid; place-items: center; min-width: 18px; height: 17px; margin: 0 1px; padding: 0 5px; border: none; border-radius: 6px;
  background: var(--tint-soft); color: var(--tint); font-family: var(--font-display); font-size: 0.6875rem; font-weight: 700; line-height: 1;
  cursor: pointer; vertical-align: 0.2em; transition: background 0.15s, transform 0.35s var(--spring);
}
/* 视觉很小，命中区补到 24px（accessibility.md › Controls） */
.cite::after { content: ''; position: absolute; inset: -4px -3px; }
.cite:hover { background: var(--tint); color: var(--on-tint); }
.cite:active { transform: scale(0.9); }
</style>
