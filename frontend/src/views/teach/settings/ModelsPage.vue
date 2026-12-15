<script setup lang="ts">
import { ElDialog } from 'element-plus'
import 'element-plus/es/components/dialog/style/css'
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import SemTag from '@/components/SemTag.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import SettingsTabs from '@/components/teach/SettingsTabs.vue'
import { api, ApiError } from '@/api/client'
import type { ModelRow } from '@/api/types'
import { stagger } from '@/composables/useMotion'
import { confirmAction, fmtTime, toastError, toastOk } from '@/ui'
import { useAuth } from '@/stores/auth'

const router = useRouter()
const auth = useAuth()
const models = ref<ModelRow[]>([])
const loaded = ref(false)
const pinging = ref<number | null>(null)
const dialog = ref(false)
const err = ref('')
const form = reactive({ name: '', base_url: '', model_name: '', api_key_env: '', source: 'cloud' as 'cloud' | 'local', purpose: 'chat' as 'chat' | 'embedding', max_concurrency: 4, max_tokens: 4096 })
const ERR_KIND: Record<string, string> = { timeout: '超时', rate_limit: '限流', server: '服务端错误或不可达', client: '请求被拒绝（检查模型名与地址）', key_missing: '密钥环境变量不存在' }

async function load() { try { models.value = await api.get<ModelRow[]>('/models') } catch (e) { toastError(e) } finally { loaded.value = true } }
onMounted(load)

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
    await api.post('/models', { name: form.name, base_url: form.base_url, model_name: form.model_name, api_key_env: form.api_key_env || null,
      source: form.source, purpose: form.purpose, max_concurrency: form.max_concurrency, default_params: { max_tokens: form.max_tokens } })
    dialog.value = false
    toastOk('已登记')
    await load()
  } catch (e) {
    err.value = e instanceof ApiError ? (e.detail.fields ? `${e.message}（${(e.detail.fields as string[]).join('、')}）` : e.message) : '登记失败'
  }
}
const usedBy = (m: ModelRow, role: 'tutor' | 'reviewer') => (m.used_by || []).filter((u) => u.role === role)
</script>

