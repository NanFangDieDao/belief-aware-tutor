<script setup lang="ts">
// 把页面的控件放进工具栏（toolbars.md › Item groupings）：area="center" 放视图控件（如时间范围），
// area="trailing" 放页面操作（最多一个突出的主操作，放在最后）。
// 窄窗口（≤720px）放不下时，控件留在页面标题旁原处显示，功能不变（layout.md：按可用空间布局，任何尺寸功能相同）；
// keep 的控件（如对话页的“代码”按钮）在窄窗口也留在工具栏里。
import { onBeforeUnmount, ref } from 'vue'

const props = defineProps<{ area: 'center' | 'trailing'; keep?: boolean }>()
const q = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 720px)') : null
const narrow = ref(!!q?.matches)
const on = (e: MediaQueryListEvent) => { narrow.value = e.matches }
q?.addEventListener('change', on)
onBeforeUnmount(() => q?.removeEventListener('change', on))
</script>

<template>
  <Teleport defer :to="`#tb-${area}`" :disabled="narrow && !props.keep">
    <div class="tb-items" :class="[area, { inline: narrow && !props.keep }]"><slot /></div>
  </Teleport>
</template>

<style scoped>
.tb-items { display: flex; align-items: center; gap: 8px; flex-wrap: nowrap; animation: fade 0.3s var(--ease) both; }
.tb-items.inline { flex-wrap: wrap; animation: none; }
</style>
