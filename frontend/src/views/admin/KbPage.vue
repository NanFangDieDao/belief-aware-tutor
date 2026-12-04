<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import { api } from '@/api/client'
import type { Knowledge, UnitOut } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { toastError } from '@/ui'

const auth = useAuth()
const units = ref<UnitOut[]>([])
const cur = ref('')
const kb = ref<Knowledge | null>(null)
const tab = ref<'nodes' | 'mus' | 'docs' | 'tasks'>('nodes')
onMounted(async () => {
  try {
    units.value = await api.get<UnitOut[]>(`/courses/${auth.course?.id}/units`)
    if (units.value.length) pick(units.value[0].id)
  } catch (e) { toastError(e) }
})
async function pick(u: string) {
  cur.value = u
  kb.value = await api.get<Knowledge>(`/units/${u}/knowledge`).catch((e) => { toastError(e); return null })
}
const counts = computed(() => kb.value ? { nodes: kb.value.nodes.length, mus: kb.value.misconceptions.length, docs: kb.value.docs.length, tasks: kb.value.tasks.length } : null)
const KIND: Record<string, string> = { exec: '可运行验证', doc: '文档', rule: '约束推理' }
</script>

<template>
  <div class="page">
    <div class="page-head"><div><h1>知识库</h1><p>每个单元的命题、常见误概念、文档摘录与练习任务。导师的核对以此为依据。</p></div></div>
    <div class="layout">
      <nav class="units surface" aria-label="单元">
        <button v-for="(u, i) in units" :key="u.id" type="button" class="u rise" :style="stagger(i)" :class="{ on: u.id === cur }" :aria-current="u.id === cur" @click="pick(u.id)">
          <span class="label">{{ u.id }}</span><span>{{ u.title }}</span>
        </button>
      </nav>
      <section v-if="kb" class="surface panel tabview tabview-body">
        <div class="tabview-tabs">
          <SegmentedControl v-model="tab" tabs label="内容" :options="(['nodes', 'mus', 'docs', 'tasks'] as const).map((t) => ({ value: t, label: `${{ nodes: '命题', mus: '误概念', docs: '文档', tasks: '练习任务' }[t]} ${counts?.[t] ?? ''}` }))" />
        </div>
        <div class="panel-head"><h2>{{ kb.title }}</h2></div>
        <ol v-if="tab === 'nodes'" class="items">
          <li v-for="(n, i) in kb.nodes" :key="n.id" class="item rise" :style="stagger(i % 10)">
            <div class="row"><span class="num id">{{ n.id }}</span><span v-if="n.kind" class="dim">{{ KIND[n.kind] || n.kind }}</span></div>
            <p class="txt">{{ n.text }}</p>
            <p v-if="n.negation" class="neg">反面：{{ n.negation }}</p>
            <pre v-if="n.probe">{{ n.probe }}</pre>
          </li>
        </ol>
        <ol v-else-if="tab === 'mus'" class="items">
          <li v-for="(m, i) in kb.misconceptions" :key="m.id" class="item rise" :style="stagger(i % 10)">
            <span class="num id mu">{{ m.id }}</span>
            <p class="txt">{{ m.text }}</p>
            <p class="dim">蕴含：<span v-for="(v, k) in m.implies" :key="k" class="num">{{ k }}={{ v }} </span></p>
            <p v-if="m.phrasings.length" class="muted small">学生常这样说：{{ m.phrasings.join('；') }}</p>
          </li>
        </ol>
        <ol v-else-if="tab === 'docs'" class="items">
          <li v-for="d in kb.docs" :key="d.id" class="item">
            <div class="row"><span class="num id">{{ d.id }}</span><a :href="d.url" target="_blank" rel="noopener">{{ d.source }}</a></div>
            <blockquote>{{ d.excerpt }}</blockquote>
          </li>
        </ol>
        <ol v-else class="items">
          <li v-for="(t, i) in kb.tasks" :key="i" class="item"><strong>{{ t.title }}</strong><p class="muted">{{ t.prompt }}</p><pre>{{ t.starter }}</pre></li>
        </ol>
      </section>
    </div>
  </div>
</template>

<style scoped>
.layout .tabview { margin-top: 0; }
.layout { display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 16px; align-items: start; }
.units { padding: 6px; display: grid; gap: 2px; position: sticky; top: 64px; }
.u { display: flex; gap: 10px; align-items: center; min-height: 36px; padding: 6px 10px; border-radius: 14px; border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-callout); text-align: left; cursor: pointer; }
.u:hover { background: var(--fill); }
.u.on { background: var(--tint); color: var(--on-tint); font-weight: 600; }
.u.on .label { color: inherit; opacity: 0.85; }
.items { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
.item { padding: 12px 14px; border-radius: var(--r-card); background: var(--surface-2); }
.id { color: var(--tint); font-weight: 700; } .id.mu { color: var(--violet); }
.txt { margin: 4px 0; color: var(--text); }
.neg { margin: 0; color: var(--text-muted); font-size: var(--fs-subhead); }
.small { font-size: var(--fs-subhead); margin: 4px 0 0; }
pre { margin: 8px 0 0; padding: 8px 10px; border-radius: 8px; background: var(--code-bg); font-family: var(--font-mono); font-size: var(--fs-code); white-space: pre-wrap; }
blockquote { margin: 8px 0 0; padding: 4px 12px; border-left: 3px solid var(--evidence); color: var(--text-2); font-size: var(--fs-subhead); }
@media (max-width: 900px) { .layout { grid-template-columns: 1fr; } .units { position: static; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); } }
</style>
