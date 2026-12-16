<script setup lang="ts">
// 课程（第 11 轮 U11-03；第 12 轮 U12-02，DOC-07 5.20 第 5.4 节）：分组列表（设置式的行），分“开放中”“不开放”两组，
// 已归档的收在最后、默认折叠。每行写课程名和一行说明（学科 · 讲义数 · 学生数），右侧一枚状态胶囊：开放给谁（淡墨）或“不开放”（灰）。
// 整行可点、悬停微微浮起；课程多于 8 门时页首出现搜索框。
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { CourseCard, CourseCreated } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { toastError, toastInfo, toastOk } from '@/ui'

const auth = useAuth()
const router = useRouter()
const cards = ref<CourseCard[] | null>(null)
const showArchived = ref(false)
const q = ref('')
async function load() {
  try { cards.value = await api.get<CourseCard[]>('/courses', { archived: 1 }) } catch (e) { toastError(e) }
}
onMounted(load)
const live = computed(() => (cards.value || []).filter((c) => !c.archived))
const shelved = computed(() => (cards.value || []).filter((c) => c.archived))
const match = (c: CourseCard) => !q.value.trim() || `${c.name} ${c.domain || ''}`.toLowerCase().includes(q.value.trim().toLowerCase())
const groups = computed(() => [
  { key: 'open', title: '开放中', rows: live.value.filter((c) => !c.closed && match(c)) },
  { key: 'closed', title: '不开放', rows: live.value.filter((c) => c.closed && match(c)) },
].filter((g) => g.rows.length))
const shelvedShown = computed(() => shelved.value.filter(match))
const line = (c: CourseCard) => [c.domain || '学科待定', `${c.lectures} 份讲义`, `${c.students} 名学生`].join(' · ')
const pill = (c: CourseCard) => (c.archived ? '已归档' : c.closed ? '不开放' : c.scope)

