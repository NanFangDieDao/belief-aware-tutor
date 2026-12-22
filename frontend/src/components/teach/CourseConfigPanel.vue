<script setup lang="ts">
// 课程详情的“导师设置”标签（DOC-07 5.20 第 5.4 节，变更 C-017；第 11 轮 U11-03 由设置页移入课程；第 13 轮 U13-03 改为两栏）：
// 左栏表单（导师、审稿、向量模型与检查强度，每次保存生成新版本）；右栏上为所选导师模型的体检结论，下为版本历史时间线。
// 检查强度默认“自动（按体检建议）”：按导师模型最近一次体检的建议取完整或按需核对；导师模型还没有体检时，保存后自动发起一次（FR-CHK-09）。
// “关闭核对”只供评估脚本使用（第 16 轮 R16-15），界面不再提供；旧版本是“关闭”的，打开时按“自动”显示，保存后即为自动。
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import { api } from '@/api/client'
import type { ConfigLevel, CourseConfigView, ModelRow } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError, toastOk } from '@/ui'

const auth = useAuth()
const cid = computed(() => auth.course?.id)
const models = ref<ModelRow[]>([])
const cur = ref<CourseConfigView | null>(null)
const hist = ref<CourseConfigView[]>([])
const form = reactive({ tutor_model_id: 0, reviewer_model_id: 0, embedding_model_id: null as number | null, guard_level: 'auto' as ConfigLevel, note: '', temperature: '' as string | number })
const saving = ref(false)
const advanced = ref(false)
let timer: number | undefined
const loadingCfg = ref(true)
const allHist = ref(false)
const shownHist = computed(() => (allHist.value ? hist.value : hist.value.slice(0, 5)))
const tutorName = computed(() => models.value.find((m) => m.id === form.tutor_model_id)?.name || '')
async function load() {
  loadingCfg.value = true
  models.value = await api.get<ModelRow[]>('/models')
  cur.value = await api.get<CourseConfigView>(`/courses/${cid.value}/config`).catch(() => null)
  hist.value = await api.get<CourseConfigView[]>(`/courses/${cid.value}/config/history`)
  loadingCfg.value = false
  if (cur.value) {
    Object.assign(form, { tutor_model_id: cur.value.tutor_model_id, reviewer_model_id: cur.value.reviewer_model_id,
      embedding_model_id: cur.value.embedding_model_id ?? null, guard_level: cur.value.guard_level,
      note: '', temperature: (cur.value.tutor_params.temperature as number) ?? '' })
    if (cur.value.guard_level === 'off') form.guard_level = 'auto'
  } else if (chat.value.length) {
    form.tutor_model_id = form.reviewer_model_id = chat.value[0].id
  }
  // 体检进行中时每 5 秒刷新一次进度
  clearTimeout(timer)
  if (cur.value?.tutor_checkup?.running) timer = window.setTimeout(() => load().catch(() => {}), 5000)
}
onMounted(() => load().catch(toastError))
onBeforeUnmount(() => clearTimeout(timer))

const chat = computed(() => models.value.filter((m) => !m.disabled && m.purpose !== 'embedding'))
const embed = computed(() => models.value.filter((m) => !m.disabled && m.purpose === 'embedding'))
const rec = (id: number) => models.value.find((m) => m.id === id)?.latest_checkup
const LEVELS: { value: ConfigLevel; label: string }[] = [
  { value: 'auto', label: '自动' }, { value: 'full', label: '完整核对' }, { value: 'scheduled', label: '按需核对' },
]
const DESC: Record<ConfigLevel, string> = {
  auto: '按体检建议选择',
  full: '每一轮都核对',
  scheduled: '学生坚持或有新说法时核对',
  off: '不核对',
}
const LEVEL_NAME: Record<string, string> = { auto: '自动', full: '完整核对', scheduled: '按需核对', off: '关闭' }
const level = computed({ get: () => (form.guard_level === 'off' ? 'auto' : form.guard_level), set: (v: ConfigLevel) => { form.guard_level = v } })
const tutorChanged = computed(() => !!cur.value && cur.value.tutor_model_id !== form.tutor_model_id)
// 当前所选导师模型的体检状态（已保存的配置给出进度；改选模型时用模型列表中的最近体检）
const state = computed(() => {
  if (cur.value && !tutorChanged.value && cur.value.tutor_checkup) return cur.value.tutor_checkup
  const r = rec(form.tutor_model_id)
  return { latest: r ? { id: r.id, recommendation: r.recommendation, reason: r.reason, finished_at: null } : null, running: null }
})
const effective = computed(() => (form.guard_level !== 'auto' ? form.guard_level : state.value.latest?.recommendation || 'full'))
const mismatch = computed(() => state.value.latest?.recommendation === 'full' && form.guard_level === 'scheduled')

