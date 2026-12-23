<script setup lang="ts">
// 设置的标签条（DOC-07 3.2，增量 4；第 11 轮 U11-03 课程移出为独立入口）：模型与体检 / 数据导出 / 教师账号 三个面板共用一个“设置”入口，
// 标签条放在工具栏中部（settings.md：设置窗口用固定的工具栏切换面板）。各面板保留自己的地址，可直接打开与分享。
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'

const TABS = [
  { value: '/teach/settings/models', label: '模型与体检' },
  { value: '/teach/settings/export', label: '数据导出' },
  { value: '/teach/settings/teachers', label: '教师账号' },
]
const route = useRoute()
const router = useRouter()
// 体检报告、体检对比属于“模型与体检”
const cur = computed(() => TABS.find((t) => route.path.startsWith(t.value))?.value ?? TABS[0].value)
</script>

<template>
  <ToolbarItems area="center">
    <SegmentedControl :model-value="cur" label="设置" tabs :options="TABS" @update:model-value="(v) => router.push(v)" />
  </ToolbarItems>
</template>
