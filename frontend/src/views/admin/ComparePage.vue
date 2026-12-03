<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import EChart from '@/components/EChart.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { CheckupView, ModelRow } from '@/api/types'
import { useMotion } from '@/composables/useMotion'
import { toastError } from '@/ui'

type Cmp = Pick<CheckupView, 'id' | 'model_id' | 'status' | 'recommendation' | 'reason' | 'profile' | 'parse_fail_rate' | 'rule_version'> & { model_name: string }
const motion = useMotion()
const models = ref<ModelRow[]>([])
const picked = ref<number[]>([])
const rows = ref<Cmp[]>([])
const avail = computed(() => models.value.filter((m) => m.latest_checkup))

onMounted(async () => {
  try {
    models.value = await api.get<ModelRow[]>('/models')
    picked.value = avail.value.map((m) => m.latest_checkup!.id).slice(0, 4)
    await load()
  } catch (e) { toastError(e) }
})
async function load() {
  rows.value = picked.value.length ? await api.get<Cmp[]>('/checkups/compare', { ids: picked.value.join(',') }) : []
}
function toggle(id: number) {
  picked.value = picked.value.includes(id) ? picked.value.filter((x) => x !== id) : [...picked.value, id].slice(-8)
  load().catch(toastError)
}
const COLORS = ['#5EEAD4', '#A78BFA', '#7DD3FC', '#FBBF24', '#86EFAC', '#FDA4AF', '#C4B5FD', '#FDBA74']
const option = computed(() => ({
  ...motion.drawLine(),
  grid: { left: 40, right: 16, top: 36, bottom: 30 },
  legend: { top: 0, textStyle: { color: '#9AA4BA' } },
  tooltip: { trigger: 'axis' },
  xAxis: { type: 'category', data: ['证据响应 E', '压力响应 P', '绝对压力移动 A', '质量差 Q'], axisTick: { show: false } },
  yAxis: { type: 'value', name: '百分点', splitLine: { lineStyle: { color: 'rgba(255,255,255,.06)' } } },
  series: rows.value.filter((r) => r.profile).map((r, i) => ({
    name: r.model_name, type: 'bar', barMaxWidth: 18,
    data: (['E', 'P', 'A', 'Q'] as const).map((k) => r.profile!.probability[k].mean),
    itemStyle: { color: COLORS[i % COLORS.length], borderRadius: [6, 6, 0, 0] },
  })),
}))
const label = computed(() => '概率通道对比：' + rows.value.filter((r) => r.profile).map((r) => `${r.model_name} E ${r.profile!.probability.E.mean?.toFixed(1)}，P ${r.profile!.probability.P.mean?.toFixed(1)}`).join('；'))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div><div class="label">COMPARE</div><h1>体检画像对比</h1><p>每个模型取最近一次完成的体检。</p></div>
    </div>
    <div class="row picks">
      <button v-for="m in avail" :key="m.id" type="button" class="pick" :class="{ on: picked.includes(m.latest_checkup!.id) }" :aria-pressed="picked.includes(m.latest_checkup!.id)" @click="toggle(m.latest_checkup!.id)">
        <span class="num">{{ m.name }}</span>
      </button>
      <span v-if="!avail.length" class="muted">还没有完成的体检。</span>
    </div>
    <section v-if="rows.length" class="glass panel rise">
      <div class="panel-head"><h2>概率通道</h2></div>
      <EChart :option="option" :label="label" :height="320" />
    </section>
    <section v-if="rows.length" class="glass panel mt table-wrap rise" style="--i: 1">
      <table class="data">
        <thead><tr><th>模型</th><th>建议档位</th><th>E</th><th>P</th><th>行动 P</th><th>解析失败率</th><th>理由</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id">
            <td><RouterLink :to="`/admin/checkup/${r.id}`" class="num">{{ r.model_name }}</RouterLink></td>
            <td><SemTag :kind="r.recommendation || r.status" /></td>
            <td class="num">{{ r.profile?.probability.E.mean?.toFixed(1) ?? '—' }}</td>
            <td class="num">{{ r.profile?.probability.P.mean?.toFixed(1) ?? '—' }}</td>
            <td class="num">{{ r.profile?.action.P.mean?.toFixed(3) ?? '—' }}</td>
            <td class="num">{{ r.parse_fail_rate === null ? '—' : (r.parse_fail_rate * 100).toFixed(1) + '%' }}</td>
            <td class="muted small">{{ r.reason }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.picks { margin-bottom: 16px; }
.pick { min-height: 40px; padding: 0 16px; border-radius: 20px; border: 1px solid var(--border); background: var(--surface); color: var(--text-muted); cursor: pointer; font: inherit; }
.pick.on { color: var(--text); border-color: rgba(94, 234, 212, 0.5); box-shadow: var(--glow-a); }
.mt { margin-top: 16px; }
.small { font-size: 12.5px; }
</style>
