<script setup lang="ts">
// 图标（DOC-07 2.0 第 5 节）：统一 24 格、1.8 线宽、圆头，粗细与相邻文字一致；装饰性图标对读屏隐藏
const props = defineProps<{ name: string; size?: number; label?: string; flip?: boolean }>()
const P: Record<string, string[]> = {
  chart: ['M4 19V11', 'M10 19V5', 'M16 19v-6', 'M21 19H3'],
  shield: ['M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z', 'M9 12l2 2 4-4'],
  bubble: ['M20 11.5a7.5 7.5 0 0 1-10.9 6.7L4.5 19.5l1.3-4.1A7.5 7.5 0 1 1 20 11.5z'],
  book: ['M5 5.5A2.5 2.5 0 0 1 7.5 3H19v14H7.5A2.5 2.5 0 0 0 5 19.5z', 'M5 19.5A2.5 2.5 0 0 0 7.5 22H19'],
  cpu: ['M8 6h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2z', 'M10 10h4v4h-4z', 'M10 3v3M14 3v3M10 18v3M14 18v3M3 10h3M3 14h3M18 10h3M18 14h3'],
  sliders: ['M4 7h9M17 7h3M4 17h3M11 17h9', 'M17 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0z', 'M11 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0z'],
  people: ['M15 20v-1.5a3.5 3.5 0 0 0-3.5-3.5h-5A3.5 3.5 0 0 0 3 18.5V20', 'M12.5 8a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0z', 'M16 4.6a3.5 3.5 0 0 1 0 6.8M21 20v-1.5a3.5 3.5 0 0 0-2.6-3.4'],
  export: ['M12 3v12', 'M7.5 7.5L12 3l4.5 4.5', 'M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7'],
  sidebar: ['M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z', 'M9.5 4v16'],
  'chevron-left': ['M15 5l-7 7 7 7'],
  'chevron-right': ['M9 5l7 7-7 7'],
  'chevron-down': ['M6 9l6 6 6-6'],
  'arrow-up': ['M12 19V5', 'M6 11l6-6 6 6'],
  play: ['M8 5.5v13a.6.6 0 0 0 .9.5l10.2-6.5a.6.6 0 0 0 0-1L8.9 5a.6.6 0 0 0-.9.5z'],
  check: ['M5 12.5l4.5 4.5L19 7'],
  person: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0z', 'M6.4 18.2a6.5 6.5 0 0 1 11.2 0'],
  logout: ['M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3', 'M10 8l-4 4 4 4', 'M6 12h10'],
  thumb: ['M7 10v10H4.5a.5.5 0 0 1-.5-.5v-9a.5.5 0 0 1 .5-.5z', 'M7 10l3.6-6.3a1.7 1.7 0 0 1 3.1 1.2L13 9h5.3a2 2 0 0 1 2 2.4l-1.3 6.6a2.5 2.5 0 0 1-2.4 2H7'],
  download: ['M12 4v11', 'M7.5 10.5L12 15l4.5-4.5', 'M5 20h14'],
  plus: ['M12 5v14', 'M5 12h14'],
  xmark: ['M6 6l12 12', 'M18 6L6 18'],
  printer: ['M7 9V3h10v6', 'M7 18H5a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2', 'M7 14h10v7H7z'],
  pause: ['M9 5v14', 'M15 5v14'],
  stop: ['M7 7h10v10H7z'],
  bolt: ['M13 3L5 14h6l-1 7 8-11h-6z'],
  arrow: ['M5 12h14', 'M13 6l6 6-6 6'],
  chevron: ['M9 6l6 6-6 6'],
  question: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.6', 'M12 17h.01'],
  ellipsis: ['M6 12h.01', 'M12 12h.01', 'M18 12h.01'],
  more: ['M4.9 12a1.1 1.1 0 1 0 2.2 0 1.1 1.1 0 1 0-2.2 0z', 'M10.9 12a1.1 1.1 0 1 0 2.2 0 1.1 1.1 0 1 0-2.2 0z', 'M16.9 12a1.1 1.1 0 1 0 2.2 0 1.1 1.1 0 1 0-2.2 0z'],
  code: ['M8.5 7.5L4 12l4.5 4.5', 'M15.5 7.5L20 12l-4.5 4.5', 'M13.5 5l-3 14'],
  pencil: ['M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16z', 'M13.5 6.5l4 4'],
  archive: ['M4 5h16v4H4z', 'M5.5 9v9a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2V9', 'M10 13h4'],
  restore: ['M4 12a8 8 0 1 0 2.4-5.7L4 8.5', 'M4 4v4.5h4.5'],
  trash: ['M4 7h16', 'M9.5 7V4.5h5V7', 'M6 7l1 12a2 2 0 0 0 2 1.8h6a2 2 0 0 0 2-1.8L18 7', 'M10 11v6M14 11v6'],
  merge: ['M7 4v5l5 5v6', 'M17 4v5l-3 3'],
  split: ['M6 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M8.6 7.6L20 19', 'M8.6 16.4L20 5'],
  'eye-off': ['M3 3l18 18', 'M10.6 6.1A9.9 9.9 0 0 1 12 6c5 0 8.5 4.5 9.5 6-.5.8-1.5 2.1-2.9 3.3', 'M6.6 7.7C4.6 9 3.2 10.9 2.5 12c1 1.5 4.5 6 9.5 6 1.6 0 3-.4 4.3-1.1', 'M9.9 10a3 3 0 0 0 4.2 4.2'],
  search: ['M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13z', 'M15.5 15.5L20 20'],
  target: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', 'M12 12h.01'],
  compose: ['M12 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6', 'M18.4 3.6a2 2 0 0 1 2.8 2.8L13 14.6l-3.6.8.8-3.6z'],
  alert: ['M10.3 4.2L2.6 17.6A2 2 0 0 0 4.3 20.6h15.4a2 2 0 0 0 1.7-3L13.7 4.2a2 2 0 0 0-3.4 0z', 'M12 9.5v4', 'M12 17h.01'],
  sparkle: ['M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z', 'M19 16l.7 1.8 1.8.7-1.8.7L19 21l-.7-1.8-1.8-.7 1.8-.7z'],
}
</script>

<template>
  <svg class="ico" :width="props.size || 18" :height="props.size || 18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
       stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" :role="label ? 'img' : undefined" :aria-label="label"
       :aria-hidden="label ? undefined : 'true'" :style="flip ? { transform: 'rotate(180deg)' } : undefined">
    <path v-for="(d, i) in P[name] || []" :key="i" :d="d" />
  </svg>
</template>

<style scoped>
.ico { display: inline-block; flex-shrink: 0; vertical-align: middle; }
</style>
