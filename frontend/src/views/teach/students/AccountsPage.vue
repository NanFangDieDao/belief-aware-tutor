<script setup lang="ts">
// 学生 › 账号（第 11 轮 U11-03；第 13 轮 U13-04 浅墨页头 + 横排生成工具条 + 整宽批次表）：生成学生账号（选班级或新建），
// 查看批次、停用、下载邀请码或导出名单。账号不挂课程：所在班级开放了哪门课，就能学哪门课。
import AccountBatches from '@/components/teach/AccountBatches.vue'
import PageBand from '@/components/PageBand.vue'
import StudentsTabs from '@/components/teach/StudentsTabs.vue'
</script>

<template>
  <div class="page">
    <StudentsTabs />
    <PageBand light>
      <template #title><h1>学生账号</h1></template>
    </PageBand>
    <AccountBatches role="student" />
  </div>
</template>
