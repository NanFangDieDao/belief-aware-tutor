<script setup lang="ts">
// 墨带（第 13 轮 C-021，DOC-07 第 5.4 节）：总览页（学情、课程详情、学习进度、学生详情）的页首。
// 深墨渐变上一层很淡的墨迹纹理，缓慢漂移；放页面标题、一行说明、右侧的筛选或操作，下面一排关键数字（StatTile band）。
// 这是页面里唯一的一大块深色。带里的控件改用浅色（下面的 --text / --fill 等在带内重新取值）。
defineProps<{ title?: string }>()
// 方案 B（色彩方向比较期间）：页首是浅底
const light = document.documentElement.dataset.scheme === 'b'
</script>

<template>
  <header class="band" :class="{ light }" data-test="page-band">
    <div class="tex" aria-hidden="true" />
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
  position: relative; isolation: isolate; overflow: hidden; margin: 6px 0 20px; padding: 26px 28px 24px; border-radius: var(--r-panel);
  background: var(--band); color: var(--on-band); box-shadow: var(--band-shadow);
  /* 带内控件的浅色取值 */
  --text: var(--on-band); --text-2: var(--on-band); --text-muted: var(--on-band-2); --text-dim: var(--on-band-2);
  --fill: rgba(245, 247, 252, 0.12); --fill-strong: rgba(245, 247, 252, 0.2); --seg-on: #f5f7fc;
  animation: band-in 0.7s var(--ease-out) both;
}
.tex {
  position: absolute; inset: -40% -10%; z-index: -1; pointer-events: none; background: var(--ink-tex) 0 0 / 720px 360px repeat; opacity: 0.16;
  animation: drift 60s linear infinite alternate;
}
.band::after { content: ''; position: absolute; inset: 0; z-index: -1; pointer-events: none; border-radius: inherit; box-shadow: inset 0 1px 0 rgba(245, 247, 252, 0.12); }
.b-top { display: flex; align-items: flex-end; justify-content: space-between; gap: 14px 24px; flex-wrap: wrap; }
.b-title { min-width: 0; display: grid; gap: 6px; }
.b-title :deep(h1) { color: inherit; overflow-wrap: anywhere; }
.b-sub { color: var(--on-band-2); font-size: var(--fs-callout); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.b-act { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.b-kpi { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-top: 22px; }
/* 带内的分段控件：选中块是白色，字用墨色 */
.band:not(.light) :deep(.seg button.on) { color: var(--ink-text); }
.band:not(.light) :deep(.select) { background-color: rgba(245, 247, 252, 0.1); border-color: var(--band-edge); color: var(--on-band);
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23f5f7fc' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M7 10l5 5 5-5'/%3E%3C/svg%3E"); }
.band:not(.light) :deep(.select:hover) { border-color: rgba(245, 247, 252, 0.32); }
.band:not(.light) :deep(.select option) { color: #111a2e; background: #fbfcfd; }
.band:not(.light) :deep(.icon-round) { background: rgba(245, 247, 252, 0.1); color: var(--on-band); box-shadow: inset 0 0 0 1px var(--band-edge); }
.band:not(.light) :deep(.icon-round:hover) { background: rgba(245, 247, 252, 0.18); }
.band:not(.light) :deep(a) { color: var(--on-band); }
@keyframes drift { from { transform: translate3d(0, 0, 0); } to { transform: translate3d(-6%, 8%, 0); } }
@keyframes band-in { from { opacity: 0; transform: translateY(8px) scale(0.995); } }
@media (max-width: 720px) { .band { padding: 20px 18px 18px; margin-top: 0; } .b-kpi { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } }
@media (max-width: 360px) { .b-kpi { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { .tex, .band { animation: none; } }
@media (prefers-contrast: more) { .band { --text-muted: var(--on-band); --text-dim: var(--on-band); --on-band-2: var(--on-band); } .tex { display: none; } }

/* 方案 B：不用深色墨带，页首回到浅底；关键数字是实色色块 */
.band.light { background: transparent; color: #111a2e; box-shadow: none; padding: 0; overflow: visible;
  --text: #111a2e; --text-2: #354058; --text-muted: #4d586e; --text-dim: #5a6579; --fill: #e7ebf1; --fill-strong: #dce1e9; --seg-on: #fdfdfe; }
.band.light .tex, .band.light::after { display: none; }
.band.light .b-sub { color: #4d586e; }
</style>
