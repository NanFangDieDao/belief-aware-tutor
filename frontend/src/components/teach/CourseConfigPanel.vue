<script setup lang="ts">
// 课程详情的“导师设置”标签（DOC-07 5.20 第 5.4 节，变更 C-017；第 11 轮 U11-03 由设置页移入课程；第 12 轮 U12-01 改为一栏）：
// 导师、审稿、向量模型与检查强度；每次保存生成新版本。表单在上，版本历史在下面折叠。
// 检查强度默认“自动（按体检建议）”：按导师模型最近一次体检的建议取完整或按需核对；导师模型还没有体检时，保存后自动发起一次（FR-CHK-09）。
// “关闭”只在“高级”折叠区中出现，并注明仅用于对照实验。
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SemTag from '@/components/SemTag.vue'
import { api } from '@/api/client'
import type { ConfigLevel, CourseConfigView, ModelRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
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
    if (cur.value.guard_level === 'off') advanced.value = true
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
    <div v-if="hist.length === 0 && !loadingCfg" class="notice rise" role="alert">
      <Icon name="alert" :size="18" />
      <div><b>保存设置后学生才能使用</b></div>
    </div>
    <form class="surface panel form rise" @submit.prevent="save">
        <label class="field"><span>导师模型</span>
          <select v-model.number="form.tutor_model_id" class="select">
            <option v-for="m in chat" :key="m.id" :value="m.id">{{ m.name }}{{ m.last_ping_ok === false ? '（连接失败）' : '' }}</option>
          </select>
        </label>
        <div class="rec-line" aria-live="polite">
          <template v-if="state.running">
            <span class="spinner" aria-hidden="true" />
            <span class="muted">体检进行中 <span class="num">{{ state.running.done }}/{{ state.running.total }}</span></span>
            <RouterLink :to="`/teach/settings/checkups/${state.running.id}`" class="small">查看进度</RouterLink>
          </template>
          <template v-else-if="state.latest">
            <span class="dim">体检建议</span>
            <SemTag v-if="state.latest.recommendation" :kind="state.latest.recommendation" :label="LEVEL_NAME[state.latest.recommendation]" />
            <RouterLink :to="`/teach/settings/checkups/${state.latest.id}`" class="small">查看报告</RouterLink>
          </template>
          <span v-else class="dim">尚未体检{{ form.guard_level === 'auto' ? '，保存后自动发起' : '' }}</span>
        </div>
        <label class="field"><span>审稿模型</span>
          <select v-model.number="form.reviewer_model_id" class="select">
            <option v-for="m in chat" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
        </label>
        <label class="field"><span>向量模型</span>
          <select v-model="form.embedding_model_id" class="select">
            <option :value="null">不使用</option>
            <option v-for="m in embed" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
        </label>
        <div class="field"><span>检查强度</span>
          <SegmentedControl v-if="form.guard_level !== 'off'" v-model="level" label="检查强度" :options="LEVELS" />
          <p class="muted small">{{ DESC[form.guard_level] }}</p>
          <p v-if="form.guard_level === 'auto'" class="small">当前生效：<strong>{{ LEVEL_NAME[effective] }}</strong></p>
          <p v-if="mismatch" class="warn small" role="note">该导师模型的体检建议为完整核对。</p>
        </div>
        <details class="adv" :open="advanced" @toggle="advanced = ($event.target as HTMLDetailsElement).open">
          <summary>高级</summary>
          <div class="adv-body">
            <label class="sw-row"><input type="checkbox" role="switch" class="switch" :checked="form.guard_level === 'off'"
                                         @change="form.guard_level = ($event.target as HTMLInputElement).checked ? 'off' : 'auto'" />关闭核对<span class="dim">仅用于对照实验</span></label>
            <div class="grid grid-2">
              <label class="field"><span>导师温度</span><input v-model="form.temperature" class="input num" placeholder="默认" type="number" step="0.1" min="0" max="2" /></label>
              <label class="field"><span>备注</span><input v-model="form.note" class="input" maxlength="200" placeholder="如：试用第二周" /></label>
            </div>
          </div>
        </details>
        <div class="foot">
          <span v-if="cur" class="dim num">当前第 {{ cur.version }} 版</span>
          <span class="sp" />
          <button class="btn btn-primary" type="submit" :disabled="saving || !form.tutor_model_id">{{ saving ? '保存中…' : cur ? '保存为新版本' : '保存设置' }}</button>
        </div>
    </form>
    <details v-if="hist.length" class="surface hist-box rise" style="--i: 1">
        <summary><span>版本历史</span><span class="dim num">{{ hist.length }} 个版本</span><Icon name="chevron-down" :size="14" class="chev" /></summary>
        <ol class="hist">
          <li v-for="(h, i) in hist" :key="h.id" class="rise" :style="stagger(i)">
            <span class="ver num">v{{ h.version }}</span>
            <div>
              <div><span class="num">{{ h.tutor_model }}</span> <span class="dim">/ 审稿</span> <span class="num">{{ h.reviewer_model }}</span>
                <template v-if="h.embedding_model"> <span class="dim">/ 向量</span> <span class="num">{{ h.embedding_model }}</span></template>
                <span class="lv">{{ LEVEL_NAME[h.guard_level] }}</span></div>
              <div class="dim">{{ fmtTime(h.created_at) }}<template v-if="h.note"> · {{ h.note }}</template></div>
            </div>
          </li>
        </ol>
    </details>
  </div>
</template>

<style scoped>
.cfg { display: grid; gap: 14px; max-width: 720px; }
.form { display: grid; gap: 16px; align-content: start; }
.foot { display: flex; align-items: center; gap: 12px; padding-top: 14px; border-top: 1px solid var(--divider); }
.sp { flex: 1; }
.notice { display: flex; gap: 12px; align-items: flex-start; padding: 14px 16px; border-radius: var(--r-card);
  background: var(--tint-soft); color: var(--text); }
.notice > :first-child { color: var(--tint); flex-shrink: 0; margin-top: 2px; }
.notice div { display: grid; gap: 2px; }
.notice span { color: var(--text-muted); font-size: var(--fs-subhead); }
.notice > .btn { margin-left: auto; align-self: center; }
.rec-line { display: flex; gap: 10px; align-items: center; margin-top: -8px; }
.small { font-size: var(--fs-footnote); margin: 0; }
.warn { color: var(--accent-text); font-weight: 600; }
.adv { border-top: 1px solid var(--divider); padding-top: 12px; }
.adv summary { cursor: pointer; font-size: var(--fs-subhead); font-weight: 600; color: var(--text-muted); width: fit-content; }
.adv summary:hover { color: var(--text); }
.adv-body { display: grid; gap: 14px; margin-top: 12px; }
.sw-row { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-callout); cursor: pointer; }
.sw-row .dim { font-size: var(--fs-footnote); }
.lv { margin-left: 6px; font-size: var(--fs-footnote); color: var(--text-muted); }
.hist-box { padding: 0 22px; }
.hist-box summary { display: flex; align-items: center; gap: 10px; min-height: 52px; cursor: pointer; list-style: none; font-weight: 600; }
.hist-box summary::-webkit-details-marker { display: none; }
.hist-box summary .chev { margin-left: auto; color: var(--text-muted); transition: transform 0.4s var(--spring); }
.hist-box[open] summary .chev { transform: rotate(180deg); }
.hist { list-style: none; margin: 0 0 14px; padding: 0; }
.hist li { display: flex; gap: 14px; align-items: flex-start; padding: 10px 0; border-top: 1px solid var(--divider); font-size: var(--fs-subhead); }
.ver { font-weight: 700; color: var(--text); min-width: 36px; }
</style>
