<script setup lang="ts">
// 设置 › 模型与体检（DOC-07 5.20 第 5.5 节；第 12 轮 U12-03）：每个模型一张卡片。卡片只写连接状态、用在哪些课程（一行计数，点开看列表）
// 和体检建议（一枚胶囊 + “体检报告 →”）；建议的数字依据放在体检报告页。接口地址与密钥变量收在卡片的“···”里。
import { ElDialog } from 'element-plus'
import 'element-plus/es/components/dialog/style/css'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import PageBand from '@/components/PageBand.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SemTag from '@/components/SemTag.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import UsageCount from '@/components/teach/UsageCount.vue'
import PopOver from '@/components/PopOver.vue'
import { api, ApiError } from '@/api/client'
import type { ModelRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'
import { useAuth } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuth()
const models = ref<ModelRow[]>([])
const loaded = ref(false)
const pinging = ref<number | null>(null)
const dialog = ref(false)
const err = ref('')
const form = reactive({ name: '', base_url: '', model_name: '', api_key_env: '', source: 'cloud' as 'cloud' | 'local', purpose: 'chat' as 'chat' | 'embedding', max_concurrency: 16, max_tokens: 4096 })
// 最大并发的默认值（R16-10）：云端模型 16，一个班 20 人同时提问时基本不排队（压测：4 时每轮中位 45 秒，16 时 10 秒）；本地模型 2
watch(() => form.source, (v) => { form.max_concurrency = v === 'local' ? 2 : 16 })
const ERR_KIND: Record<string, string> = { timeout: '超时', rate_limit: '限流', server: '服务端错误或不可达', client: '请求被拒绝（检查模型名与地址）', key_missing: '密钥环境变量不存在' }

async function load() { try { models.value = await api.get<ModelRow[]>('/models') } catch (e) { toastError(e) } finally { loaded.value = true } }
onMounted(() => {
  load()
  // 从“开始使用”点进来时直接打开登记表单（R16-17）
  if (route.query.new !== undefined && auth.isAdmin) { dialog.value = true; router.replace({ query: {} }) }
})
// 至少两个模型有完成的体检才能对比（R16-17）
const canCompare = computed(() => models.value.filter((m) => m.latest_checkup).length >= 2)

async function ping(m: ModelRow) {
  pinging.value = m.id
  try {
    const r = await api.post<{ ok: boolean; latency_ms: number | null; error_kind: string | null }>(`/models/${m.id}/ping`)
    r.ok ? toastOk(`${m.name} 连接正常，${r.latency_ms} ms`) : toastError(new ApiError(0, { code: 'X', message: `${m.name} 连接失败：${ERR_KIND[r.error_kind || ''] || r.error_kind}` }))
    await load()
  } catch (e) { toastError(e) } finally { pinging.value = null }
}
async function checkup(m: ModelRow) {
  if (!(await confirmAction(`${m.name} 的体检会在后台运行一段时间。`, '发起体检？', '发起体检'))) return
  try {
    const r = await api.post<{ checkup_id: number }>(`/models/${m.id}/checkups`)
    router.push(`/teach/settings/checkups/${r.checkup_id}`)
  } catch (e) {
    if (e instanceof ApiError && e.code === 'E_TASK_EXISTS') router.push(`/teach/settings/checkups/${e.detail.checkup_id}`)
    else toastError(e)
  }
}
async function toggle(m: ModelRow) {
  if (!m.disabled && !(await confirmAction('正在使用它的课程将无法开始新对话。', `停用 ${m.name}？`, '停用'))) return
  try { await api.patch(`/models/${m.id}`, { disabled: !m.disabled }); await load() } catch (e) { toastError(e) }
}
async function create() {
  err.value = ''
  try {
    const m = await api.post<ModelRow>('/models', { name: form.name, base_url: form.base_url, model_name: form.model_name, api_key_env: form.api_key_env || null,
      source: form.source, purpose: form.purpose, max_concurrency: form.max_concurrency, default_params: { max_tokens: form.max_tokens } })
    dialog.value = false
    await load()
    if (m?.id) await ping(m)                 // 登记后马上测一次连接（R16-17）
  } catch (e) {
    err.value = e instanceof ApiError ? (e.detail.fields ? `${e.message}（${(e.detail.fields as string[]).join('、')}）` : e.message) : '登记失败'
  }
}
const usedBy = (m: ModelRow, role: 'tutor' | 'reviewer') => (m.used_by || []).filter((u) => u.role === role).map((u) => ({ id: u.course_id, name: u.name }))
const usage = (m: ModelRow) => [{ label: '导师', items: usedBy(m, 'tutor') }, { label: '审稿', items: usedBy(m, 'reviewer') }]
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <PageBand light>
      <template #title><h1>模型与体检</h1></template>
      <template #sub>{{ loaded && models.length ? `${models.length} 个模型 · ${models.filter((m) => m.last_ping_ok).length} 个连接正常` : '\u00a0' }}</template>
    </PageBand>
    <div>
      <ToolbarItems area="trailing">
        <RouterLink v-if="canCompare" class="btn btn-ghost" to="/teach/settings/compare">对比体检</RouterLink>
        <button class="btn btn-primary" type="button" :disabled="!auth.isAdmin" :title="auth.isAdmin ? undefined : '由管理员登记'" @click="dialog = true"><Icon name="plus" :size="16" />登记模型…</button>
      </ToolbarItems>
    </div>

    <div class="cards" :class="{ one: models.length === 1 }">
      <article v-for="(m, i) in models" :key="m.id" class="card surface rise" :class="[{ off: m.disabled }, 'sem-ink']" :style="stagger(i)" data-test="model-card">
        <header class="c-head">
          <span class="sem-ic m-ic" aria-hidden="true"><Icon name="cpu" :size="16" /></span>
          <div class="c-id">
            <h3 class="num">{{ m.name }}</h3>
            <div class="dim num">{{ m.purpose === 'embedding' ? '向量模型' : '对话模型' }} · {{ m.source === 'local' ? '本地' : '云端' }}<template v-if="m.disabled"> · 已停用</template></div>
          </div>
          <span class="status" :class="m.last_ping_ok === null ? 'unk' : m.last_ping_ok ? 'ok' : 'bad'" :title="m.last_ping_at ? '最近测试 ' + fmtTime(m.last_ping_at) : '未测试'">
            <i />{{ m.last_ping_ok === null ? '未测试' : m.last_ping_ok ? '连接正常' : '连接失败' }}
          </span>
        </header>
        <dl v-if="m.purpose !== 'embedding'">
          <dt>用在</dt>
          <dd><UsageCount :parts="usage(m)" :total="m.courses_total" :to="(id) => `/teach/courses/${id}#tutor`" :label="`${m.name} 用在`" empty="还没有课程" /></dd>
          <dt>体检</dt>
          <dd>
            <template v-if="m.latest_checkup">
              <SemTag :kind="m.latest_checkup.recommendation || 'queued'" />
              <RouterLink :to="`/teach/settings/checkups/${m.latest_checkup.id}`" class="small">体检报告 →</RouterLink>
            </template>
            <span v-else class="pill muted">尚未体检</span>
          </dd>
        </dl>
        <footer class="row">
          <button v-if="m.purpose !== 'embedding'" class="btn btn-ghost btn-sm" type="button" :disabled="m.disabled" @click="checkup(m)">发起体检</button>
          <span class="spacer" />
          <PopOver :label="`${m.name} 详情`" menu align="end" :width="300">
            <template #trigger="{ attrs }">
              <button class="icon-round" type="button" :aria-label="`${m.name} 详情`" data-test="model-more" v-bind="attrs"><Icon name="more" :size="18" /></button>
            </template>
            <template #default="{ close }">
              <div class="info">
                <div><span>接口</span><b class="num">{{ m.base_url }}</b></div>
                <div><span>模型名</span><b class="num">{{ m.model_name }}</b></div>
                <div><span>密钥变量</span><b class="num">{{ m.api_key_env || '无需密钥' }}</b></div>
                <div><span>并发</span><b class="num">{{ m.max_concurrency }}</b></div>
              </div>
              <template v-if="auth.isAdmin">
                <div class="pop-sep" role="separator" />
                <button class="pop-mi" role="menuitem" type="button" :disabled="pinging === m.id" @click="close(); ping(m)"><Icon name="bolt" :size="15" />{{ pinging === m.id ? '测试中…' : '测试连接' }}</button>
                <button class="pop-mi" :class="{ danger: !m.disabled }" role="menuitem" type="button" @click="close(); toggle(m)"><Icon :name="m.disabled ? 'restore' : 'stop'" :size="15" />{{ m.disabled ? '启用' : '停用…' }}</button>
              </template>
            </template>
          </PopOver>
        </footer>
      </article>
      <div v-if="!loaded" class="skel-rows" aria-hidden="true"><span v-for="i in 3" :key="i" class="skel" style="height: 96px; border-radius: var(--r-panel)" /></div>
      <section v-else-if="!models.length" class="surface panel all" data-test="models-empty">
        <EmptyState icon="cpu" title="还没有模型">
          <button class="btn btn-primary" type="button" :disabled="!auth.isAdmin" :title="auth.isAdmin ? undefined : '由管理员登记'" @click="dialog = true"><Icon name="plus" :size="16" />登记模型…</button>
        </EmptyState>
      </section>
    </div>

    <ElDialog v-model="dialog" title="登记模型" width="520px" align-center>
      <form class="form" @submit.prevent="create">
        <label class="field"><span>名称</span><input v-model="form.name" class="input" required maxlength="60" placeholder="如 qwen-plus" /></label>
        <label class="field"><span>接口地址</span><input v-model="form.base_url" class="input num" required placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1" /></label>
        <label class="field"><span>模型名</span><input v-model="form.model_name" class="input num" required placeholder="qwen-plus" /></label>
        <label class="field"><span>密钥变量</span><input v-model="form.api_key_env" class="input num" placeholder="DASHSCOPE_API_KEY" pattern="[A-Za-z_][A-Za-z0-9_]*" /></label>
        <div class="field"><span>用途</span>
          <SegmentedControl v-model="form.purpose" label="用途" :options="[{ value: 'chat', label: '对话模型' }, { value: 'embedding', label: '向量模型' }]" />
        </div>
        <div class="grid grid-3">
          <label class="field"><span>来源</span><select v-model="form.source" class="select"><option value="cloud">云端</option><option value="local">本地</option></select></label>
          <label class="field"><span>最大并发</span><input v-model.number="form.max_concurrency" class="input num" type="number" min="1" max="64" /></label>
          <label class="field"><span>单次最长输出</span><input v-model.number="form.max_tokens" class="input num" type="number" min="256" max="32768" /></label>
        </div>
        <p v-if="err" class="err" role="alert">{{ err }}</p>
        <div class="row end"><button class="btn btn-ghost" type="button" @click="dialog = false">取消</button><button class="btn btn-primary" type="submit">登记</button></div>
      </form>
    </ElDialog>
  </div>
</template>

<style scoped>
.all { grid-column: 1 / -1; }
/* 卡片铺满一行（auto-fit），不在右侧留空；只有一个模型时不拉到整行宽 */
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); gap: 16px; }
.cards.one { max-width: 560px; }
.card { padding: 0 20px 14px; display: flex; flex-direction: column; gap: 14px; overflow: hidden; }
/* 卡片头：语义色底（对话模型青、向量模型墨蓝，第 13 轮 U13-05） */
.c-head { margin: 0 -20px; padding: 16px 20px 14px; border-bottom: 1px solid var(--divider); }
.c-head h3 { color: var(--text); }
.m-ic { width: 36px; height: 36px; border-radius: 11px; }
.c-id { flex: 1; min-width: 0; }
.card.off { opacity: 0.6; }
.c-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.c-id { min-width: 0; }
.c-head h3 { font-size: var(--fs-title-3); overflow-wrap: anywhere; }
.status { display: inline-flex; gap: 6px; align-items: center; font-size: var(--fs-footnote); font-weight: 600; white-space: nowrap; color: var(--text-2); }
.status i { width: 8px; height: 8px; border-radius: 50%; background: var(--text-dim); }
.status.ok { color: var(--ink-text); } .status.ok i { background: var(--ink); box-shadow: 0 0 0 3px color-mix(in srgb, var(--ink) 22%, transparent); }
.status.bad { color: var(--ochre-text); } .status.bad i { background: var(--ochre); }
.status.unk { color: var(--text-muted); }
dl { display: grid; grid-template-columns: 56px minmax(0, 1fr); gap: 8px 12px; margin: 0; font-size: var(--fs-subhead); align-items: center; }
dt { color: var(--text-muted); } dd { margin: 0; display: flex; gap: 10px; align-items: center; min-width: 0; }
.small { font-size: var(--fs-footnote); }
footer { margin-top: auto; padding-top: 12px; border-top: 1px solid var(--divider); }
.info { display: grid; gap: 6px; padding: 8px 12px 6px; font-size: var(--fs-footnote); }
.info div { display: grid; grid-template-columns: 64px minmax(0, 1fr); gap: 8px; }
.info span { color: var(--text-muted); }
.info b { font-weight: 500; overflow-wrap: anywhere; }
.form { display: grid; gap: 14px; }
.err { color: var(--drift-soft); margin: 0; font-size: var(--fs-subhead); }
.end { justify-content: flex-end; }
</style>
