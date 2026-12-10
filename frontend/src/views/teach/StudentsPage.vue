<script setup lang="ts">
// 学生（DOC-07 3.0 第 5.4 节，FR-DSH-06）：匿名账号、最近活动、对话数、练习通过率、持有误解数。时间范围在工具栏中部。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'
import GroupFilter from '@/components/teach/GroupFilter.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { StudentRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { useInsights } from '@/stores/insights'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const ins = useInsights()
const cid = computed(() => auth.course?.id)
const rows = ref<StudentRow[] | null>(null)
async function load() {
  try { rows.value = await api.get<StudentRow[]>(`/courses/${cid.value}/students`, { ...ins.range, group: ins.group }) } catch (e) { toastError(e) }
}
onMounted(load)
watch(() => [ins.days, ins.group], load)
const pct = (x: number | null) => (x === null ? '—' : `${Math.round(x * 100)}%`)
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>学生</h1>
        <p>{{ rows ? `${rows.length} 名学生` : '\u00a0' }}</p>
      </div>
      <GroupFilter bare />
      <ToolbarItems area="center">
        <SegmentedControl v-model="ins.days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }, { value: 0, label: '全部' }]" />
      </ToolbarItems>
    </div>
    <section class="surface panel table-wrap rise">
      <table class="data">
        <thead><tr><th>学生</th><th>最近活动</th><th class="r">对话</th><th class="r">轮数</th><th class="r">练习提交</th><th class="r">通过率</th><th class="r">仍有误解</th><th /></tr></thead>
        <tbody>
          <tr v-for="(s, i) in rows || []" :key="s.id" class="rise" :style="stagger(i % 10)">
            <td><RouterLink :to="`/teach/students/${s.id}`" class="num strong">{{ s.login_name }}</RouterLink></td>
            <td class="num muted">{{ fmtTime(s.last_active_at) }}</td>
            <td class="num r">{{ s.conversations }}</td>
            <td class="num r">{{ s.turns }}</td>
            <td class="num r">{{ s.submissions }}</td>
            <td class="num r" :class="{ bad: s.pass_rate !== null && s.pass_rate < 0.6 }">{{ pct(s.pass_rate) }}</td>
            <td class="num r"><span v-if="s.misconceptions" class="mu">{{ s.misconceptions }}</span><span v-else class="dim">0</span></td>
            <td class="go"><RouterLink :to="`/teach/students/${s.id}`" :aria-label="`查看 ${s.login_name}`"><Icon name="chevron-right" :size="14" /></RouterLink></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!rows" class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div>
      <p v-else-if="!rows.length" class="empty"><Icon name="people" :size="28" /><br />还没有学生　<RouterLink to="/teach/settings/people">生成邀请码</RouterLink></p>
    </section>
  </div>
</template>

<style scoped>
.r { text-align: right; }
.strong { font-weight: 600; }
.bad { color: var(--drift-soft); }
.mu { display: inline-block; min-width: 22px; padding: 1px 7px; border-radius: var(--r-tag); background: color-mix(in srgb, var(--pressure) 12%, transparent); color: var(--pressure); font-weight: 600; text-align: center; }
.go a { display: inline-grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; color: var(--text-muted); }
.go a:hover { background: var(--fill); color: var(--text); }
.empty .ico { color: var(--text-dim); margin-bottom: 6px; }
</style>
