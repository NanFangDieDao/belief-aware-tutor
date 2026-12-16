<script setup lang="ts">
// 课程（第 11 轮 U11-03，DOC-07 5.4）：我任教的课程一张卡片一门，写学科、讲义数、学生数和开放给谁；
// 状态“开放给 3 个班级”“不开放”“已归档”三者分开。归档的默认收起，“显示已归档的课程”再列出。
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import { api } from '@/api/client'
import type { CourseCard, CourseCreated } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { toastError, toastInfo, toastOk } from '@/ui'
import { openTo } from '@/utils/scope'

const auth = useAuth()
const router = useRouter()
const cards = ref<CourseCard[] | null>(null)
const showArchived = ref(false)
async function load() {
  try { cards.value = await api.get<CourseCard[]>('/courses', { archived: 1 }) } catch (e) { toastError(e) }
}
onMounted(load)
const live = computed(() => (cards.value || []).filter((c) => !c.archived))
const shelved = computed(() => (cards.value || []).filter((c) => c.archived))
const shown = computed(() => (showArchived.value ? [...live.value, ...shelved.value] : live.value))
const status = (c: CourseCard) => (c.archived ? '已归档' : c.closed ? '不开放' : openTo(c.scope))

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
      <div><h1>课程</h1><p>{{ cards ? `${live.length} 门课` : ' ' }}</p></div>
      <ToolbarItems area="trailing">
        <button class="btn btn-primary" type="button" :aria-expanded="nc.open" data-test="course-new" @click="nc.open = !nc.open"><Icon name="plus" :size="16" />新建课程</button>
      </ToolbarItems>
    </div>
    <Transition name="drop-in">
      <form v-if="nc.open" class="surface panel nc" @submit.prevent="create">
        <div class="nc-row">
          <label class="field grow"><span>课程名</span><input v-model="nc.name" class="input" maxlength="60" placeholder="不填就按讲义起名" /></label>
          <button class="btn btn-primary" type="submit" :disabled="nc.busy">新建</button>
          <button class="btn btn-ghost" type="button" @click="nc.open = false">取消</button>
        </div>
        <label v-if="from" class="sw-row"><input v-model="nc.copy" type="checkbox" class="switch" role="switch" />沿用《{{ from.name }}》的导师设置</label>
        <label class="sw-row"><input v-model="nc.sample" type="checkbox" class="switch" role="switch" />启用示例讲义</label>
      </form>
    </Transition>

    <div v-if="!cards" class="cards"><span v-for="i in 2" :key="i" class="skel card-skel" /></div>
    <p v-else-if="!shown.length" class="empty">还没有课程</p>
    <div v-else class="cards">
      <RouterLink v-for="(c, i) in shown" :key="c.id" :to="`/teach/courses/${c.id}`" class="card rise" :class="{ off: c.archived }" :style="stagger(i)" data-test="course-card">
        <div class="c-top">
          <h2>{{ c.name }}</h2>
          <Icon name="arrow" :size="16" class="chev" />
        </div>
        <p class="sub">{{ c.domain || '学科待定' }}<template v-if="c.has_code"> · 有编程练习</template></p>
        <p class="nums"><span><b class="num">{{ c.lectures }}</b>讲义</span><span><b class="num">{{ c.students }}</b>学生</span></p>
        <p class="state" :class="{ closed: c.closed && !c.archived, shelved: c.archived }">
          <span class="dot" />{{ status(c) }}<template v-if="!c.configured && !c.archived"> · 导师还没设置</template>
        </p>
      </RouterLink>
    </div>
    <button v-if="shelved.length" class="more" type="button" :aria-expanded="showArchived" @click="showArchived = !showArchived">
      {{ showArchived ? '收起已归档的课程' : `显示已归档的课程（${shelved.length}）` }}
    </button>
  </div>
</template>

<style scoped>
.nc { display: grid; gap: 12px; margin-bottom: 20px; }
.nc-row { display: flex; align-items: flex-end; gap: 10px; flex-wrap: wrap; }
.grow { flex: 1; min-width: 200px; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 300px), 1fr)); gap: 16px; }
.card-skel { height: 168px; border-radius: var(--r-panel); }
.card {
  display: grid; gap: 8px; padding: 20px 22px; border-radius: var(--r-panel); background: var(--surface); color: inherit; text-decoration: none;
  box-shadow: var(--shadow-panel, 0 1px 2px rgba(17, 26, 46, 0.06), 0 8px 24px rgba(17, 26, 46, 0.06));
  transition: transform 0.45s var(--spring), box-shadow 0.3s var(--ease);
}
.card:hover { transform: translateY(-3px); box-shadow: 0 2px 4px rgba(17, 26, 46, 0.06), 0 16px 36px rgba(17, 26, 46, 0.1); }
.card:active { transform: scale(0.985); transition-duration: 0.1s; }
.card.off { opacity: 0.66; }
.c-top { display: flex; align-items: flex-start; gap: 10px; }
.c-top h2 { margin: 0; flex: 1; min-width: 0; font-size: var(--fs-title-3); overflow-wrap: anywhere; }
.chev { color: var(--text-dim); margin-top: 6px; transition: transform 0.4s var(--spring), color 0.2s var(--ease); }
.card:hover .chev { transform: translateX(3px); color: var(--tint); }
.sub { margin: 0; color: var(--text-muted); font-size: var(--fs-subhead); }
.nums { margin: 6px 0 0; display: flex; gap: 20px; color: var(--text-muted); font-size: var(--fs-footnote); }
.nums b { display: block; font-size: var(--fs-title-2); font-weight: 300; letter-spacing: -0.03em; color: var(--text); line-height: 1.1; }
.state { margin: 4px 0 0; display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-subhead); color: var(--text-2); }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--fix); flex-shrink: 0; }
.state.closed { color: var(--pressure); } .state.closed .dot { background: var(--pressure); }
.state.shelved .dot { background: var(--text-dim); }
.more { margin: 18px 2px 0; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); cursor: pointer; }
.more:hover { color: var(--text); }
@media (prefers-reduced-motion: reduce) { .card, .chev { transition: none; } .card:hover { transform: none; } }
</style>
