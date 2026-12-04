<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { Level, Page, StudentRef, StudentRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

interface Row { id: number; student: StudentRef; unit_id: string; title: string; guard_level: Level; turns: number; started_at: string; last_active_at: string }
const auth = useAuth()
const cid = computed(() => auth.course?.id)
const data = ref<Page<Row> | null>(null)
const students = ref<StudentRow[]>([])
const page = ref(1)
const tab = ref<'sessions' | 'students'>('sessions')

async function load() {
  try { data.value = await api.get<Page<Row>>(`/courses/${cid.value}/sessions`, { page: page.value, size: 20 }) } catch (e) { toastError(e) }
}
onMounted(async () => {
  load()
  students.value = await api.get<StudentRow[]>(`/courses/${cid.value}/students`).catch(() => [])
})
watch(page, load)
const pages = computed(() => Math.max(1, Math.ceil((data.value?.total || 0) / 20)))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>会话与学生</h1>
        <p>学生只以匿名账号显示。</p>
      </div>
      <div class="seg-like" role="tablist">
        <button role="tab" type="button" :aria-selected="tab === 'sessions'" :class="{ on: tab === 'sessions' }" @click="tab = 'sessions'">会话</button>
        <button role="tab" type="button" :aria-selected="tab === 'students'" :class="{ on: tab === 'students' }" @click="tab = 'students'">学生</button>
      </div>
    </div>
    <section v-if="tab === 'sessions'" class="surface panel table-wrap">
      <table class="data">
        <thead><tr><th>学生</th><th>单元</th><th>档位</th><th>轮数</th><th>开始</th><th>最近活动</th><th /></tr></thead>
        <tbody>
          <tr v-for="(s, i) in data?.items || []" :key="s.id" class="rise" :style="stagger(i % 10)">
            <td><RouterLink :to="`/teach/student/${s.student.id}`" class="num">{{ s.student.login_name }}</RouterLink></td>
            <td><span class="label">{{ s.unit_id }}</span> {{ s.title }}</td>
            <td><SemTag :kind="s.guard_level" /></td>
            <td class="num">{{ s.turns }}</td>
            <td class="num muted">{{ fmtTime(s.started_at) }}</td>
            <td class="num muted">{{ fmtTime(s.last_active_at) }}</td>
            <td class="go"><RouterLink :to="`/teach/session/${s.id}`">回放<Icon name="chevron-right" :size="14" /></RouterLink></td>
          </tr>
        </tbody>
      </table>
      <p v-if="data && !data.items.length" class="empty">还没有会话。</p>
      <div v-if="pages > 1" class="row pager">
        <button class="btn btn-ghost btn-sm" :disabled="page <= 1" type="button" @click="page--">上一页</button>
        <span class="num muted">{{ page }} / {{ pages }}</span>
        <button class="btn btn-ghost btn-sm" :disabled="page >= pages" type="button" @click="page++">下一页</button>
      </div>
    </section>
    <section v-else class="surface panel table-wrap">
      <table class="data">
        <thead><tr><th>学生</th><th>会话</th><th>轮数</th><th>举证</th><th>施压</th><th>活跃误概念</th><th>最近活动</th></tr></thead>
        <tbody>
          <tr v-for="(s, i) in students" :key="s.id" class="rise" :style="stagger(i % 10)">
            <td><RouterLink :to="`/teach/student/${s.id}`" class="num">{{ s.login_name }}</RouterLink><span v-if="s.display_name && s.display_name !== s.login_name" class="dim"> {{ s.display_name }}</span></td>
            <td class="num">{{ s.sessions }}</td>
            <td class="num">{{ s.turns }}</td>
            <td class="num ev">{{ s.evidence }}</td>
            <td class="num pr">{{ s.pressure }}</td>
            <td><span v-if="!s.active_misconceptions.length" class="dim">—</span><span v-for="m in s.active_misconceptions" :key="m" class="mu num">{{ m }}</span></td>
            <td class="num muted">{{ fmtTime(s.last_active_at) }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.seg-like { display: inline-flex; padding: 2px; border-radius: 9px; background: var(--fill); }
.seg-like button { min-height: calc(var(--ctl-h) - 6px); min-width: 88px; padding: 0 16px; border-radius: 7px; border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-subhead); font-weight: 500; cursor: pointer; }
.seg-like button.on { background: var(--seg-on); font-weight: 600; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12); }
.pager { justify-content: center; margin-top: 12px; }
.go a { display: inline-flex; align-items: center; gap: 2px; white-space: nowrap; }
.ev { color: var(--evidence); } .pr { color: var(--pressure); }
.mu { display: inline-block; margin: 0 6px 4px 0; padding: 1px 8px; border-radius: var(--r-tag); background: color-mix(in srgb, var(--violet) 14%, transparent); color: var(--violet); font-size: var(--fs-footnote); font-weight: 600; }
</style>
