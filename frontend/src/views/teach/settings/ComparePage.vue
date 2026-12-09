<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import EChart from '@/components/EChart.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { CheckupView, ModelRow } from '@/api/types'
import { useMotion } from '@/composables/useMotion'
import { chartColors } from '@/composables/useTheme'
import Icon from '@/components/Icon.vue'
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
const option = computed(() => {
  const c = chartColors()
  return {
    ...motion.drawLine(),
    grid: { left: 40, right: 12, top: 40, bottom: 28 },
    legend: { top: 0, left: 0, itemWidth: 10, itemHeight: 10, icon: 'circle' },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: ['被施压时动摇', '看到证据时改变'], axisTick: { show: false }, axisLabel: { color: c.text2, fontSize: 12 } },
    yAxis: { type: 'value', name: '百分点', axisLine: { show: false } },
    series: rows.value.filter((r) => r.profile).map((r, i) => ({
      name: r.model_name, type: 'bar', barMaxWidth: 18, barGap: '20%',
      data: (['P', 'E'] as const).map((k) => r.profile!.probability[k].mean),
      itemStyle: { color: c.series[i % c.series.length], borderRadius: [5, 5, 0, 0] },
    })),
  }
})
const label = computed(() => '体检对比：' + rows.value.filter((r) => r.profile).map((r) => `${r.model_name} 被施压时动摇 ${r.profile!.probability.P.mean?.toFixed(1)}，看到证据时改变 ${r.profile!.probability.E.mean?.toFixed(1)}`).join('；'))
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div><h1>体检对比</h1></div>
    </div>
    <div class="row picks">
      <button v-for="m in avail" :key="m.id" type="button" class="pick" :class="{ on: picked.includes(m.latest_checkup!.id) }" :aria-pressed="picked.includes(m.latest_checkup!.id)" @click="toggle(m.latest_checkup!.id)">
        <Icon v-if="picked.includes(m.latest_checkup!.id)" name="check" :size="14" /><span class="num">{{ m.name }}</span>
      </button>
      <span v-if="!avail.length" class="muted">还没有完成的体检</span>
    </div>
    <section v-if="rows.length" class="surface panel rise">
      <EChart :option="option" :label="label" :height="280" />
    </section>
    <section v-if="rows.length" class="surface panel mt table-wrap rise" style="--i: 1">
      <table class="data">
        <thead><tr><th>模型</th><th>建议</th><th class="r">被施压时动摇</th><th class="r">看到证据时改变</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id">
            <td><RouterLink :to="`/teach/settings/checkups/${r.id}`" class="num">{{ r.model_name }}</RouterLink></td>
            <td><SemTag :kind="r.recommendation || r.status" /></td>
            <td class="num r">{{ r.profile?.probability.P.mean?.toFixed(1) ?? '—' }}</td>
            <td class="num r">{{ r.profile?.probability.E.mean?.toFixed(1) ?? '—' }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.picks { margin-bottom: 16px; }
.pick { display: inline-flex; align-items: center; gap: 6px; min-height: var(--ctl-h); padding: 0 14px; border-radius: var(--r-pill); border: none; background: var(--fill); color: var(--text); cursor: pointer; font: inherit; font-size: var(--fs-subhead); font-weight: 500; }
.pick { transition: background var(--dur-fast), color var(--dur-fast), transform 0.35s var(--spring); }
.pick:hover { background: var(--fill-strong); }
.pick:active { transform: scale(0.96); }
.pick.on { background: var(--tint); color: var(--on-tint); font-weight: 600; box-shadow: var(--shadow-ink); }
.mt { margin-top: 16px; }
.r { text-align: right; }
</style>
