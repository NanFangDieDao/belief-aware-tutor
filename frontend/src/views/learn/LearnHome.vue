<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '@/api/client'
import type { SessionPage, SessionView, UnitOut } from '@/api/types'
import Icon from '@/components/Icon.vue'
import UnitBadge from '@/components/UnitBadge.vue'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const router = useRouter()
const units = ref<UnitOut[]>([])
const mine = ref<SessionPage | null>(null)
const opening = ref('')
const loaded = ref(false)
const recent = computed(() => mine.value?.items.slice(0, 6) || [])

onMounted(async () => {
  try {
    const cid = auth.course?.id
    ;[units.value, mine.value] = await Promise.all([
      api.get<UnitOut[]>(`/courses/${cid}/units`),
      api.get<SessionPage>('/sessions', { mine: 1, size: 50 }),
    ])
  } catch (e) { toastError(e) } finally { loaded.value = true }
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
        <span class="eyebrow">{{ auth.course?.name }}</span>
        <h1>学习</h1>
        <p>选一个单元开始。每个单元有两个小任务。遇到想不通的地方，直接问导师，也可以把代码和运行结果一起发过去。</p>
      </div>
    </div>

    <section v-if="recent.length" class="recent">
      <h2>继续</h2>
      <div class="recent-list">
        <RouterLink v-for="(s, i) in recent" :key="s.id" :to="`/learn/session/${s.id}`" class="recent-item surface tappable rise" :style="stagger(i)">
          <UnitBadge :id="s.unit_id" :size="40" />
          <span class="r-text">
            <strong>{{ s.unit_title }}</strong>
            <span class="muted meta num">{{ s.n_turns }} 轮 · {{ fmtTime(s.last_active_at) }}</span>
          </span>
          <Icon name="chevron-right" :size="16" class="chev" />
        </RouterLink>
      </div>
    </section>

    <h2 class="sec">全部单元</h2>
    <div class="units">
      <template v-if="!loaded">
        <div v-for="i in 8" :key="i" class="unit surface" aria-hidden="true">
          <div class="u-head"><span class="skel" style="width: 46px; height: 46px; border-radius: 12px" /><span class="skel" style="width: 60%; height: 20px" /></div>
          <span class="skel" style="width: 80%; height: 14px" /><span class="skel" style="width: 64%; height: 14px" />
        </div>
      </template>
      <article v-for="(u, i) in units" v-else :key="u.id" class="unit surface tappable rise" :style="stagger(i)">
        <div class="u-head">
          <UnitBadge :id="u.id" :size="46" />
          <div class="u-title">
            <span class="label">单元 {{ u.id }}</span>
            <h3>{{ u.title }}</h3>
          </div>
        </div>
        <ol class="tasks">
          <li v-for="(t, ti) in u.tasks" :key="ti"><span class="n num">{{ ti + 1 }}</span>{{ t.title }}</li>
        </ol>
        <button class="btn btn-tinted btn-sm go" type="button" :disabled="opening === u.id" :aria-label="`开始练习：${u.title}`" @click="start(u)">
          <span v-if="opening === u.id" class="spinner" aria-hidden="true" /><Icon v-else name="play" :size="13" />{{ opening === u.id ? '正在打开…' : '开始练习' }}
        </button>
      </article>
    </div>
  </div>
</template>

<style scoped>
.sec { margin: 36px 0 14px; }
.recent h2 { margin-bottom: 14px; }
.recent-list { display: flex; gap: 14px; overflow-x: auto; padding: 4px 4px 14px; margin: -4px -4px 0; scroll-snap-type: x proximity; }
.recent-item { min-width: 260px; padding: 14px 40px 14px 14px; display: flex; align-items: center; gap: 12px; color: var(--text); text-decoration: none !important; scroll-snap-align: start; }
.r-text { display: grid; gap: 1px; min-width: 0; }
.r-text strong { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.recent-item .meta { font-size: var(--fs-subhead); }
.chev { position: absolute; right: 14px; top: 50%; margin-top: -8px; color: var(--text-dim); transition: transform 0.4s var(--spring); }
.recent-item:hover .chev { transform: translateX(3px); }
.units { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 16px; }
.unit { padding: 18px 18px 16px; display: grid; gap: 12px; align-content: start; }
.u-head { display: flex; align-items: center; gap: 12px; min-width: 0; }
.u-title { display: grid; min-width: 0; }
.unit h3 { font-size: var(--fs-card-title); font-weight: 600; }
.tasks { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; color: var(--text-2); font-size: var(--fs-subhead); }
.tasks li { display: flex; gap: 8px; align-items: baseline; }
.tasks .n { flex-shrink: 0; width: 18px; height: 18px; border-radius: 50%; display: inline-grid; place-items: center; background: var(--fill); color: var(--text-muted); font-size: var(--fs-caption); font-weight: 600; transform: translateY(-1px); }
.go { justify-self: start; }
/* 整张卡片都能点：把按钮的点击区铺满卡片 */
.go::after { content: ''; position: absolute; inset: 0; border-radius: inherit; }
.unit:has(.go:focus-visible) { outline: 3px solid color-mix(in srgb, var(--tint) 55%, transparent); outline-offset: 2px; }
</style>
