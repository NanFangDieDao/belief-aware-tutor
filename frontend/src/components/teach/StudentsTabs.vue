<script setup lang="ts">
// “学生”的标签条（第 11 轮 U11-03）：名单 / 班级 / 账号，放在工具栏中部，与“设置”的做法一致。各标签保留自己的地址。
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'

const TABS = [
  { value: '/teach/students', label: '名单' },
  { value: '/teach/students/groups', label: '班级' },
  { value: '/teach/students/accounts', label: '账号' },
]
const route = useRoute()
const router = useRouter()
const cur = computed(() => TABS.find((t) => t.value === route.path)?.value ?? TABS[0].value)
</script>

<template>
  <ToolbarItems area="center">
    <SegmentedControl :model-value="cur" label="学生" tabs :options="TABS" @update:model-value="(v) => router.push(v)" />
  </ToolbarItems>
</template>
