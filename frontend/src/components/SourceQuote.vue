<script setup lang="ts">
// 依据原文（第 8 轮 R8-05、R8-07）：收起时一行写原文开头，展开看所引段落全文。不显示段落编号。
import { computed, ref } from 'vue'

const props = defineProps<{ paras: string[] }>()
const open = ref(false)
const head = computed(() => {
  const t = (props.paras.find((p) => p.trim()) || '').replace(/```[a-z]*\n?|```/g, '').replace(/\s+/g, ' ').trim()
  return t.length > 30 ? `${t.slice(0, 30)}…` : t
})
</script>

<template>
  <div v-if="head" class="sq" data-test="source-quote">
    <button class="sq-head" type="button" :aria-expanded="open" @click="open = !open">
      <span class="lbl">原文</span><span class="peek">{{ open ? '' : head }}</span>
    </button>
    <Transition name="sq">
      <div v-if="open" class="sq-body">
        <blockquote v-for="(p, i) in paras" :key="i">{{ p }}</blockquote>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.sq { display: grid; gap: 6px; min-width: 0; }
.sq-head { display: flex; align-items: baseline; gap: 8px; min-width: 0; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-footnote); color: var(--text-muted); text-align: left; cursor: pointer; }
.sq-head:hover .lbl, .sq-head:focus-visible .lbl { color: var(--tint); }
.lbl { flex-shrink: 0; font-weight: 600; color: var(--evidence); transition: color 0.15s var(--ease); }
.lbl::after { content: '›'; display: inline-block; margin-left: 4px; transition: transform 0.3s var(--spring); }
.sq-head[aria-expanded='true'] .lbl::after { transform: rotate(90deg); }
.peek { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sq-body { display: grid; gap: 6px; }
blockquote { margin: 0; padding-left: 12px; border-left: 3px solid color-mix(in srgb, var(--evidence) 45%, transparent); line-height: 1.65; color: var(--text-2); white-space: pre-wrap; font-size: var(--fs-subhead); }
.sq-enter-active { transition: opacity 0.2s var(--ease), transform 0.35s var(--spring-soft); }
.sq-enter-from { opacity: 0; transform: translateY(-4px); }
</style>
