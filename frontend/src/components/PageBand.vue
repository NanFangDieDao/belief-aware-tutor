<script setup lang="ts">
// 墨带（第 13 轮 C-021，DOC-07 第 5.4 节）：总览页（学情、课程详情、学习进度、学生详情）的页首。
// 深墨渐变上一层很淡的墨迹纹理，缓慢漂移；标题与说明在同一行，右侧是筛选或操作，下面一排关键数字（StatTile band）。
// 这是页面里唯一的一大块深色，800 高的窗口里不超过 300px；滚出去以后工具栏变成一条细墨条，标题留在上面（App.vue 同步）。
// light：列表页用的浅墨页头（淡墨渐变底，标题在左，右边两三个语义色计数胶囊放在 actions），不放统计块。
defineProps<{ title?: string; light?: boolean }>()
</script>

<template>
  <header class="band" :class="light ? 'light' : 'dark'" data-test="page-band">
    <div v-if="!light" class="tex" aria-hidden="true" />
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
.band {
  position: relative; isolation: isolate; overflow: hidden; margin: 6px 0 20px; padding: 20px 24px 18px; border-radius: var(--r-panel);
  background: var(--band); color: var(--on-band); box-shadow: var(--band-shadow);
  /* 带内控件的浅色取值 */
  --text: var(--on-band); --text-2: var(--on-band); --text-muted: var(--on-band-2); --text-dim: var(--on-band-2);
  --fill: rgba(245, 247, 252, 0.12); --fill-strong: rgba(245, 247, 252, 0.2); --seg-on: #f5f7fc;
  animation: band-in 0.7s var(--ease-out) both;
}
.tex {
  position: absolute; inset: -30% -12%; z-index: -1; pointer-events: none; background: var(--ink-tex) center / 100% 100% no-repeat; opacity: 0.17;
  animation: drift 60s linear infinite alternate;
}
.band::after { content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none; border-radius: inherit; box-shadow: inset 0 1px 0 rgba(245, 247, 252, 0.12); }
.b-top { display: flex; align-items: center; justify-content: space-between; gap: 10px 24px; flex-wrap: wrap; min-height: 44px; }
/* 标题与说明同一行（基线对齐），放不下时说明换到下一行 */
.b-title { min-width: 0; flex: 1 1 auto; display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 16px; }
.b-title :deep(h1) { color: inherit; overflow-wrap: anywhere; font-size: var(--fs-title-1); line-height: 1.2; }
.b-sub { color: var(--on-band-2); font-size: var(--fs-callout); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.b-act { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.b-kpi { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-top: 16px; }
/* 带内的分段控件：选中块是白色，字用墨色 */
.band.dark :deep(.seg button.on) { color: var(--ink-text); }
.band.dark :deep(.select) { background-color: rgba(245, 247, 252, 0.1); border-color: var(--band-edge); color: var(--on-band);
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23f5f7fc' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M7 10l5 5 5-5'/%3E%3C/svg%3E"); }
.band.dark :deep(.select:hover) { border-color: rgba(245, 247, 252, 0.32); }
.band.dark :deep(.select option) { color: #111a2e; background: #fbfcfd; }
.band.dark :deep(.icon-round) { background: rgba(245, 247, 252, 0.1); color: var(--on-band); box-shadow: inset 0 0 0 1px var(--band-edge); }
.band.dark :deep(.icon-round:hover) { background: rgba(245, 247, 252, 0.18); }
.band:not(.light) :deep(a) { color: var(--on-band); }
@keyframes drift { from { transform: translate3d(0, 0, 0); } to { transform: translate3d(-6%, 8%, 0); } }
@keyframes band-in { from { opacity: 0; transform: translateY(8px) scale(0.995); } }
@media (max-width: 720px) { .band { padding: 20px 18px 18px; margin-top: 0; } .b-kpi { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } }
@media (max-width: 360px) { .b-kpi { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { .tex, .band { animation: none; } }
@media (prefers-contrast: more) { .band { --text-muted: var(--on-band); --text-dim: var(--on-band); --on-band-2: var(--on-band); } .tex { display: none; } }

/* 浅墨页头（列表页）：淡墨渐变底，正文色文字，不压暗 */
.band.light { padding: 16px 22px; margin-bottom: 18px; color: var(--text); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--ink) 9%, transparent);
  background: radial-gradient(60% 240% at 0% 0%, color-mix(in srgb, var(--ink) 34%, transparent), color-mix(in srgb, var(--ink) 12%, transparent) 55%, transparent 80%), linear-gradient(100deg, var(--ink-soft), color-mix(in srgb, var(--ink-soft) 40%, var(--surface)));
  --text: #111a2e; --text-2: #354058; --text-muted: #4d586e; --text-dim: #5a6579; --fill: #e7ebf1; --fill-strong: #dce1e9; --seg-on: #fdfdfe; }
.band.light::after { display: none; }
.band.light .b-sub { color: var(--text-muted); }
@media (max-width: 720px) { .band.light { padding: 14px 16px; } }
</style>
