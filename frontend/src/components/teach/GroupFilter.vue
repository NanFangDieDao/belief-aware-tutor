<script setup lang="ts">
// 按班级筛选（第 8 轮 N8-05）：学情、学生、对话记录共用，选中的班级记在筛选条件里。只列这门课开放了的班级和本课学生所在的班级（W11-08），没有时不显示。
import { onMounted, ref } from 'vue'
import { api } from '@/api/client'
import type { GroupsOut } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { useInsights } from '@/stores/insights'

defineProps<{ bare?: boolean; chip?: boolean }>()
const auth = useAuth()
const ins = useInsights()
const groups = ref<GroupsOut['groups']>([])
onMounted(async () => {
  groups.value = (await api.get<GroupsOut>('/groups', { course: auth.course?.id }).catch(() => null))?.groups || []
  if (ins.group && !groups.value.some((g) => g.id === ins.group)) ins.group = null
})
</script>

<template>
  <select v-if="groups.length && chip" v-model.number="ins.group" class="fchip-sel" :class="{ on: ins.group }" aria-label="班级" data-test="group-filter">
    <option :value="null">全部班级</option>
    <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
  </select>
  <label v-else-if="groups.length" class="f" data-test="group-filter">
    <span v-if="!bare" class="label">班级</span>
    <select v-model.number="ins.group" class="select" :aria-label="bare ? '班级' : undefined">
      <option :value="null">全部班级</option>
      <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.name }}</option>
    </select>
  </label>
</template>

<style scoped>
.f { display: grid; gap: 4px; min-width: 140px; }
</style>
