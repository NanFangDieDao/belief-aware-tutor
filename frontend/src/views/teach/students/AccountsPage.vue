<script setup lang="ts">
// 学生 › 账号（第 11 轮 U11-03）：生成学生账号（选班级或新建），查看批次、停用、下载名单。
// 账号不挂课程：所在班级开放了哪门课，就能学哪门课。
import AccountBatches from '@/components/teach/AccountBatches.vue'
import StudentsTabs from '@/components/teach/StudentsTabs.vue'
</script>

<template>
  <div class="page">
    <StudentsTabs />
    <div class="page-head"><div><h1>学生账号</h1></div></div>
    <AccountBatches role="student" />
  </div>
</template>
