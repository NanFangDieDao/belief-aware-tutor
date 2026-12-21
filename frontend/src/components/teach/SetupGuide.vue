<script setup lang="ts">
// 首次使用（第 16 轮 R16-07，DOC-07 5.32）：六步没做完时，学情页顶部显示这张卡片；全部做完后不再显示。
// 六步一条线：登记模型 → 体检 → 建课程 → 导入讲义 → 开放给学生 → 生成学生账号；做完的打勾，
// 第一步没做完的是“当前”，下面一句说明和一个按钮直接去做。窄屏时改为竖排。
import { computed, onMounted, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { SetupView } from '@/api/types'

const st = ref<SetupView | null>(null)
onMounted(async () => {
  try { st.value = await api.get<SetupView>('/setup') } catch { st.value = null }
})

interface Step { key: string; label: string; done: boolean; note: string; what: string; go: string; action: string }
const steps = computed<Step[]>(() => {
  const s = st.value
  const course = s?.course_id ? `/teach/courses/${s.course_id}` : '/teach/courses'
  return [
    { key: 'model', label: '登记模型', done: !!s?.models, note: s?.models ? `${s.models} 个` : '',
      what: '填模型的接口地址、模型名和密钥所在的环境变量名。', go: '/teach/settings/models?new=1', action: '登记模型' },
    { key: 'checkup', label: '体检', done: !!s?.checkups, note: s?.checkups ? '已体检' : '',
      what: '在模型列表里给导师模型做一次体检，按结果定核对的强度。', go: '/teach/settings/models', action: '去体检' },
    { key: 'course', label: '建课程', done: !!s?.courses, note: s?.courses ? `${s.courses} 门` : '',
      what: '课程名可以先不填，导入第一份讲义后按讲义起名。', go: '/teach/courses?new=1', action: '新建课程' },
    // 课程还没保存导师设置（建课程时还没有能用的模型）时先去导师设置（R16-17）
    s?.courses && !s.configured
      ? { key: 'lecture', label: '导入讲义', done: false, note: '', what: '先在导师设置里选好模型，再上传讲义。', go: `${course}#tutor`, action: '导师设置' }
      : { key: 'lecture', label: '导入讲义', done: !!s?.lectures, note: s?.lectures ? `${s.lectures} 份` : '',
          what: '支持 PDF、Word、PowerPoint、Markdown 和纯文本。', go: course, action: '上传讲义' },
    { key: 'open', label: '开放给学生', done: !!s?.opened, note: s?.opened ? '已开放' : '',
      what: '选全体学生，或者某几个班级。', go: `${course}#scope`, action: '设置开放范围' },
    { key: 'students', label: '生成学生账号', done: !!s?.students, note: s?.students ? `${s.students} 个` : '',
      what: '按班级批量生成，账号和邀请码可以导出成表格发给学生。', go: '/teach/students/accounts', action: '生成账号' },
  ]
})
const cur = computed(() => steps.value.findIndex((x) => !x.done))
const doneN = computed(() => steps.value.filter((x) => x.done).length)
</script>

<template>
  <section v-if="st && cur >= 0" class="guide surface" aria-labelledby="guide-t">
    <header class="hd">
      <h2 id="guide-t">开始使用</h2>
      <span v-if="st" class="cnt num">{{ doneN }} / 6</span>
    </header>

    <ol class="track" >
      <li v-for="(x, i) in steps" :key="x.key" class="step"
          :class="{ done: st && x.done, cur: st && i === cur, linked: st && i > 0 && steps[i - 1].done && (x.done || i === cur) }" :style="{ '--i': i }"
          :aria-current="st && i === cur ? 'step' : undefined">
        <span class="node" aria-hidden="true">
          <Icon v-if="st && x.done" name="check" :size="14" /><template v-else>{{ i + 1 }}</template>
        </span>
        <span class="lb">{{ x.label }}</span>
        <span class="nt num">{{ st ? (x.done ? x.note : i === cur ? '下一步' : '') : '' }}</span>
        <span class="sr-only">{{ st ? (x.done ? '已完成' : i === cur ? '当前这一步' : '还没做') : '' }}</span>
      </li>
    </ol>

    <div v-if="st && cur >= 0" :key="cur" class="now">
      <div class="txt">
        <b>{{ steps[cur].label }}</b>
        <p>{{ steps[cur].what }}</p>
      </div>
      <RouterLink class="btn btn-primary" :to="steps[cur].go">{{ steps[cur].action }}<Icon name="arrow" :size="15" /></RouterLink>
    </div>
  </section>
</template>

<style scoped>
.guide { padding: 22px 24px 24px; border-radius: var(--r-panel); display: grid; gap: 22px; }
.hd { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; }
h2 { margin: 0; font-size: var(--fs-title-3); font-weight: 700; }
.cnt { font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }

/* 一条横线串起六个节点；做完的一段墨蓝 */
.track { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); }
.step { position: relative; display: grid; justify-items: center; gap: 6px; text-align: center; padding: 0 4px;
        animation: step-in 0.45s var(--spring-soft) both; animation-delay: calc(var(--i) * 50ms); }
.step::before { content: ''; position: absolute; top: 15px; left: calc(-50% + 18px); right: calc(50% + 18px); height: 2px; border-radius: 1px;
                background: var(--divider); }
.step:first-child::before { display: none; }
.step.linked::before { background: var(--tint); }
.node { position: relative; z-index: 1; width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center;
        font-size: var(--fs-footnote); font-weight: 700; color: var(--text-muted); background: var(--fill); transition: background 0.3s, color 0.3s; }
.done .node { color: var(--on-tint); background: var(--tint); }
.cur .node { color: var(--tint); background: var(--surface-raised); box-shadow: inset 0 0 0 2px var(--tint); }
.cur .node::after { content: ''; position: absolute; inset: -5px; border-radius: 50%; box-shadow: 0 0 0 2px var(--tint-soft);
                    animation: ring 2.4s var(--ease) infinite; }
.lb { font-size: var(--fs-subhead); font-weight: 600; color: var(--text-2); }
.done .lb, .cur .lb { color: var(--text); }
.nt { min-height: 1.3em; font-size: var(--fs-caption); color: var(--text-muted); }
.cur .nt { color: var(--accent-text); font-weight: 600; }

.now { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 16px 18px; border-radius: 16px;
       background: var(--tint-soft); animation: step-in 0.4s var(--spring-soft) both; }
.txt { min-width: 0; }
.txt b { font-size: var(--fs-callout); }
.txt p { margin: 2px 0 0; font-size: var(--fs-subhead); color: var(--text-2); line-height: 1.55; }
.now .btn { flex-shrink: 0; gap: 6px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }

@keyframes step-in { from { opacity: 0; transform: translateY(6px); } }
@keyframes ring { 0% { transform: scale(0.9); opacity: 1; } 70%, 100% { transform: scale(1.25); opacity: 0; } }

/* 窄屏：竖排，线在左侧 */
@media (max-width: 720px) {
  .guide { padding: 18px 16px 18px; }
  .track { grid-template-columns: 1fr; gap: 0; }
  .step { grid-template-columns: 32px 1fr auto; justify-items: start; align-items: center; column-gap: 12px; text-align: left; padding: 8px 0; }
  .step::before { top: calc(-50% + 16px); bottom: calc(50% + 16px); left: 15px; right: auto; width: 2px; height: auto; }
  .nt { min-height: 0; }
  .now { flex-direction: column; align-items: stretch; }
  .now .btn { justify-content: center; }
}
@media (prefers-reduced-motion: reduce) { .step, .now { animation: none; } .cur .node::after { animation: none; opacity: 0; } }
</style>