async function save() {
  saving.value = true
  try {
    const params: Record<string, unknown> = {}
    if (form.temperature !== '' && form.temperature !== null) params.temperature = Number(form.temperature)
    const r = await api.put<CourseConfigView>(`/courses/${cid.value}/config`, { tutor_model_id: form.tutor_model_id, reviewer_model_id: form.reviewer_model_id,
      embedding_model_id: form.embedding_model_id, guard_level: form.guard_level, tutor_params: params, note: form.note || null })
    const first = !cur.value
    toastOk(r.checkup_started ? '已保存，正在体检' : '已保存')
    await Promise.all([load(), first ? auth.load() : null])
  } catch (e) { toastError(e) } finally { saving.value = false }
}
</script>

<template>
  <div class="cfg">
    <!-- 还没有登记任何对话模型：不给一张空下拉的表单，直接去登记（R16-07） -->
    <section v-if="!loadingCfg && !chat.length && !cur" class="surface panel all" data-test="config-no-model">
      <EmptyState icon="cpu" title="还没有可用的模型">
        <RouterLink class="btn btn-primary" to="/teach/settings/models">登记模型<Icon name="arrow" :size="15" /></RouterLink>
      </EmptyState>
    </section>
    <template v-else>
    <div v-if="hist.length === 0 && !loadingCfg" class="notice rise" role="alert">
      <Icon name="alert" :size="18" />
      <div><b>保存设置后学生才能使用</b></div>
    </div>
    <form class="surface panel form rise" data-test="config-form" @submit.prevent="save">
      <div class="panel-head sem-head sem-ink">
        <h2 class="sem-h"><span class="sem-ic"><Icon name="sliders" :size="13" /></span>导师设置</h2>
        <span v-if="cur" class="dim num">第 {{ cur.version }} 版</span>
      </div>
      <div class="grid-2 pair">
        <label class="field"><span>导师模型</span>
          <select v-model.number="form.tutor_model_id" class="select">
            <option v-for="m in chat" :key="m.id" :value="m.id">{{ m.name }}{{ m.last_ping_ok === false ? '（连接失败）' : '' }}</option>
          </select>
        </label>
        <label class="field"><span>审稿模型</span>
          <select v-model.number="form.reviewer_model_id" class="select">
            <option v-for="m in chat" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
        </label>
      </div>
      <label class="field"><span>向量模型</span>
        <select v-model="form.embedding_model_id" class="select">
          <option :value="null">不使用</option>
          <option v-for="m in embed" :key="m.id" :value="m.id">{{ m.name }}</option>
        </select>
      </label>
      <div class="field"><span>检查强度</span>
        <SegmentedControl v-model="level" label="检查强度" :options="LEVELS" />
        <p class="muted small">{{ DESC[form.guard_level] }}<template v-if="form.guard_level === 'auto'">，当前生效 <strong>{{ LEVEL_NAME[effective] }}</strong></template></p>
        <p v-if="mismatch" class="warn small" role="note">该导师模型的体检建议为完整核对。</p>
      </div>
      <details class="adv" :open="advanced" @toggle="advanced = ($event.target as HTMLDetailsElement).open">
        <summary>高级</summary>
        <div class="adv-body">
          <div class="grid grid-2">
            <label class="field"><span>导师温度</span><input v-model="form.temperature" class="input num" placeholder="默认" type="number" step="0.1" min="0" max="2" /></label>
            <label class="field"><span>备注</span><input v-model="form.note" class="input" maxlength="200" placeholder="如：期中后调整" /></label>
          </div>
        </div>
      </details>
      <div class="foot">
        <span class="sp" />
        <button class="btn btn-primary" type="submit" :disabled="saving || !form.tutor_model_id">{{ saving ? '保存中…' : cur ? '保存为新版本' : '保存设置' }}</button>
      </div>
    </form>

    <aside class="side">
      <section class="surface panel verdict rise" style="--i: 1" aria-live="polite" data-test="config-verdict">
        <div class="panel-head sem-head">
          <h2 class="sem-h"><span class="sem-ic"><Icon name="shield" :size="13" /></span>体检结论</h2>
          <span class="dim num v-model" :title="tutorName">{{ tutorName }}</span>
        </div>
        <template v-if="state.running">
          <div class="v-big">体检进行中</div>
          <div class="bar" role="progressbar" :aria-valuenow="state.running.done" :aria-valuemax="state.running.total" aria-label="体检进度">
            <i :style="{ width: `${(100 * state.running.done) / Math.max(1, state.running.total)}%` }" />
          </div>
          <div class="v-row"><span class="num dim">{{ state.running.done }}/{{ state.running.total }}</span><RouterLink :to="`/teach/settings/checkups/${state.running.id}`" class="small">查看进度</RouterLink></div>
        </template>
        <template v-else-if="state.latest">
          <div class="v-label">建议</div>
          <div class="v-big">{{ state.latest.recommendation ? LEVEL_NAME[state.latest.recommendation] : '暂无建议' }}</div>
          <p v-if="state.latest.reason" class="v-why">{{ state.latest.reason }}</p>
          <div class="v-row">
            <span class="dim small">{{ tutorChanged ? '保存后按这份结论生效' : form.guard_level === 'auto' ? '检查强度按此生效' : `已手动设为${LEVEL_NAME[form.guard_level]}` }}</span>
            <RouterLink :to="`/teach/settings/checkups/${state.latest.id}`" class="small">查看报告</RouterLink>
          </div>
        </template>
        <template v-else>
          <div class="v-big">尚未体检</div>
          <p class="v-why">{{ form.guard_level === 'auto' ? '保存后自动发起一次体检。' : '可以在模型页发起体检。' }}</p>
        </template>
      </section>

      <section v-if="hist.length" class="surface panel hist-box rise" style="--i: 2" data-test="config-history">
        <div class="panel-head">
          <h2>版本历史</h2><span class="dim num">{{ hist.length }} 个版本</span>
        </div>
        <ol class="hist">
          <li v-for="(h, i) in shownHist" :key="h.id" :class="{ now: i === 0 }">
            <span class="dot" aria-hidden="true" />
            <div class="h-body">
              <div class="h-top"><span class="ver num">v{{ h.version }}</span><span v-if="i === 0" class="sem-pill sem-ink">当前</span><span class="dim small h-time">{{ fmtTime(h.created_at) }}</span></div>
              <div class="h-models"><span class="num">{{ h.tutor_model }}</span><span class="dim"> · 审稿 </span><span class="num">{{ h.reviewer_model }}</span>
                <template v-if="h.embedding_model"><span class="dim"> · 向量 </span><span class="num">{{ h.embedding_model }}</span></template></div>
              <div class="dim small">{{ LEVEL_NAME[h.guard_level] }}<template v-if="h.note"> · {{ h.note }}</template></div>
            </div>
          </li>
        </ol>
        <button v-if="hist.length > 5" class="btn btn-plain btn-sm more" type="button" @click="allHist = !allHist">{{ allHist ? '收起' : `显示全部 ${hist.length} 个版本` }}</button>
      </section>
    </aside>
    </template>
  </div>
