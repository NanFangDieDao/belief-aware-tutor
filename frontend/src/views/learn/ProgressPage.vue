<script setup lang="ts">
// 学习进度（DOC-07 3.0 第 5.4 节，FR-LRN-03）：按讲义章节的分组列表，每节末端为“已学 / 已练 / 建议巩固”；
// 每一节都有“练一练”：新建对话并请智能体就这一节出题（N8-00；“建议巩固”的节用强调样式）；
// 还有“从这里开始 / 再学一遍”：新建对话，请导师围绕这一节讲解（U4-14）。不显示误解标签（ADR-012）。
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import ProgressRing from '@/components/ProgressRing.vue'
import StatTile from '@/components/StatTile.vue'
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
// 墨带上的关键数字（第 13 轮 U13-05）：章节（墨蓝）· 已学 / 已练（松绿，掌握）· 建议巩固（赭，待处理）
const tiles = computed(() => {
  const s = data.value?.summary
  return [
    { k: '章节', v: s?.sections, tone: 'ink', icon: 'book', hint: data.value ? `${data.value.lectures.length} 份讲义` : '' }, { k: '已学', v: s?.learned, tone: 'pine', icon: 'check' },
    { k: '已练', v: s?.practiced, tone: 'pine', icon: 'pencil' }, { k: '建议巩固', v: s?.review, tone: 'ochre', icon: 'question' },
  ]
})
const light = document.documentElement.dataset.scheme === 'b'   // 色彩方向比较期间的方案 B
const touched = (secs: ProgressSection[]) => secs.filter((x) => x.state !== 'new').length
const overall = computed(() => {
  const all = (data.value?.lectures || []).flatMap((l) => l.sections)
  return { done: touched(all), total: all.length }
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
    <PageBand>
      <template #title><h1>学习进度</h1></template>
      <template #sub>{{ auth.course?.name }}<template v-if="auth.course?.ended"> · 这门课已经结束</template></template>
      <template v-if="data && overall.total" #actions>
        <div class="overall" :class="{ light }" data-test="progress-overall">
          <ProgressRing :done="overall.done" :total="overall.total" :size="92" :color="light ? 'var(--pine)' : 'var(--pine-on)'" :track="light ? 'var(--fill-strong)' : 'rgba(245, 247, 252, 0.14)'" />
          <div class="ov-t"><b>学过 {{ overall.done }} 节</b><span>共 {{ overall.total }} 节</span></div>
        </div>
      </template>
      <template v-if="auth.course">
        <StatTile v-for="(t, i) in tiles" :key="t.k" band :tone="t.tone" :label="t.k" :icon="t.icon" :value="t.v" :hint="t.hint" :index="i" />
      </template>
    </PageBand>

    <div v-if="!auth.course" class="surface panel empty">
      <Icon name="book" :size="28" /><p>现在没有正在开的课程</p>
    </div>
    <template v-else>
    <div v-if="!data" class="surface panel"><div class="skel-rows"><span v-for="i in 6" :key="i" class="skel" /></div></div>
    <div v-else-if="!data.lectures.length" class="surface panel empty">
      <Icon name="book" :size="28" /><p>还没有可学的讲义</p>
    </div>
    <section v-for="lec in data?.lectures || []" :key="lec.id" class="surface panel lec rise">
      <div class="panel-head">
        <h2>{{ lec.title }}</h2>
        <span class="lec-prog"><i class="bar" aria-hidden="true"><i :style="{ width: `${(100 * touched(lec.sections)) / Math.max(1, lec.sections.length)}%` }" /></i><span class="num">{{ touched(lec.sections) }}/{{ lec.sections.length }} 节学过</span></span>
      </div>
      <ul class="grouped">
        <li v-for="sec in lec.sections" :key="sec.section_id" class="sec">
          <span class="n num" :class="STATE[sec.state].cls">{{ sec.n }}</span>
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
.overall { display: flex; align-items: center; gap: 14px; }
.overall :deep(.big) { font-size: 1.5rem; }
.overall :deep(.center .muted) { display: none; }
.ov-t { display: grid; gap: 2px; font-size: var(--fs-subhead); color: var(--on-band-2); }
.ov-t b { color: var(--on-band); font-size: var(--fs-callout); }
.overall.light .ov-t { color: var(--text-muted); } .overall.light .ov-t b { color: var(--text); }
.lec + .lec, .panel + .lec { margin-top: 16px; }
.lec-prog { display: inline-flex; align-items: center; gap: 10px; font-size: var(--fs-footnote); color: var(--text-muted); }
.lec-prog .bar { display: block; width: 120px; height: 6px; border-radius: 3px; background: var(--fill-strong); overflow: hidden; }
.lec-prog .bar > i { display: block; height: 100%; border-radius: 3px; background: var(--pine); transition: width 0.8s var(--ease-out); }
.sec { display: flex; align-items: center; gap: 12px; min-height: 44px; }
.n { width: 28px; height: 28px; display: grid; place-items: center; border-radius: 50%; background: var(--surface-2); color: var(--text-muted); font-family: var(--font-display); font-size: var(--fs-footnote); font-weight: 600; flex-shrink: 0; }
/* 节号圆标跟着状态上色：学过 / 练过是松绿，建议巩固是赭，未开始保持灰 */
.n.learned, .n.practiced { background: var(--pine); color: #f5f7fc; }
.n.review { background: var(--ochre); color: #f5f7fc; }
.sec-main { flex: 1; min-width: 0; }
.sec-t { font-size: var(--fs-callout); }
.acts { display: flex; gap: 6px; flex-shrink: 0; }
.state { font-size: var(--fs-footnote); font-weight: 600; padding: 2px 9px; border-radius: var(--r-pill); white-space: nowrap; color: var(--c-text); background: var(--c-soft); }
.state.new { --c-text: var(--question-soft); --c-soft: var(--fill); }
.state.learned, .state.practiced { --c-text: var(--pine-text); --c-soft: var(--pine-soft); }
.state.review { --c-text: var(--ochre-text); --c-soft: var(--ochre-soft); }
/* 手机宽度：入口按钮与状态标签移到章节名下面一行，章节名不被挤窄 */
@media (max-width: 600px) {
  .sec { flex-wrap: wrap; padding: 6px 0; row-gap: 6px; }
  .sec-main { flex-basis: calc(100% - 40px); }
  .sec .acts { margin-left: 40px; }
  .sec .state { margin-left: auto; }
  .lec-prog .bar { width: 64px; }
}
.empty { display: grid; justify-items: center; gap: 6px; color: var(--text-muted); }
.empty p { margin: 0; }
</style>
