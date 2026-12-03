<script setup lang="ts">
// ECharts 封装（DOC-04 6.3）：主题色取自 DOC-07 语义色；按需引入；每个图表提供文字说明（aria-label）
import { BarChart, LineChart, RadarChart, ScatterChart } from 'echarts/charts'
import { GridComponent, LegendComponent, MarkAreaComponent, MarkLineComponent, TooltipComponent } from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

echarts.use([LineChart, BarChart, ScatterChart, RadarChart, GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent, CanvasRenderer])

const props = defineProps<{ option: echarts.EChartsCoreOption; label: string; height?: number }>()
const el = ref<HTMLDivElement>()
const chart = shallowRef<echarts.ECharts>()
let ro: ResizeObserver | null = null

const BASE = {
  backgroundColor: 'transparent',
  textStyle: { fontFamily: "'Noto Sans SC', system-ui, sans-serif", color: '#9AA4BA' },
  tooltip: { backgroundColor: '#111729', borderColor: 'rgba(255,255,255,0.12)', textStyle: { color: '#E8EBF4', fontSize: 13 }, extraCssText: 'border-radius:12px;box-shadow:0 18px 40px -16px rgba(0,0,0,.7);' },
}

onMounted(() => {
  chart.value = echarts.init(el.value!, undefined, { renderer: 'canvas' })
  chart.value.setOption({ ...BASE, ...props.option } as echarts.EChartsCoreOption)
  ro = new ResizeObserver(() => chart.value?.resize())
  ro.observe(el.value!)
})
watch(() => props.option, (o) => chart.value?.setOption({ ...BASE, ...o } as echarts.EChartsCoreOption, true), { deep: true })
onBeforeUnmount(() => { ro?.disconnect(); chart.value?.dispose() })
defineExpose({ chart })
</script>

<template>
  <div ref="el" class="chart" role="img" :aria-label="label" :style="{ height: (height || 260) + 'px' }" />
</template>

<style scoped>
.chart { width: 100%; }
</style>
