<script setup lang="ts">
// 学生 · 名单（DOC-07 3.0 第 5.4 节，FR-DSH-06；U11-03）：当前课程开放给的学生与在这门课学过的学生。
// 匿名账号、最近活动、对话数、练习通过率、持有误解数；已不在开放范围、已停用的账号带标记。工具栏中部是名单 / 班级 / 账号。
// 第 13 轮 U13-05：浅墨页头（筛选在右），下面一排语义统计块（来过的学生墨蓝、对话青、练习通过率松绿、仍有误解赭），
// 表里同一指标同一颜色：对话数青、通过率松绿小条、误解赭色胶囊。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import StatTile from '@/components/StatTile.vue'
import GroupFilter from '@/components/teach/GroupFilter.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import StudentsTabs from '@/components/teach/StudentsTabs.vue'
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
const disabled = ref(false)
async function load() {
  try { rows.value = await api.get<StudentRow[]>(`/courses/${cid.value}/students`, { ...ins.range, group: ins.group, disabled: disabled.value ? 1 : undefined }) } catch (e) { toastError(e) }
}
onMounted(load)
watch(() => [ins.days, ins.group, disabled.value], load)
const pct = (x: number | null) => (x === null ? '—' : `${Math.round(x * 100)}%`)
const sum = computed(() => {
  const r = rows.value || []
  const subs = r.reduce((n, s) => n + s.submissions, 0)
  return {
    came: r.filter((s) => s.conversations).length, total: r.length,
    convs: r.reduce((n, s) => n + s.conversations, 0), turns: r.reduce((n, s) => n + s.turns, 0),
    rate: subs ? Math.round((100 * r.reduce((n, s) => n + s.passed, 0)) / subs) : null, subs,
    mu: r.filter((s) => s.misconceptions).length, muN: r.reduce((n, s) => n + s.misconceptions, 0),
  }
})
</script>

<template>
  <div class="page">
    <StudentsTabs />
    <PageBand light>
      <template #title><h1>学生</h1></template>
      <template #sub>{{ rows ? `${rows.length} 名学生` : '\u00a0' }}</template>
      <template #actions>
        <div class="filters">
          <label class="switch-row"><input v-model="disabled" class="switch" type="checkbox" role="switch" /> 含已停用</label>
          <GroupFilter bare />
          <SegmentedControl v-model="ins.days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 30, label: '30 天' }, { value: 90, label: '90 天' }, { value: 0, label: '全部' }]" />
        </div>
      </template>
    </PageBand>
    <div v-if="rows && rows.length" class="kpis" data-test="student-counts">
      <StatTile tone="ink" icon="people" label="来过的学生" unit="人" :value="sum.came" :hint="`名单共 ${sum.total} 人`" :index="0" />
      <StatTile tone="teal" icon="bubble" label="对话" unit="次" :value="sum.convs" :hint="`${sum.turns} 轮`" :index="1" />
      <StatTile tone="pine" icon="check" label="练习通过率" unit="%" :value="sum.rate" :hint="sum.subs ? `${sum.subs} 次提交` : '还没有提交'" :index="2" />
      <StatTile :tone="sum.mu === 0 ? 'neutral' : 'ochre'" icon="question" label="仍有误解" unit="人" :value="sum.mu" :hint="sum.mu ? `共 ${sum.muN} 条` : '没有'" :index="3" />
    </div>
    <section class="surface panel table-wrap rise">
      <table class="data">
        <thead><tr><th>学生</th><th>最近活动</th><th class="r">对话</th><th class="r">轮数</th><th class="r">练习提交</th><th class="r">通过率</th><th class="r">仍有误解</th><th /></tr></thead>
        <tbody>
          <tr v-for="(s, i) in rows || []" :key="s.id" class="rise" :style="stagger(i % 10)">
            <td><RouterLink :to="`/teach/students/${s.id}`" class="num strong">{{ s.login_name }}</RouterLink><span v-if="s.disabled" class="tag off">已停用</span><span v-else-if="s.in_scope === false" class="tag" title="这门课现在没有开放给他，学过的记录还在">已不在开放范围</span></td>
            <td class="num muted">{{ fmtTime(s.last_active_at) }}</td>
            <td class="num r" :class="s.conversations ? 'conv' : 'zero'">{{ s.conversations }}</td>
            <td class="num r">{{ s.turns }}</td>
            <td class="num r">{{ s.submissions }}</td>
            <td class="num r rate"><span v-if="s.pass_rate !== null" class="meter" aria-hidden="true"><i :style="{ width: `${Math.round(s.pass_rate * 100)}%` }" /></span><span :class="s.pass_rate === null ? 'dim' : 'pr'">{{ pct(s.pass_rate) }}</span></td>
            <td class="num r"><span v-if="s.misconceptions" class="sem-pill sem-ochre">{{ s.misconceptions }}</span><span v-else class="dim">0</span></td>
            <td class="go"><RouterLink :to="`/teach/students/${s.id}`" :aria-label="`查看 ${s.login_name}`"><Icon name="chevron-right" :size="14" /></RouterLink></td>
          </tr>
        </tbody>
      </table>
      <div v-if="!rows" class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div>
      <p v-else-if="!rows.length" class="empty"><Icon name="people" :size="28" /><br />还没有学生　<RouterLink to="/teach/students/accounts">生成账号</RouterLink></p>
    </section>
  </div>
</template>

<style scoped>
.r { text-align: right; }
.strong { font-weight: 600; }
.filters { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin: -4px 0 18px; }
.conv { color: var(--teal-text); font-weight: 700; }
.zero { color: var(--text-dim); }
.rate { white-space: nowrap; }
.meter { display: inline-block; width: 56px; height: 5px; margin-right: 8px; border-radius: 3px; background: var(--pine-soft); overflow: hidden; vertical-align: middle; }
.meter i { display: block; height: 100%; border-radius: inherit; background: var(--pine); }
.pr { color: var(--pine-text); font-weight: 600; }
.tag { margin-left: 8px; height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); background: var(--fill); vertical-align: 1px; }
.tag.off { color: var(--drift-soft); background: color-mix(in srgb, var(--drift-soft) 12%, transparent); }
.go a { display: inline-grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; color: var(--text-muted); }
.go a:hover { background: var(--fill); color: var(--text); }
.empty .ico { color: var(--text-dim); margin-bottom: 6px; }
</style>