<template>
  <div class="page">
    <SettingsTabs />
    <div class="page-head">
      <div>
        <h1>模型与体检</h1>
      </div>
      <ToolbarItems area="trailing">
        <RouterLink class="btn btn-ghost" to="/teach/settings/compare">对比体检</RouterLink>
        <button class="btn btn-primary" type="button" :disabled="!auth.isAdmin" :title="auth.isAdmin ? undefined : '由管理员登记'" @click="dialog = true"><Icon name="plus" :size="16" />登记模型…</button>
      </ToolbarItems>
    </div>

    <div class="cards">
      <article v-for="(m, i) in models" :key="m.id" class="card surface rise" :class="{ off: m.disabled }" :style="stagger(i)">
        <header class="c-head">
          <div>
            <h3 class="num">{{ m.name }}</h3>
            <div class="dim num">{{ m.model_name }} · {{ m.purpose === 'embedding' ? '向量模型' : '对话模型' }} · {{ m.source === 'local' ? '本地' : '云端' }} · 并发 {{ m.max_concurrency }}</div>
          </div>
          <span class="status" :class="m.last_ping_ok === null ? 'unk' : m.last_ping_ok ? 'ok' : 'bad'" :title="m.last_ping_at ? '最近测试 ' + fmtTime(m.last_ping_at) : '未测试'">
            <i />{{ m.last_ping_ok === null ? '未测试' : m.last_ping_ok ? '连接正常' : '连接失败' }}
          </span>
        </header>
        <dl>
          <dt>地址</dt><dd class="num url">{{ m.base_url }}</dd>
          <dt>密钥变量</dt><dd class="num">{{ m.api_key_env || '（无需密钥）' }}</dd>
          <template v-if="m.purpose !== 'embedding'"><dt>使用中</dt>
          <dd>
            <template v-if="usedBy(m, 'tutor').length || usedBy(m, 'reviewer').length">
              <span v-if="usedBy(m, 'tutor').length">导师：<template v-for="(u, k) in usedBy(m, 'tutor')" :key="u.course_id"><template v-if="k">、</template><RouterLink :to="`/teach/courses/${u.course_id}#tutor`">{{ u.name }}</RouterLink></template></span>
              <span v-if="usedBy(m, 'tutor').length && usedBy(m, 'reviewer').length">；</span>
              <span v-if="usedBy(m, 'reviewer').length">审稿：<template v-for="(u, k) in usedBy(m, 'reviewer')" :key="u.course_id"><template v-if="k">、</template><RouterLink :to="`/teach/courses/${u.course_id}#tutor`">{{ u.name }}</RouterLink></template></span>
            </template>
            <span v-else class="dim">没有课程在用</span>
          </dd></template>
          <template v-if="m.purpose !== 'embedding'"><dt>体检建议</dt>
          <dd>
            <template v-if="m.latest_checkup">
              <SemTag :kind="m.latest_checkup.recommendation || 'queued'" />
              <RouterLink :to="`/teach/settings/checkups/${m.latest_checkup.id}`" class="small">体检报告 →</RouterLink>
            </template>
            <span v-else class="dim">尚未体检</span>
          </dd></template>
        </dl>
        <p v-if="m.latest_checkup?.reason" class="reason muted">{{ m.latest_checkup.reason }}</p>
        <footer v-if="auth.isAdmin || m.purpose !== 'embedding'" class="row">
          <button v-if="auth.isAdmin" class="btn btn-ghost btn-sm" type="button" :disabled="pinging === m.id" @click="ping(m)">{{ pinging === m.id ? '测试中…' : '测试连接' }}</button>
          <button v-if="m.purpose !== 'embedding'" class="btn btn-ghost btn-sm" type="button" :disabled="m.disabled" @click="checkup(m)">发起体检</button>
          <span class="spacer" />
          <button v-if="auth.isAdmin" class="btn btn-plain btn-sm" :class="{ 'btn-danger': !m.disabled }" type="button" @click="toggle(m)">{{ m.disabled ? '启用' : '停用' }}</button>
        </footer>
      </article>
      <div v-if="!loaded" class="skel-rows" aria-hidden="true"><span v-for="i in 3" :key="i" class="skel" style="height: 96px; border-radius: var(--r-panel)" /></div>
      <p v-else-if="!models.length" class="empty surface panel">还没有模型</p>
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
          <label class="field"><span>max_tokens</span><input v-model.number="form.max_tokens" class="input num" type="number" min="256" max="32768" /></label>
        </div>
        <p v-if="err" class="err" role="alert">{{ err }}</p>
        <div class="row end"><button class="btn btn-ghost" type="button" @click="dialog = false">取消</button><button class="btn btn-primary" type="submit">登记</button></div>
      </form>
    </ElDialog>
  </div>
</template>

<style scoped>
.cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); gap: 16px; }
/* 并排的卡片等高时，多出的高度留在操作行上方，字段行从顶部对齐（R2-08） */
.card { padding: 18px 20px; display: flex; flex-direction: column; gap: 12px; }
.card.off { opacity: 0.55; }
.c-head { display: flex; justify-content: space-between; gap: 10px; align-items: flex-start; }
.c-head h3 { font-size: var(--fs-title-3); }
.status { display: inline-flex; gap: 6px; align-items: center; font-size: var(--fs-footnote); font-weight: 600; white-space: nowrap; }
.status i { width: 8px; height: 8px; border-radius: 50%; background: var(--text-dim); }
.status.ok { color: var(--fix); } .status.ok i { background: var(--fix); }
.status.bad { color: var(--drift-soft); } .status.bad i { background: var(--drift); }
.status.unk { color: var(--text-muted); }
dl { display: grid; grid-template-columns: 76px 1fr; gap: 6px 12px; margin: 0; font-size: var(--fs-subhead); }
dt { color: var(--text-muted); } dd { margin: 0; display: flex; gap: 10px; align-items: center; min-width: 0; }
.url { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: block; }
.reason { font-size: var(--fs-footnote); margin: 0; line-height: 1.6; }
.small { font-size: var(--fs-footnote); }
footer { margin-top: auto; padding-top: 12px; border-top: 1px solid var(--divider); }
.form { display: grid; gap: 14px; }
.err { color: var(--drift-soft); margin: 0; font-size: var(--fs-subhead); }
.end { justify-content: flex-end; }
</style>
