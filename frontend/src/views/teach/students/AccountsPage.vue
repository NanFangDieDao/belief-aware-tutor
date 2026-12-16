<script setup lang="ts">
// 学生 › 账号（第 11 轮 U11-03；第 13 轮 U13-04 浅墨页头 + 横排生成工具条 + 整宽批次表）：生成学生账号（选班级或新建），
// 查看批次、停用、下载邀请码或导出名单。账号不挂课程：所在班级开放了哪门课，就能学哪门课。
import { ref } from 'vue'
import AccountBatches from '@/components/teach/AccountBatches.vue'
import PageBand from '@/components/PageBand.vue'
import StudentsTabs from '@/components/teach/StudentsTabs.vue'

const counts = ref<{ batches: number; active: number } | null>(null)
</script>

<template>
  <div class="page">
    <StudentsTabs />
    <PageBand light>
      <template #title><h1>学生账号</h1></template>
      <template v-if="counts" #sub><span class="num" data-test="accounts-count">{{ counts.batches }} 批 · {{ counts.active }} 个账号有效</span></template>
    </PageBand>
    <AccountBatches role="student" @counts="counts = $event" />
  </div>
</template>
