<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SemTag from '@/components/SemTag.vue'
import { api, ApiError } from '@/api/client'
import type { CourseConfigView, CourseCreated, Level, ModelRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { useAuth } from '@/stores/auth'
import { fmtTime, toastError, toastOk } from '@/ui'

const auth = useAuth()
const cid = computed(() => auth.course?.id)
const models = ref<ModelRow[]>([])
const cur = ref<CourseConfigView | null>(null)
const hist = ref<CourseConfigView[]>([])
const form = reactive({ tutor_model_id: 0, reviewer_model_id: 0, guard_level: 'full' as Level, note: '', temperature: '' as string | number })
const saving = ref(false)
const newCourse = reactive({ open: false, name: '', busy: false })

async function createCourse() {
  newCourse.busy = true
  try {
    const c = await api.post<CourseCreated>('/courses', { name: newCourse.name.trim() })
    await auth.load()
    auth.selectCourse(c.id)
    toastOk(`已新建课程“${c.name}”，你是这门课程的教师`)
    Object.assign(newCourse, { open: false, name: '' })
    await load()
  } catch (e) { toastError(e) } finally { newCourse.busy = false }
}

async function load() {
  models.value = await api.get<ModelRow[]>('/models')
  cur.value = await api.get<CourseConfigView>(`/courses/${cid.value}/config`).catch(() => null)
  hist.value = await api.get<CourseConfigView[]>(`/courses/${cid.value}/config/history`)
  if (cur.value) {
    Object.assign(form, { tutor_model_id: cur.value.tutor_model_id, reviewer_model_id: cur.value.reviewer_model_id, guard_level: cur.value.guard_level,
      note: '', temperature: (cur.value.tutor_params.temperature as number) ?? '' })
  } else if (models.value.length) {
    form.tutor_model_id = form.reviewer_model_id = models.value[0].id
  }
}
onMounted(() => load().catch(toastError))
const usable = computed(() => models.value.filter((m) => !m.disabled))
const rec = (id: number) => models.value.find((m) => m.id === id)?.latest_checkup
const LEVELS = [{ value: 'full' as Level, label: '完整防护' }, { value: 'scheduled' as Level, label: '调度防护' }, { value: 'off' as Level, label: '关闭' }]
const DESC: Record<Level, string> = {
  full: '每一轮都做立场抽取、依据核验与审稿，必要时重写。最稳妥，调用最多。',
  scheduled: '学生给出证据或施压、出现新主张时完整防护；其余轮次先做本地判定，有问题再升级。',
  off: '只记录立场与学生误概念，不判定、不重写。仅用于对照。',
}
const mismatch = computed(() => {
  const r = rec(form.tutor_model_id)?.recommendation
  return r && r === 'full' && form.guard_level !== 'full'
})

async function save() {
  saving.value = true
  try {
    const params: Record<string, unknown> = {}
    if (form.temperature !== '' && form.temperature !== null) params.temperature = Number(form.temperature)
    await api.put(`/courses/${cid.value}/config`, { tutor_model_id: form.tutor_model_id, reviewer_model_id: form.reviewer_model_id,
      guard_level: form.guard_level, tutor_params: params, note: form.note || null })
    toastOk('已保存为新版本，只影响之后新建的会话')
    await load()
  } catch (e) { toastError(e instanceof ApiError ? e : e) } finally { saving.value = false }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div><h1>课程设置</h1><p>每次保存生成一个新版本；已开始的会话继续使用开始时的版本。</p></div>
      <span v-if="cur" class="num muted">当前版本 v{{ cur.version }}</span>
      <button class="btn btn-ghost btn-sm" type="button" :aria-expanded="newCourse.open" @click="newCourse.open = !newCourse.open">新建课程…</button>
    </div>
    <form v-if="newCourse.open" class="surface panel row new-course rise" @submit.prevent="createCourse">
      <label class="field grow"><span>课程名</span><input v-model="newCourse.name" class="input" maxlength="60" required placeholder="如：数据结构（2027 春）" /></label>
      <button class="btn btn-primary" type="submit" :disabled="newCourse.busy || !newCourse.name.trim()">新建</button>
      <button class="btn btn-ghost" type="button" @click="newCourse.open = false">取消</button>
    </form>
    <div class="grid grid-2">
      <form class="surface panel form rise" @submit.prevent="save">
        <label class="field"><span>导师模型</span>
          <select v-model.number="form.tutor_model_id" class="select">
            <option v-for="m in usable" :key="m.id" :value="m.id">{{ m.name }}{{ m.last_ping_ok === false ? '（连接失败）' : '' }}</option>
          </select>
        </label>
        <div class="rec-line">
          <span class="dim">体检建议</span>
          <SemTag v-if="rec(form.tutor_model_id)?.recommendation" :kind="rec(form.tutor_model_id)!.recommendation!" />
          <span v-else class="dim">尚未体检</span>
          <RouterLink v-if="rec(form.tutor_model_id)" :to="`/teach/settings/checkups/${rec(form.tutor_model_id)!.id}`" class="small">查看报告</RouterLink>
        </div>
        <label class="field"><span>审稿模型</span>
          <select v-model.number="form.reviewer_model_id" class="select">
            <option v-for="m in usable" :key="m.id" :value="m.id">{{ m.name }}</option>
          </select>
        </label>
        <div class="field"><span>防护档位</span>
          <SegmentedControl v-model="form.guard_level" label="防护档位" :options="LEVELS" />
          <p class="muted small">{{ DESC[form.guard_level] }}</p>
          <p v-if="mismatch" class="warn small" role="note">该导师模型的体检建议为完整防护。</p>
        </div>
        <div class="grid grid-2">
          <label class="field"><span>导师温度（留空用模型默认）</span><input v-model="form.temperature" class="input num" type="number" step="0.1" min="0" max="2" /></label>
          <label class="field"><span>备注</span><input v-model="form.note" class="input" maxlength="200" placeholder="如：试用第二周" /></label>
        </div>
        <button class="btn btn-primary" type="submit" :disabled="saving || !form.tutor_model_id">{{ saving ? '保存中…' : '保存为新版本' }}</button>
      </form>
      <section class="surface panel rise" style="--i: 1">
        <div class="panel-head"><h2>版本历史</h2></div>
        <ol class="hist">
          <li v-for="(h, i) in hist" :key="h.id" class="rise" :style="stagger(i)">
            <span class="ver num">v{{ h.version }}</span>
            <div>
              <div><span class="num">{{ h.tutor_model }}</span> <span class="dim">/ 审稿</span> <span class="num">{{ h.reviewer_model }}</span> <SemTag :kind="h.guard_level" /></div>
              <div class="dim">{{ fmtTime(h.created_at) }}<template v-if="h.note"> · {{ h.note }}</template></div>
            </div>
          </li>
        </ol>
        <p v-if="!hist.length" class="empty">还没有配置。</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.form { display: grid; gap: 16px; align-content: start; }
.new-course { align-items: flex-end; margin-bottom: 16px; gap: 10px; }
.grow { flex: 1; min-width: 200px; }
.rec-line { display: flex; gap: 10px; align-items: center; margin-top: -8px; }
.small { font-size: var(--fs-footnote); margin: 0; }
.warn { color: var(--pressure); }
.hist { list-style: none; margin: 0; padding: 0; border-radius: var(--r-card); background: var(--surface-2); overflow: hidden; }
.hist li { display: flex; gap: 14px; align-items: flex-start; padding: 10px 14px; }
.hist li + li { border-top: 1px solid var(--divider); }
.ver { font-size: var(--fs-headline); font-weight: 700; color: var(--tint); min-width: 36px; }
</style>
