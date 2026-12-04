<script setup lang="ts">
// ECharts 封装（DOC-04 6.3、DOC-07 2.0 第 5 节）：坐标轴、网格、图例与提示框的颜色取自设计令牌，
// 随系统外观切换重绘；按需引入；每个图表提供文字说明（aria-label）
import { BarChart, LineChart, RadarChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { chartColors, scheme } from '@/composables/useTheme'

echarts.use([LineChart, BarChart, ScatterChart, RadarChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, CanvasRenderer])

const props = defineProps<{ option: echarts.EChartsCoreOption; label: string; height?: number }>()
const el = ref<HTMLDivElement>()
const chart = shallowRef<echarts.ECharts>()
let ro: ResizeObserver | null = null

type Opt = Record<string, unknown>
// 苹果“图表”的观感：细网格、无发光、坐标轴文字用说明色；页面传入的样式优先
function themed(o: echarts.EChartsCoreOption) {
  const c = chartColors()
  const axis = (a: unknown): unknown => {
    if (Array.isArray(a)) return a.map(axis)
    if (!a || typeof a !== 'object') return a
    const x = a as Opt
    return {
      ...x,
      axisLabel: { color: c.muted, fontSize: 11, ...(x.axisLabel as Opt) },
      axisLine: { ...(x.axisLine as Opt), lineStyle: { color: c.axis, ...((x.axisLine as Opt)?.lineStyle as Opt) } },
      splitLine: { ...(x.splitLine as Opt), lineStyle: { color: c.grid, ...((x.splitLine as Opt)?.lineStyle as Opt) } },
      nameTextStyle: { color: c.muted, fontSize: 11, ...(x.nameTextStyle as Opt) },
    }
  }
  const src = o as Opt
  return {
    backgroundColor: 'transparent',
    textStyle: { fontFamily: getComputedStyle(document.body).fontFamily, color: c.muted },
    ...src,
    xAxis: axis(src.xAxis), yAxis: axis(src.yAxis),
    legend: src.legend ? { itemGap: 14, ...(src.legend as Opt), textStyle: { color: c.text2, fontSize: 12, ...((src.legend as Opt).textStyle as Opt) } } : undefined,
    tooltip: src.tooltip ? {
      // 提示框属于功能层：玻璃材质、圆角 12，跟随指针时带缓动
      backgroundColor: 'transparent', borderWidth: 0, padding: [8, 12], textStyle: { color: c.text, fontSize: 13 }, transitionDuration: 0.25,
      extraCssText: 'border-radius:12px;background:var(--glass-strong);backdrop-filter:var(--glass-blur);-webkit-backdrop-filter:var(--glass-blur);border:0.5px solid var(--glass-edge);box-shadow:inset 0 1px 0 var(--glass-hi),var(--shadow-float);',
      axisPointer: { type: 'line', lineStyle: { color: c.axis, width: 1 } }, ...(src.tooltip as Opt),
    } : undefined,
  } as echarts.EChartsCoreOption
}

onMounted(() => {
  chart.value = echarts.init(el.value!, undefined, { renderer: 'canvas' })
  chart.value.setOption(themed(props.option))
  ro = new ResizeObserver(() => chart.value?.resize())
  ro.observe(el.value!)
})
watch([() => props.option, scheme], () => chart.value?.setOption(themed(props.option), true), { deep: true })
onBeforeUnmount(() => { ro?.disconnect(); chart.value?.dispose() })
defineExpose({ chart })
</script>

<template>
  <div ref="el" class="chart" role="img" :aria-label="label" :style="{ height: (height || 260) + 'px' }" />
</template>

<style scoped>
.chart { width: 100%; }
</style>