// 新建课程（U4-01、U4-02）：默认沿用当前课程的设置，建完即可给学生用；示例讲义按需勾选
const nc = reactive({ open: false, name: '', busy: false, copy: true, sample: false })
const from = computed(() => (cards.value || []).find((c) => c.id === auth.course?.id && c.configured) ?? null)
async function create() {
  nc.busy = true
  try {
    const c = await api.post<CourseCreated>('/courses', { name: nc.name.trim(), with_sample: nc.sample, copy_config_from: from.value && nc.copy ? from.value.id : null })
    await auth.load()
    auth.selectCourse(c.id)
    if (c.configured) toastOk('已创建')
    else toastInfo('已创建，保存导师设置后学生才能使用')
    Object.assign(nc, { open: false, name: '', copy: true, sample: false })
    router.push(`/teach/courses/${c.id}`)
  } catch (e) { toastError(e) } finally { nc.busy = false }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div><h1>课程</h1><p>{{ cards ? `${live.length} 门课` : ' ' }}</p></div>
      <label v-if="(cards?.length || 0) > 8" class="search">
        <Icon name="search" :size="15" /><span class="sr-only">搜索课程</span>
        <input v-model="q" class="input" type="search" placeholder="搜索课程" data-test="course-search" />
      </label>
      <ToolbarItems area="trailing">
        <button class="btn btn-primary" type="button" :aria-expanded="nc.open" data-test="course-new" @click="nc.open = !nc.open"><Icon name="plus" :size="16" />新建课程</button>
      </ToolbarItems>
    </div>
    <Transition name="drop-in">
      <form v-if="nc.open" class="surface panel nc" @submit.prevent="create">
        <div class="nc-row">
          <label class="field grow"><span>课程名</span><input v-model="nc.name" class="input" maxlength="60" placeholder="不填就按讲义起名" /></label>
          <button class="btn btn-tinted" type="submit" :disabled="nc.busy">新建</button>
          <button class="btn btn-plain" type="button" @click="nc.open = false">取消</button>
        </div>
        <label v-if="from" class="sw-row"><input v-model="nc.copy" type="checkbox" class="switch" role="switch" />沿用《{{ from.name }}》的导师设置</label>
        <label class="sw-row"><input v-model="nc.sample" type="checkbox" class="switch" role="switch" />启用示例讲义</label>
      </form>
    </Transition>

    <div v-if="!cards" class="surface list"><div class="skel-rows panel"><span v-for="i in 3" :key="i" class="skel" /></div></div>
    <p v-else-if="!live.length && !shelved.length" class="empty">还没有课程</p>
    <p v-else-if="q && !groups.length && !shelvedShown.length" class="empty">没有找到“{{ q }}”</p>
    <template v-else>
      <section v-for="(g, gi) in groups" :key="g.key" class="grp">
        <h2 class="g-title">{{ g.title }}<span class="num">{{ g.rows.length }}</span></h2>
        <ul class="surface list">
          <li v-for="(c, i) in g.rows" :key="c.id" class="rise" :style="stagger(gi * 4 + i)">
            <RouterLink :to="`/teach/courses/${c.id}`" class="crow" data-test="course-card">
              <span class="c-main">
                <span class="c-name">{{ c.name }}</span>
                <span class="c-line">{{ line(c) }}<template v-if="!c.configured"> · 导师还没设置</template></span>
              </span>
              <span class="pill" :class="{ muted: c.closed }" :title="pill(c)">{{ pill(c) }}</span>
            </RouterLink>
          </li>
        </ul>
      </section>
      <section v-if="shelvedShown.length" class="grp">
        <button class="g-title fold" type="button" :aria-expanded="showArchived" data-test="course-archived-toggle" @click="showArchived = !showArchived">
          已归档<span class="num">{{ shelvedShown.length }}</span><Icon name="chevron-down" :size="13" class="chev" />
        </button>
        <Transition name="drop-in">
          <ul v-if="showArchived" class="surface list">
            <li v-for="c in shelvedShown" :key="c.id">
              <RouterLink :to="`/teach/courses/${c.id}`" class="crow off" data-test="course-card">
                <span class="c-main">
                  <span class="c-name">{{ c.name }}</span>
                  <span class="c-line">{{ line(c) }}</span>
                </span>
                <span class="pill muted">已归档</span>
              </RouterLink>
            </li>
          </ul>
        </Transition>
      </section>
    </template>
  </div>
</template>

<style scoped>
.page-head { align-items: center; max-width: 880px; }
.search { position: relative; display: inline-flex; align-items: center; width: min(280px, 100%); margin-left: auto; }
.search .ico { position: absolute; left: 12px; color: var(--text-muted); pointer-events: none; }
.search .input { padding-left: 34px; min-height: 36px; border-radius: var(--r-pill); }
.nc { display: grid; gap: 12px; margin-bottom: 20px; max-width: 880px; }
.nc-row { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.grow { flex: 1; min-width: 200px; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.grp { max-width: 880px; display: grid; gap: 8px; }
.grp + .grp { margin-top: 26px; }
.g-title { display: inline-flex; align-items: center; gap: 8px; margin: 0 4px; font-size: var(--fs-footnote); font-weight: 700; color: var(--text-muted); font-family: var(--font-sans); letter-spacing: 0; }
.g-title .num { font-weight: 600; color: var(--text-dim); }
.fold { width: fit-content; padding: 4px 8px; margin: 0 -4px; border: none; border-radius: 8px; background: none; cursor: pointer; }
.fold:hover { background: var(--fill); color: var(--text); }
.fold .chev { transition: transform 0.4s var(--spring); }
.fold[aria-expanded='true'] .chev { transform: rotate(180deg); }
.list { list-style: none; margin: 0; padding: 4px; }
.list > li + li { border-top: 1px solid var(--divider); margin: 0 12px; }
.list > li + li > .crow { margin: 0 -12px; }
.crow {
  display: flex; align-items: center; gap: 16px; min-height: 64px; padding: 10px 16px; border-radius: 14px; color: inherit; text-decoration: none !important;
  transition: background var(--dur-fast), transform 0.45s var(--spring-soft), box-shadow var(--dur) var(--ease);
}
@media (hover: hover) and (pointer: fine) {
  .crow:hover { background: var(--surface-raised); transform: translateY(-1px); box-shadow: var(--shadow-lift); position: relative; z-index: 1; }
}
.crow:active { transform: scale(0.99); transition-duration: 0.1s; }
.crow.off .c-main { opacity: 0.6; }
.c-main { flex: 1; min-width: 0; display: grid; gap: 1px; }
.c-name { font-weight: 600; font-size: var(--fs-headline); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.c-line { font-size: var(--fs-subhead); color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pill { max-width: 40%; overflow: hidden; text-overflow: ellipsis; display: inline-block; line-height: 22px; }
@media (prefers-reduced-motion: reduce) { .crow { transition: background var(--dur-fast); } .crow:hover { transform: none; } }
</style>
