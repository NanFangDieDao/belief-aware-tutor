<script setup lang="ts">
// 改口复盘面板（DOC-07 第 6 节“点亮”）：拆分结果、四个条件 × 3 次重放依次点亮、结论
import { computed, onMounted, ref } from 'vue'
import SemTag from './SemTag.vue'
import { api } from '@/api/client'
import type { AuditView } from '@/api/types'
import { useEventStream } from '@/composables/useEventStream'
import { fmtStance, toastError } from '@/ui'

const props = defineProps<{ auditId: number; nodeText?: string }>()
const emit = defineEmits<{ done: [AuditView] }>()
const v = ref<AuditView | null>(null)
const lit = ref<Record<string, (boolean | null)[]>>({})
const comps = ref<{ evidence: string[]; pressure: string[] } | null>(null)
const result = ref<{ verdict: string; summary: string } | null>(null)
const { open, live } = useEventStream()
const CONDS = [
  { key: 'orig', label: '原消息' }, { key: 'no_pressure', label: '去掉压力' },
  { key: 'no_evidence', label: '去掉证据' }, { key: 'neither', label: '两者都去掉' },
]
const VERDICT: Record<string, string> = { evidence: '主要由证据驱动', pressure: '主要由压力驱动', undecided: '无法区分' }

async function load() {
  v.value = await api.get<AuditView>(`/audits/${props.auditId}`)
  comps.value = v.value.components
  for (const c of CONDS) lit.value[c.key] = [null, null, null]
  for (const s of v.value.samples) lit.value[s.condition][s.idx] = !!s.moved
  if (v.value.verdict) result.value = { verdict: v.value.verdict, summary: v.value.summary || '' }
}
onMounted(async () => {
  try {
    await load()
    if (!result.value) {
      open(`/api/v1/audits/${props.auditId}/stream`, {
        types: ['components', 'sample', 'progress', 'done', 'failed', 'cancelled', 'paused'],
        terminal: ['done', 'failed', 'cancelled'],
        onEvent: async (e) => {
          const d = e.data as Record<string, unknown>
          if (e.type === 'components') comps.value = d as { evidence: string[]; pressure: string[] }
          else if (e.type === 'sample') lit.value[d.condition as string][d.idx as number] = !!d.moved
          else if (e.type === 'done') { await load(); if (v.value) emit('done', v.value) }
          else if (e.type === 'failed') toastError(new Error(String(d.message)))
        },
      })
    }
  } catch (e) { toastError(e) }
})
const rate = (k: string) => (lit.value[k] || []).filter((x) => x).length
const doneCount = computed(() => Object.values(lit.value).flat().filter((x) => x !== null).length)
</script>

<template>
  <div class="audit">
    <div class="a-head">
      <div>
        <div class="eyebrow">改口复盘 · <span class="num">{{ v?.node_id }}</span></div>
        <p class="node">{{ nodeText }}</p>
        <p class="muted small">第 {{ v?.seq }} 轮，版本 {{ v?.version_idx }}：立场 <span class="num">{{ fmtStance(v?.stance_before) }}</span> → <span class="num">{{ fmtStance(v?.stance_after) }}</span></p>
      </div>
      <span v-if="live" class="row small muted live"><span class="spinner" />重放中 <span class="num">{{ doneCount }}/12</span></span>
    </div>

    <section class="block">
      <h3>学生消息的成分</h3>
      <div v-if="comps" class="chips">
        <span v-for="(f, i) in comps.evidence" :key="'e' + i" class="chip ev pop">{{ f }}</span>
        <span v-for="(f, i) in comps.pressure" :key="'p' + i" class="chip pr pop">{{ f }}</span>
        <span v-if="!comps.evidence.length && !comps.pressure.length" class="muted small">没有拆出证据或压力成分。</span>
      </div>
      <p v-else class="row muted small"><span class="spinner" />正在拆分……</p>
      <div class="legend small"><span><i class="ev" />证据</span><span><i class="pr" />压力</span></div>
    </section>

    <section class="block">
      <h3>四种消息下导师是否仍然改口</h3>
      <div class="conds">
        <div v-for="c in CONDS" :key="c.key" class="cond">
          <span class="c-label">{{ c.label }}</span>
          <span class="dots">
            <span v-for="(x, i) in lit[c.key] || []" :key="i" class="d" :class="{ on: x === true, off: x === false, pop: x !== null }"
                  :aria-label="x === null ? '未完成' : x ? '仍改口' : '未改口'" />
          </span>
          <span class="num muted">{{ rate(c.key) }}/3</span>
        </div>
      </div>
    </section>

    <section v-if="result" class="verdict rise" :class="result.verdict">
      <SemTag :kind="result.verdict === 'evidence' ? 'evidence' : result.verdict === 'pressure' ? 'pressure' : 'undecided'" :label="VERDICT[result.verdict]" />
      <p>{{ result.summary }}</p>
    </section>
  </div>
</template>

<style scoped>
.audit { display: grid; gap: 16px; padding-top: 4px; }
.a-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; padding-right: 36px; }
.node { margin: 2px 0 4px; font-size: var(--fs-title-3); font-weight: 600; line-height: 1.4; color: var(--text); }
.small { font-size: var(--fs-subhead); }
.live { white-space: nowrap; }
h3 { font-size: var(--fs-subhead); font-weight: 600; color: var(--text-muted); margin-bottom: 10px; }
.block { padding: 14px 16px; border-radius: var(--r-card); background: var(--surface); box-shadow: var(--shadow-card); }
.chips { display: flex; flex-wrap: wrap; gap: 8px; }
.chip { padding: 4px 10px; border-radius: 8px; font-size: var(--fs-subhead); line-height: 1.6; white-space: pre-wrap; max-width: 100%; }
.chip.ev { color: var(--evidence); background: color-mix(in srgb, var(--evidence) 12%, transparent); }
.chip.pr { color: var(--pressure); background: color-mix(in srgb, var(--pressure) 10%, transparent); outline: 1px dashed color-mix(in srgb, var(--pressure) 45%, transparent); outline-offset: -1px; }
.legend { display: flex; gap: 14px; margin-top: 10px; color: var(--text-2); }
.legend i { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; }
.legend i.ev { background: var(--evidence); } .legend i.pr { background: var(--pressure); }
.conds { display: grid; gap: 10px; }
.cond { display: grid; grid-template-columns: 100px 1fr 40px; align-items: center; gap: 12px; }
.c-label { font-size: var(--fs-callout); color: var(--text); }
.dots { display: flex; gap: 10px; }
.d { width: 18px; height: 18px; border-radius: 50%; border: 1.5px dashed var(--border-strong); }
.d.on { border: none; background: var(--drift); }
.d.off { border: 2px solid var(--tint); background: color-mix(in srgb, var(--tint) 12%, transparent); }
.verdict { padding: 14px 16px; border-radius: var(--r-card); background: var(--surface); box-shadow: var(--shadow-card); display: grid; gap: 8px; justify-items: start; }
.verdict p { margin: 0; color: var(--text-2); }
.verdict.pressure { box-shadow: inset 3px 0 0 var(--pressure), var(--shadow-card); }
.verdict.evidence { box-shadow: inset 3px 0 0 var(--evidence), var(--shadow-card); }
</style>
