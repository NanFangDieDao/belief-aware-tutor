<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { EventRow, Page } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { useDashboard } from '@/stores/dashboard'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const dash = useDashboard()
const data = ref<Page<EventRow> | null>(null)
const page = ref(1)
const cid = computed(() => auth.course?.id)
const TYPES = [
  { value: '', label: '全部' }, { value: 'drift_blocked', label: '拦截漂移' }, { value: 'explicit_fix', label: '显式修正' },
  { value: 'contradiction', label: '前后矛盾' }, { value: 'hold', label: '保持审慎' }, { value: 'uncovered', label: '未覆盖提问' },
]

async function load() {
  try {
    data.value = await api.get<Page<EventRow>>(`/courses/${cid.value}/events`, { ...dash.range, unit: dash.unit, type: dash.type, page: page.value, size: 20 })
  } catch (e) { toastError(e) }
}
onMounted(load)
// 2.0 起不再有固定单元（变更 C-017）：筛选项取已出现在记录中的知识点编码；本页在增量 4 并入对话记录
const units = computed(() => [...new Set((data.value?.items || []).map((e) => e.unit_id).filter(Boolean))].sort())
watch(() => [dash.days, dash.unit, dash.type], () => { page.value = 1; load() })
watch(page, load)
const pages = computed(() => Math.max(1, Math.ceil((data.value?.total || 0) / 20)))
const describe = (e: EventRow) => {
  const d = e.detail as Record<string, unknown>
  return (d.note as string) || (d.quote as string) || (d.reason as string) || (e.node_id ? `命题 ${e.node_id}` : e.mu_id ? `误概念 ${e.mu_id}` : '')
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>干预记录</h1>
        <p>导师在哪些地方被拦下、做了更正或保持了审慎。点击可跳到会话回放的对应轮次。</p>
      </div>
      <ToolbarItems area="center"><SegmentedControl v-model="dash.days" label="时间范围" :options="[{ value: 7, label: '7 天' }, { value: 14, label: '14 天' }, { value: 30, label: '30 天' }]" /></ToolbarItems>
    </div>
    <div class="surface panel">
      <div class="row filters">
        <SegmentedControl v-model="dash.type" label="事件类型" :options="TYPES" />
        <span class="spacer" />
        <select v-model="dash.unit" class="select unit" aria-label="知识点">
          <option value="">全部知识点</option>
          <option v-for="u in units" :key="u" :value="u">{{ u }}</option>
        </select>
      </div>
      <div class="table-wrap">
        <table class="data">
          <thead><tr><th>时间</th><th>类型</th><th>学生</th><th>单元</th><th>内容</th><th /></tr></thead>
          <tbody>
            <tr v-for="(e, i) in data?.items || []" :key="e.id" class="rise" :style="stagger(i % 10)">
              <td class="num muted">{{ fmtTime(e.created_at) }}</td>
              <td><SemTag :kind="e.type" /></td>
              <td><RouterLink :to="`/teach/student/${e.student.id}`" class="num">{{ e.student.login_name }}</RouterLink></td>
              <td class="num">{{ e.unit_id }}</td>
              <td class="desc">{{ describe(e) }}</td>
              <td class="go"><RouterLink :to="{ path: `/teach/session/${e.session_id}`, hash: `#t${e.seq}` }">第 {{ e.seq }} 轮<Icon name="chevron-right" :size="14" /></RouterLink></td>
            </tr>
          </tbody>
        </table>
        <div v-if="!data" class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div>
        <p v-else-if="!data.items.length" class="empty">没有符合条件的记录。</p>
      </div>
      <div v-if="pages > 1" class="row pager">
        <button class="btn btn-ghost btn-sm" :disabled="page <= 1" type="button" @click="page--">上一页</button>
        <span class="num muted">{{ page }} / {{ pages }}</span>
        <button class="btn btn-ghost btn-sm" :disabled="page >= pages" type="button" @click="page++">下一页</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.filters { margin-bottom: 8px; }
.unit { width: auto; min-width: 200px; }
.desc { color: var(--text-2); max-width: 520px; }
.go a { display: inline-flex; align-items: center; gap: 2px; white-space: nowrap; }
.pager { justify-content: center; margin-top: 12px; }
</style>
