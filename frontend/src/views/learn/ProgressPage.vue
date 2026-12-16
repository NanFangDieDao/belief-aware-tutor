<script setup lang="ts">
// 学习进度（DOC-07 3.0 第 5.4 节，FR-LRN-03）：按讲义章节的分组列表，每节末端为“已学 / 已练 / 建议巩固”；
// 每一节都有“练一练”：新建对话并请智能体就这一节出题（N8-00；“建议巩固”的节用强调样式）；
// 还有“从这里开始 / 再学一遍”：新建对话，请导师围绕这一节讲解（U4-14）。不显示误解标签（ADR-012）。
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { ProgressOut, ProgressSection } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { useConversation } from '@/stores/conversation'
import { fmtTime, toastError } from '@/ui'

const auth = useAuth()
const cv = useConversation()
const router = useRouter()
const data = ref<ProgressOut | null>(null)
const going = ref<number | null>(null)
const goingKind = ref<'study' | 'practice' | null>(null)
onMounted(async () => {
  if (!auth.course) return                         // 没有可学的课程（U9-09）
  try { data.value = await api.get<ProgressOut>('/progress', { course: auth.course?.id }) } catch (e) { toastError(e) }
})
const STATE: Record<ProgressSection['state'], { label: string; cls: string }> = {
  new: { label: '未开始', cls: 'new' }, learned: { label: '已学', cls: 'learned' },
  practiced: { label: '已练', cls: 'practiced' }, review: { label: '建议巩固', cls: 'review' },
}
const tiles = computed(() => {
  const s = data.value?.summary
  if (!s) return []
  return [
    { k: '章节', v: s.sections, cls: 'all' }, { k: '已学', v: s.learned, cls: 'learned' },
    { k: '已练', v: s.practiced, cls: 'practiced' }, { k: '建议巩固', v: s.review, cls: 'review' },
  ]
})
async function study(sec: ProgressSection) {
  going.value = sec.section_id
  goingKind.value = 'study'
  try {
    const id = await cv.ensureNew()
    await cv.open(id)
    router.push(`/learn/c/${id}`)
    await cv.send(`讲讲「${sec.title.split(' › ').pop()}」`, null)
  } catch (e) { toastError(e) } finally { going.value = null }
}
async function practice(sec: ProgressSection) {
  going.value = sec.section_id
  goingKind.value = 'practice'
  try {
    const id = await cv.ensureNew()
    await cv.open(id)
    await cv.requestExercise(sec.section_id)
    router.push(`/learn/c/${id}`)
  } catch (e) { toastError(e) } finally { going.value = null }
}
</script>

<template>
  <div class="page prog">
    <div class="page-head">
      <div>
        <h1>学习进度</h1>
        <p v-if="auth.course?.ended" class="sub">这门课已经结束</p>
      </div>
    </div>

    <div v-if="!auth.course" class="surface panel empty">
      <Icon name="book" :size="28" /><p>现在没有正在开的课程</p>
    </div>
    <template v-else>
    <div v-if="!data" class="grid grid-4" aria-hidden="true"><span v-for="i in 4" :key="i" class="skel tile-skel" /></div>
    <div v-else class="grid grid-4 tiles">
      <div v-for="(t, i) in tiles" :key="t.k" class="tile surface stagger" :class="t.cls" :style="{ '--i': i }">
        <span class="tk">{{ t.k }}</span>
        <span class="tv rounded">{{ t.v }}</span>
      </div>
    </div>

    <div v-if="!data" class="surface panel" style="margin-top: 16px"><div class="skel-rows"><span v-for="i in 6" :key="i" class="skel" /></div></div>
    <div v-else-if="!data.lectures.length" class="surface panel empty" style="margin-top: 16px">
      <Icon name="book" :size="28" /><p>还没有可学的讲义</p>
    </div>
    <section v-for="lec in data?.lectures || []" :key="lec.id" class="surface panel lec rise">
      <div class="panel-head">
        <h2>{{ lec.title }}</h2>
        <span class="dim">{{ lec.sections.filter((x) => x.state !== 'new').length }}/{{ lec.sections.length }} 节学过</span>
      </div>
      <ul class="grouped">
        <li v-for="sec in lec.sections" :key="sec.section_id" class="sec">
          <span class="n num">{{ sec.n }}</span>
          <div class="sec-main">
            <div class="sec-t">{{ sec.title }}</div>
            <div v-if="sec.last_seen_at" class="dim">最近 {{ fmtTime(sec.last_seen_at) }}<template v-if="sec.submissions"> · 提交 {{ sec.submissions }} 次{{ sec.passed ? '，已通过' : '' }}</template></div>
          </div>
          <div v-if="!auth.course?.ended" class="acts">
            <button class="btn btn-plain btn-sm" type="button" :disabled="going !== null" @click="study(sec)">
              <span v-if="going === sec.section_id && goingKind === 'study'" class="spinner" aria-hidden="true" />{{ sec.state === 'new' ? '从这里开始' : '再学一遍' }}
            </button>
            <button class="btn btn-sm" :class="sec.state === 'review' ? 'btn-tinted' : 'btn-ghost'" type="button" :disabled="going !== null" @click="practice(sec)">
              <span v-if="going === sec.section_id && goingKind === 'practice'" class="spinner" aria-hidden="true" />练一练
            </button>
          </div>
          <span class="state" :class="STATE[sec.state].cls">{{ STATE[sec.state].label }}</span>
        </li>
      </ul>
    </section>
    </template>
  </div>
</template>

<style scoped>
.prog { max-width: 960px; }
/* 与统计块同一套：类别色名称、细字重大数字 */
.tiles .tile { position: relative; overflow: hidden; display: grid; gap: 6px; padding: 18px 20px; }
.tile-skel { height: 88px; border-radius: var(--r-card); }
.tk { font-size: var(--fs-subhead); font-weight: 700; color: var(--c, var(--text-muted)); }
.tv { font-size: 2.5rem; font-weight: 300; line-height: 1.05; letter-spacing: -0.04em; color: var(--text); }
.all { --c: var(--tint); } .learned { --c: var(--evidence); } .practiced { --c: var(--fix); } .review { --c: var(--pressure); }
.lec { margin-top: 16px; }
.sec { display: flex; align-items: center; gap: 12px; min-height: 44px; }
.n { width: 28px; height: 28px; display: grid; place-items: center; border-radius: 50%; background: var(--surface-2); color: var(--text-muted); font-family: var(--font-display); font-size: var(--fs-footnote); font-weight: 600; flex-shrink: 0; }
.sec-main { flex: 1; min-width: 0; }
.sec-t { font-size: var(--fs-callout); }
.acts { display: flex; gap: 6px; flex-shrink: 0; }
.state { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 9px; border-radius: var(--r-pill); white-space: nowrap; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
.state.new { --c: var(--question-soft); }
/* 手机宽度：入口按钮与状态标签移到章节名下面一行，章节名不被挤窄 */
@media (max-width: 600px) {
  .sec { flex-wrap: wrap; padding: 6px 0; row-gap: 6px; }
  .sec-main { flex-basis: calc(100% - 40px); }
  .sec .acts { margin-left: 40px; }
  .sec .state { margin-left: auto; }
}
.empty { display: grid; justify-items: center; gap: 6px; color: var(--text-muted); }
.empty p { margin: 0; }
</style>
