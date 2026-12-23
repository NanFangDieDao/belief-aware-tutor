<script setup lang="ts">
// 页首（第 14 轮 C-022 退回 3.0 的样子）：大标题，下面一行副标题，右侧筛选或操作，下面一排统计块（白卡）。
// 不再有深墨带、浅墨底与纹理。light 参数保留兼容：列表页的标题小一号。
// actTop：右侧操作和大标题同一行对齐（课程列表的搜索框），默认和副标题底边对齐。
defineProps<{ title?: string; light?: boolean; actTop?: boolean }>()
</script>

<template>
  <header class="band" :class="{ light, 'act-top': actTop }" data-test="page-band">
    <div class="b-top">
      <div class="b-title">
        <slot name="title"><h1>{{ title }}</h1></slot>
        <div v-if="$slots.sub" class="b-sub"><slot name="sub" /></div>
      </div>
      <div v-if="$slots.actions" class="b-act"><slot name="actions" /></div>
    </div>
    <div v-if="$slots.default" class="b-kpi"><slot /></div>
  </header>
</template>

<style scoped>
.band { margin: 6px 0 22px; }
.b-top { display: flex; align-items: flex-end; justify-content: space-between; gap: 12px 24px; flex-wrap: wrap; }
.b-title { min-width: 0; flex: 1 1 auto; }
.b-title :deep(h1) { overflow-wrap: anywhere; }
.light .b-title :deep(h1) { font-size: var(--fs-title-1); }
.b-sub { margin-top: 8px; color: var(--text-muted); font-size: var(--fs-callout); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.b-act { display: flex; align-items: center; justify-content: flex-end; gap: 10px; flex-wrap: wrap; }
.act-top .b-act { align-self: flex-start; margin-top: -5px; }
.b-kpi { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-top: 22px; }
@media (max-width: 720px) { .band { margin-top: 0; } .act-top .b-act { flex: 1 1 100%; margin-top: 0; } .act-top .b-act > * { flex: 1 1 auto; } .b-kpi { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } }
@media (max-width: 360px) { .b-kpi { grid-template-columns: 1fr; } }
</style>
