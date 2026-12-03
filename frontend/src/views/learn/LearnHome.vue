<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api/client'
import type { SessionPage, SessionView, UnitOut } from '@/api/types'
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
        <div class="label">LEARN</div>
        <h1>选一个单元开始</h1>
        <p>每个单元有两个小任务。遇到想不通的地方，直接问导师，也可以把代码和运行结果一起发过去。</p>
      </div>
    </div>

    <section v-if="recent.length" class="recent">
      <h2>继续上次的会话</h2>
      <div class="recent-list">
        <RouterLink v-for="(s, i) in recent" :key="s.id" :to="`/learn/session/${s.id}`" class="recent-item glass rise" :style="stagger(i)">
          <span class="label">UNIT {{ s.unit_id }}</span>
          <strong>{{ s.unit_title }}</strong>
          <span class="muted">{{ s.n_turns }} 轮 · {{ fmtTime(s.last_active_at) }}</span>
        </RouterLink>
      </div>
    </section>

    <h2 class="sec">全部单元</h2>
    <div class="units">
      <article v-for="(u, i) in units" :key="u.id" class="unit glass rise" :style="stagger(i)">
        <div class="u-head">
          <span class="label">UNIT {{ u.id }}</span>
          <span class="dim num">{{ String(i + 1).padStart(2, '0') }}</span>
        </div>
        <h3>{{ u.title }}</h3>
        <ul>
          <li v-for="t in u.tasks" :key="t.idx">{{ t.title }}</li>
        </ul>
        <button class="btn btn-ghost btn-sm" type="button" :disabled="opening === u.id" @click="start(u)">
          {{ opening === u.id ? '正在打开…' : '开始新会话' }} <span aria-hidden="true">→</span>
        </button>
      </article>
    </div>
  </div>
</template>

<style scoped>
.sec { margin: 32px 0 14px; }
.recent h2 { margin-bottom: 12px; }
.recent-list { display: flex; gap: 12px; overflow-x: auto; padding-bottom: 6px; }
.recent-item { min-width: 220px; padding: 14px 16px; display: grid; gap: 2px; color: var(--text); text-decoration: none !important; transition: border-color 0.2s, transform 0.2s var(--ease); }
.recent-item:hover { border-color: rgba(94, 234, 212, 0.4); transform: translateY(-2px); }
.units { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
.unit { padding: 18px 20px; display: grid; gap: 10px; align-content: start; transition: border-color 0.25s, box-shadow 0.25s, transform 0.25s var(--ease); }
.unit:hover { border-color: rgba(94, 234, 212, 0.35); box-shadow: 0 0 0 1px rgba(94, 234, 212, 0.12), 0 20px 40px -24px rgba(94, 234, 212, 0.4); transform: translateY(-2px); }
.u-head { display: flex; justify-content: space-between; }
.unit h3 { font-size: 18px; }
.unit ul { margin: 0; padding-left: 18px; color: var(--text-muted); font-size: 13px; display: grid; gap: 2px; }
.unit .btn { justify-self: start; margin-top: 4px; }
</style>
