<script setup lang="ts">
// 还没有课程（第 16 轮 R16-16，DOC-07 5.32）：学生、对话记录、数据导出这类跟着当前课程取数的页面，
// 没有课程时由外壳换成这一页：保留页面大标题，下面一张空状态卡，直接去新建课程。页面本身不挂载，也就不会发请求。
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'

defineProps<{ title: string; icon?: string }>()
</script>

<template>
  <div class="page">
    <PageBand :title="title" light />
    <section class="surface panel">
      <EmptyState :icon="icon || 'book'" title="还没有课程">
        <RouterLink class="btn btn-primary" to="/teach/courses">新建课程<Icon name="arrow" :size="15" /></RouterLink>
      </EmptyState>
    </section>
  </div>
</template>
