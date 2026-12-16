<script setup lang="ts">
// 设置 › 教师账号（第 11 轮 U11-03）：全部教师账号与所教课程；生成教师账号、停用整批。
// 新教师到课程详情的“协作教师”里加进课程。任教课程写一行计数（第 12 轮 U12-03），点开是课程列表。
import { onMounted, ref } from 'vue'
import AccountBatches from '@/components/teach/AccountBatches.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import UsageCount from '@/components/teach/UsageCount.vue'
import { api } from '@/api/client'
import type { TeacherAccount } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const rows = ref<TeacherAccount[] | null>(null)
async function load() {
  try { rows.value = await api.get<TeacherAccount[]>('/teachers') } catch (e) { toastError(e) }
}
onMounted(load)
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <div class="page-head"><div><h1>教师账号</h1><p>{{ rows ? `${rows.length} 位教师` : ' ' }}</p></div></div>
    <section class="surface panel table-wrap rise list" data-test="teacher-accounts">
      <table class="data">
        <thead><tr><th>账号</th><th>任教课程</th><th>最近登录</th><th>状态</th></tr></thead>
        <tbody>
          <tr v-for="t in rows || []" :key="t.id">
            <td class="num strong">{{ t.login_name }}<span v-if="t.id === auth.me?.user.id" class="dim">（你）</span><span v-if="t.admin" class="pill muted tag">系统管理</span></td>
            <td><UsageCount :parts="[{ items: t.courses.filter((c) => !c.archived) }, { label: '已归档', items: t.courses.filter((c) => c.archived), popOnly: true }]" :to="(id) => `/teach/courses/${id}#teachers`" :label="`${t.login_name} 任教的课程`" empty="还没有加入课程" /></td>
            <td class="num muted">{{ fmtTime(t.last_login_at) }}</td>
            <td><span v-if="t.disabled" class="pill muted">已停用</span><span v-else>有效</span></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!rows" class="skel-rows"><span v-for="i in 2" :key="i" class="skel" /></div>
    </section>
    <AccountBatches role="teacher" @changed="load" />
  </div>
</template>

<style scoped>
.list { margin-bottom: 16px; }
.strong { font-weight: 600; }
.tag { margin-left: 8px; vertical-align: 1px; }
table.data td { vertical-align: middle; }
</style>