</template>

<style scoped>
.cfg { display: grid; gap: 16px; grid-template-columns: minmax(0, 1.3fr) minmax(300px, 1fr); align-items: start; container-type: inline-size; }
.notice, .all { grid-column: 1 / -1; }
@container (max-width: 760px) { .cfg > * { grid-column: 1 / -1; } }
.form { display: grid; gap: 18px; align-content: start; }
.pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.foot { display: flex; align-items: center; gap: 12px; padding-top: 14px; border-top: 1px solid var(--divider); }
.sp { flex: 1; }
.notice { display: flex; gap: 12px; align-items: flex-start; padding: 14px 16px; border-radius: var(--r-card); background: var(--fill); color: var(--text-2); }
.notice > :first-child { flex-shrink: 0; margin-top: 2px; }
.small { font-size: var(--fs-footnote); margin: 0; }
.warn { color: var(--ochre-text); font-weight: 600; }
.adv { border-top: 1px solid var(--divider); padding-top: 12px; }
.adv summary { cursor: pointer; font-size: var(--fs-subhead); font-weight: 600; color: var(--text-muted); width: fit-content; }
.adv summary:hover { color: var(--text); }
.adv-body { display: grid; gap: 14px; margin-top: 12px; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.sw-row .dim { font-size: var(--fs-footnote); }
.side { display: grid; gap: 16px; align-content: start; min-width: 0; }
.verdict { display: grid; gap: 8px; }
.verdict > .panel-head.sem-head { background: transparent; margin-bottom: 0; }
.v-model { max-width: 45%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.v-label { font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }
.v-big { font-size: 1.75rem; font-weight: 650; letter-spacing: -0.02em; line-height: 1.15; color: var(--text); }
.v-why { margin: 0; color: var(--text-muted); font-size: var(--fs-subhead); line-height: 1.55; }
.v-row { display: flex; align-items: center; gap: 12px; justify-content: space-between; flex-wrap: wrap; margin-top: 4px; }
.bar { height: 6px; border-radius: 3px; background: var(--fill-strong); overflow: hidden; }
.bar i { display: block; height: 100%; border-radius: inherit; background: var(--ink); transition: width 0.6s var(--ease); }
.hist-box { display: grid; gap: 4px; }
.hist { list-style: none; margin: 0; padding: 0; position: relative; }
.hist li { position: relative; display: flex; gap: 14px; padding: 10px 0 12px; }
.hist li::before { content: ''; position: absolute; left: 5px; top: 22px; bottom: -10px; width: 2px; background: var(--divider); }
.hist li:last-child::before { display: none; }
.dot { width: 12px; height: 12px; border-radius: 50%; margin-top: 5px; flex-shrink: 0; background: var(--surface); box-shadow: inset 0 0 0 2px color-mix(in srgb, var(--ink) 35%, var(--divider)); position: relative; z-index: 1; }
.now .dot { background: var(--ink); box-shadow: 0 0 0 4px var(--ink-soft); }
.h-body { display: grid; gap: 3px; min-width: 0; font-size: var(--fs-subhead); }
.h-top { display: flex; align-items: center; gap: 8px; }
.h-time { margin-left: auto; }
.h-models { overflow-wrap: anywhere; }
.ver { font-weight: 700; color: var(--text); }
.now .ver { color: var(--ink-text); }
.more { justify-self: start; }
</style>
