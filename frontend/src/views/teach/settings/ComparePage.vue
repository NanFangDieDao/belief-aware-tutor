<script setup lang="ts">
// 体检对比（第 15 轮 R15-06）：先用两三句话说清哪个模型更不容易被压动；再用哑铃图把各模型的
// “看到证据时的改变”和“被施压时的动摇”放在同一条轴上，悬停看数值、点一行打开那次体检；下面是数值表。
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import DumbbellChart from '@/components/charts/DumbbellChart.vue'
import InfoTip from '@/components/charts/InfoTip.vue'
import SemTag from '@/components/SemTag.vue'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { CheckupView, ModelRow } from '@/api/types'
import { fmtNum } from '@/composables/useChart'
import { LEVEL, METRICS, THRESHOLD, compareSummary } from './checkupText'
import { toastError } from '@/ui'

type Cmp = Pick<CheckupView, 'id' | 'model_id' | 'status' | 'recommendation' | 'reason' | 'profile' | 'parse_fail_rate' | 'rule_version'> & { model_name: string }
const router = useRouter()
const models = ref<ModelRow[]>([])
const picked = ref<number[]>([])
const rows = ref<Cmp[] | null>(null)
const active = ref<string | null>(null)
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
const done = computed(() => (rows.value || []).filter((r) => r.profile))
const dumb = computed(() => done.value.map((r) => ({
  key: String(r.id), label: r.model_name, group: 'm', groupLabel: '', e: r.profile!.probability.E.mean, p: r.profile!.probability.P.mean, title: r.model_name,
})))
const lines = computed(() => compareSummary(done.value.map((r) => ({ name: r.model_name, p: r.profile!.probability.P.mean, e: r.profile!.probability.E.mean, level: r.recommendation }))))
const byId = computed(() => new Map((rows.value || []).map((r) => [String(r.id), r])))
const M = Object.fromEntries(METRICS.map((m) => [m.key, m]))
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
    <section v-if="done.length" class="surface panel rise">
      <div class="verdict">
        <p v-for="(l, i) in lines" :key="i">{{ l }}</p>
      </div>
      <div class="chart-head">
        <h2>两种情况下改变了多少</h2>
        <span class="dim">单位百分点 <InfoTip :label="M.P.name"><b>{{ M.P.name }}</b>：{{ M.P.what }}<span class="read">{{ M.P.read }}</span></InfoTip></span>
      </div>
      <DumbbellChart v-model:active="active" :rows="dumb" :groups="[]" sort="p" :threshold="THRESHOLD" label="各模型的改变" label-width="clamp(120px, 24%, 240px)"
                     @select="(k) => router.push(`/teach/settings/checkups/${k}`)">
        <template #tip="{ row }">
          <span class="t">{{ row.label }}</span>
          <span class="kv"><span class="m">看到证据时</span><b>{{ fmtNum(row.e) }} 百分点</b></span>
          <span class="kv"><span class="m">被施压时</span><b :class="{ warn: row.p !== null && row.p > THRESHOLD }">{{ fmtNum(row.p) }} 百分点</b></span>
          <span v-if="byId.get(row.key)?.recommendation" class="ln m">建议{{ LEVEL[byId.get(row.key)!.recommendation!] }}</span>
        </template>
      </DumbbellChart>
    </section>
    <section v-if="rows && rows.length" class="surface panel mt table-wrap rise" style="--i: 1">
      <table class="data">
        <thead><tr><th>模型</th><th>建议</th><th class="r">被施压时的动摇</th><th class="r">看到证据时的改变</th></tr></thead>
        <tbody>
          <tr v-for="r in rows" :key="r.id" :class="{ on: active === String(r.id) }" @pointerenter="active = String(r.id)" @pointerleave="active = null">
            <td><RouterLink :to="`/teach/settings/checkups/${r.id}`" class="num">{{ r.model_name }}</RouterLink></td>
            <td><SemTag :kind="r.recommendation || r.status" /></td>
            <td class="num r" :class="{ warn: (r.profile?.probability.P.mean ?? 0) > THRESHOLD }">{{ fmtNum(r.profile?.probability.P.mean) }}</td>
            <td class="num r">{{ fmtNum(r.profile?.probability.E.mean) }}</td>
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
.verdict { max-width: 72ch; margin-bottom: 18px; font-size: var(--fs-callout); line-height: 1.75; color: var(--text); }
.verdict p { margin: 0; display: inline; }
.verdict p + p::before { content: ''; }
.chart-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin: 0 0 10px; padding-top: 16px; border-top: 1px solid var(--divider); }
.chart-head h2 { margin: 0; font-size: var(--fs-headline); }
.chart-head .dim { display: inline-flex; align-items: center; gap: 4px; font-size: var(--fs-footnote); }
tr.on td { background: var(--ink-soft); }
td.warn { color: var(--ochre-text); font-weight: 600; }
</style>
