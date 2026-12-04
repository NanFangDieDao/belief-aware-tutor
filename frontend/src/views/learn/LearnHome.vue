<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api/client'
import type { SessionPage, SessionView, UnitOut } from '@/api/types'
import Icon from '@/components/Icon.vue'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const router = useRouter()
const units = ref<UnitOut[]>([])
const mine = ref<SessionPage | null>(null)
const opening = ref('')
const recent = computed(() => mine.value?.items.slice(0, 6) || [])

onMounted(async () => {
  try {
    const cid = auth.course?.id
    ;[units.value, mine.value] = await Promise.all([
      api.get<UnitOut[]>(`/courses/${cid}/units`),
      api.get<SessionPage>('/sessions', { mine: 1, size: 50 }),
    ])
  } catch (e) { toastError(e) }
})

async function start(u: UnitOut) {
  opening.value = u.id
  try {
    const s = await api.post<SessionView>('/sessions', { course_id: auth.course?.id, unit_id: u.id })
    router.push(`/learn/session/${s.id}`)
  } catch (e) { toastError(e) } finally { opening.value = '' }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div>
        <h1>学习</h1>
        <p>选一个单元开始。每个单元有两个小任务。遇到想不通的地方，直接问导师，也可以把代码和运行结果一起发过去。</p>
      </div>
    </div>

    <section v-if="recent.length" class="recent">
      <h2>继续</h2>
      <div class="recent-list">
        <RouterLink v-for="(s, i) in recent" :key="s.id" :to="`/learn/session/${s.id}`" class="recent-item surface rise" :style="stagger(i)">
          <span class="label">单元 {{ s.unit_id }}</span>
          <strong>{{ s.unit_title }}</strong>
          <span class="muted meta">{{ s.n_turns }} 轮 · {{ fmtTime(s.last_active_at) }}</span>
          <Icon name="chevron-right" :size="16" class="chev" />
        </RouterLink>
      </div>
    </section>

    <h2 class="sec">全部单元</h2>
    <div class="units">
      <article v-for="(u, i) in units" :key="u.id" class="unit surface rise" :style="stagger(i)">
        <span class="label">单元 {{ u.id }}</span>
        <h3>{{ u.title }}</h3>
        <ul>
          <li v-for="t in u.tasks" :key="t.idx">{{ t.title }}</li>
        </ul>
        <button class="btn btn-ghost btn-sm" type="button" :disabled="opening === u.id" @click="start(u)">
          <span v-if="opening === u.id" class="spinner" aria-hidden="true" />{{ opening === u.id ? '正在打开…' : '开始新会话' }}
        </button>
      </article>
    </div>
  </div>
</template>

<style scoped>
.sec { margin: 32px 0 12px; }
.recent h2 { margin-bottom: 12px; }
.recent-list { display: flex; gap: 12px; overflow-x: auto; padding: 2px 2px 8px; }
.recent-item { position: relative; min-width: 230px; padding: 14px 40px 14px 16px; display: grid; gap: 2px; color: var(--text); text-decoration: none !important; transition: background 0.15s; }
.recent-item:hover { background: var(--surface-2); }
.recent-item .meta { font-size: var(--fs-subhead); }
.chev { position: absolute; right: 14px; top: 50%; margin-top: -8px; color: var(--text-dim); }
.units { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
.unit { padding: 18px 20px; display: grid; gap: 8px; align-content: start; }
.unit h3 { font-size: var(--fs-title-3); }
.unit ul { margin: 0; padding-left: 18px; color: var(--text-muted); font-size: var(--fs-subhead); display: grid; gap: 2px; }
.unit .btn { justify-self: start; margin-top: 6px; }
</style>
