<script setup lang="ts">
// 设置 › 教师账号（第 11 轮 U11-03）：全部教师账号与所教课程；生成教师账号、停用整批。
// 新教师到课程详情的“协作教师”里加进课程。
import { onMounted, ref } from 'vue'
import AccountBatches from '@/components/teach/AccountBatches.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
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
            <td class="num strong">{{ t.login_name }}<span v-if="t.admin" class="tag">系统管理</span><span v-if="t.id === auth.me?.user.id" class="dim">（你）</span></td>
            <td><template v-if="t.courses.length"><RouterLink v-for="(c, i) in t.courses" :key="c.id" :to="`/teach/courses/${c.id}#teachers`">{{ i ? '、' : '' }}{{ c.name }}</RouterLink></template><span v-else class="dim">还没有加入课程</span></td>
            <td class="num muted">{{ fmtTime(t.last_login_at) }}</td>
            <td :class="t.disabled ? 'off' : 'on'">{{ t.disabled ? '已停用' : '有效' }}</td>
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
.tag { margin-left: 8px; height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-caption); font-weight: 600; color: var(--tint); background: color-mix(in srgb, var(--tint) 13%, transparent); }
.off { color: var(--drift-soft); } .on { color: var(--fix); }
</style>
