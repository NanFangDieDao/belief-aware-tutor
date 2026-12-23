<script setup lang="ts">
// 学生 › 班级（第 11 轮 U11-03；第 13 轮浅墨页头）：全部班级，新建、改名、删除、调整成员；每个班级写着开放给它的课程。
import { onMounted, ref } from 'vue'
import GroupsPanel from '@/components/teach/GroupsPanel.vue'
import PageBand from '@/components/PageBand.vue'
import StudentsTabs from '@/components/teach/StudentsTabs.vue'
import { api } from '@/api/client'
import type { GroupsOut } from '@/api/types'
import { toastError } from '@/ui'

const data = ref<GroupsOut | null>(null)
onMounted(async () => {
  try { data.value = await api.get<GroupsOut>('/groups') } catch (e) { toastError(e) }
})
</script>

<template>
  <div class="page">
    <StudentsTabs />
    <PageBand light>
      <template #title><h1>班级</h1></template>
      <template #sub>{{ data ? `${data.groups.length} 个班级 · ${data.students.length} 名学生` : '\u00a0' }}</template>
    </PageBand>
    <GroupsPanel :data="data" @update="data = $event" />
  </div>
</template>
