<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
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
    <div class="page-head"><div><div class="label">KNOWLEDGE</div><h1>知识库</h1><p>每个单元的命题、常见误概念、文档摘录与练习任务。导师的核对以此为依据。</p></div></div>
    <div class="layout">
      <nav class="units glass" aria-label="单元">
        <button v-for="(u, i) in units" :key="u.id" type="button" class="u rise" :style="stagger(i)" :class="{ on: u.id === cur }" :aria-current="u.id === cur" @click="pick(u.id)">
          <span class="label">{{ u.id }}</span><span>{{ u.title }}</span>
        </button>
      </nav>
      <section v-if="kb" class="glass panel">
        <div class="panel-head">
          <h2>{{ kb.title }}</h2>
          <div class="tabs" role="tablist">
            <button v-for="t in (['nodes', 'mus', 'docs', 'tasks'] as const)" :key="t" role="tab" type="button" :aria-selected="tab === t" :class="{ on: tab === t }" @click="tab = t">
              {{ { nodes: '命题', mus: '误概念', docs: '文档', tasks: '练习任务' }[t] }} <span class="num dim">{{ counts?.[t] }}</span>
            </button>
          </div>
        </div>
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
.layout { display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 16px; align-items: start; }
.units { padding: 8px; display: grid; gap: 2px; position: sticky; top: 84px; }
.u { display: flex; gap: 10px; align-items: center; min-height: 44px; padding: 0 12px; border-radius: 12px; border: none; background: transparent; color: var(--text-2); font: inherit; font-size: 14px; text-align: left; cursor: pointer; }
.u:hover { background: rgba(255, 255, 255, 0.04); }
.u.on { background: rgba(94, 234, 212, 0.1); color: var(--text); box-shadow: inset 2px 0 0 var(--accent-a); }
.tabs { display: flex; gap: 4px; flex-wrap: wrap; }
.tabs button { min-height: 36px; padding: 0 12px; border-radius: 10px; border: 1px solid transparent; background: transparent; color: var(--text-muted); font: inherit; font-size: 13px; cursor: pointer; }
.tabs button.on { border-color: var(--border-strong); color: var(--text); background: rgba(255, 255, 255, 0.04); }
.items { list-style: none; padding: 0; margin: 0; display: grid; gap: 10px; }
.item { padding: 12px 14px; border-radius: 12px; background: var(--inset); border: 1px solid var(--divider); }
.id { color: var(--accent-a); font-weight: 700; } .id.mu { color: var(--accent-b); }
.txt { margin: 4px 0; color: var(--text); }
.neg { margin: 0; color: var(--text-muted); font-size: 13px; }
.small { font-size: 13px; margin: 4px 0 0; }
pre { margin: 8px 0 0; padding: 8px 10px; border-radius: 10px; background: #060a16; font-family: var(--font-mono); font-size: 12.5px; white-space: pre-wrap; }
blockquote { margin: 8px 0 0; padding: 6px 12px; border-left: 2px solid var(--evidence); color: var(--text-2); font-size: 13px; }
@media (max-width: 900px) { .layout { grid-template-columns: 1fr; } .units { position: static; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); } }
</style>
