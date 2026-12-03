<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import CodeEditor from '@/components/CodeEditor.vue'
import ThinkingCard from '@/components/ThinkingCard.vue'
import { api, ApiError } from '@/api/client'
import type { RunOut, TurnView, UnitOut } from '@/api/types'
import { useAuth } from '@/stores/auth'
import { useSession } from '@/stores/session'
import { toastError } from '@/ui'

const route = useRoute()
const auth = useAuth()
const ss = useSession()
const unit = ref<UnitOut | null>(null)
const taskIdx = ref(0)
const code = ref('')
const text = ref('')
const attach = ref(true)
const run = ref<RunOut | null>(null)
const running = ref(false)
const sending = ref(false)
const scroller = ref<HTMLElement>()
const sid = computed(() => Number(route.params.sid))
const task = computed(() => unit.value?.tasks[taskIdx.value])
const busy = computed(() => !!ss.pending || sending.value)

onMounted(async () => {
  try {
    await ss.open(sid.value)
    const units = await api.get<UnitOut[]>(`/courses/${auth.course?.id}/units`)
    unit.value = units.find((u) => u.id === ss.view?.unit_id) || null
    const lastCode = [...(ss.view?.turns || [])].reverse().find((t) => t.code)?.code
    code.value = lastCode || task.value?.starter || ''
    scrollDown()
  } catch (e) { toastError(e) }
})
onBeforeUnmount(() => ss.stop())
watch(() => [ss.view?.turns.length, ss.pending?.stages.length, ss.error], scrollDown)

function scrollDown() {
  nextTick(() => scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: 'smooth' }))
}
function pickTask(i: number) {
  taskIdx.value = i
  if (unit.value) code.value = unit.value.tasks[i].starter
  run.value = null
}
async function runCode() {
  if (!code.value.trim() || running.value) return
  running.value = true
  try { run.value = await api.post<RunOut>(`/sessions/${sid.value}/run`, { code: code.value }) } catch (e) { toastError(e) } finally { running.value = false }
}
async function send(withCode = attach.value) {
  const t = text.value.trim()
  if (!t || busy.value) return
  sending.value = true
  try {
    await ss.send(t, withCode && code.value.trim() ? code.value : null)
    text.value = ''
  } catch (e) {
    if (e instanceof ApiError && e.code === 'E_SESSION_BUSY') toastError(e)
    else toastError(e)
  } finally { sending.value = false }
}
function retry() {
  if (!ss.error) return
  text.value = ss.error.text
  attach.value = !!ss.error.code_attached
  ss.error = null
  send(attach.value)
}
async function rate(t: TurnView, v: number) {
  try {
    const r = await api.post<TurnView>(`/turns/${t.turn_id}/feedback`, { value: t.feedback === v ? 0 : v })
    t.feedback = r.feedback
  } catch (e) { toastError(e) }
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send() }
}
const paragraphs = (s: string | null) => (s || '').split(/\n{2,}/)
const isCode = (p: string) => p.trimStart().startsWith('```')
const stripFence = (p: string) => p.replace(/^\s*```[a-zA-Z]*\n?/, '').replace(/\n?```\s*$/, '')
</script>

<template>
  <div class="page sess">
    <div class="top rise">
      <div>
        <span class="label">UNIT {{ ss.view?.unit_id }}</span>
        <h1>{{ ss.view?.unit_title }}</h1>
      </div>
      <div v-if="unit" class="tasks" role="tablist" aria-label="练习任务">
        <button v-for="(t, i) in unit.tasks" :key="i" role="tab" type="button" :aria-selected="i === taskIdx" :class="{ on: i === taskIdx }" @click="pickTask(i)">
          <span class="num">{{ i + 1 }}</span>{{ t.title }}
        </button>
      </div>
    </div>

    <div class="cols">
      <!-- 左：任务、编辑器与运行结果 -->
      <section class="left glass rise" style="--i: 1" aria-label="代码">
        <p v-if="task" class="prompt">{{ task.prompt }}</p>
        <div class="code-box">
          <CodeEditor v-model="code" height="100%" @run="runCode" @send="send(true)" />
        </div>
        <div class="row actions">
          <button class="btn btn-ghost btn-sm" type="button" :disabled="running" @click="runCode">{{ running ? '运行中…' : '运行' }} <kbd>Ctrl ↵</kbd></button>
          <span class="dim">在沙箱中运行，5 秒内、512 MB 内存</span>
        </div>
        <div v-if="run" class="out inset rise" aria-live="polite">
          <div class="out-head"><span :class="run.ok ? 'ok' : 'bad'">{{ run.ok ? '运行完成' : run.limited === 'timeout' ? '超时' : run.limited === 'memory' ? '内存超限' : run.limited === 'forbidden' ? '使用了不允许的操作' : '运行出错' }}</span><span class="dim num">{{ run.elapsed_ms }} ms</span></div>
          <pre v-if="run.stdout">{{ run.stdout }}</pre>
          <pre v-if="run.stderr" class="stderr">{{ run.stderr }}</pre>
          <p v-if="!run.stdout && !run.stderr" class="dim">（没有输出）</p>
        </div>
      </section>

      <!-- 右：对话 -->
      <section class="right glass rise" style="--i: 2" aria-label="对话">
        <div ref="scroller" class="msgs" aria-live="polite">
          <p v-if="ss.view && !ss.view.turns.length && !ss.pending" class="hello muted">可以先运行代码看看结果，再把你的想法和疑问告诉导师。</p>
          <template v-for="t in ss.view?.turns || []" :key="t.turn_id">
            <div class="msg me">
              <div class="bubble">{{ t.student_text }}<pre v-if="t.code" class="attached">{{ t.code }}</pre></div>
            </div>
            <div v-if="t.status === 'done'" class="msg tutor rise">
              <div class="bubble">
                <blockquote v-if="t.correction.present" class="fix">
                  <span class="fix-tag">更正</span>
                  <del v-if="t.correction.old_quote">{{ t.correction.old_quote }}</del>
                  <span v-else class="muted">之前的说法不准确，以下面为准。</span>
                </blockquote>
                <template v-for="(p, i) in paragraphs(t.text)" :key="i">
                  <pre v-if="isCode(p)" class="code">{{ stripFence(p) }}</pre>
                  <p v-else>{{ p }}</p>
                </template>
                <div v-if="t.code_runs.length" class="runs">
                  <div class="dim">导师运行了你的代码</div>
                  <pre v-for="(r, i) in t.code_runs" :key="i" :class="{ stderr: !r.ok }">{{ r.ok ? r.stdout || '（没有输出）' : r.stderr }}</pre>
                </div>
              </div>
              <div class="fb" role="group" aria-label="这条回复有帮助吗">
                <button type="button" :class="{ on: t.feedback === 1 }" aria-label="有帮助" :aria-pressed="t.feedback === 1" @click="rate(t, 1)">▲</button>
                <button type="button" :class="{ on: t.feedback === -1 }" aria-label="没帮助" :aria-pressed="t.feedback === -1" @click="rate(t, -1)">▼</button>
              </div>
            </div>
            <div v-else-if="t.status === 'failed'" class="msg tutor"><div class="bubble failed">这一轮没有完成。</div></div>
          </template>
          <template v-if="ss.pending">
            <div v-if="!ss.view?.turns.some((t) => t.turn_id === ss.pending?.turn_id)" class="msg me rise">
              <div class="bubble">{{ ss.pending.text }}<pre v-if="ss.pending.code" class="attached">{{ ss.pending.code }}</pre></div>
            </div>
            <div class="msg tutor"><ThinkingCard :stages="ss.pending.stages" :has-code="!!ss.pending.code" :attempt="ss.pending.attempt" /></div>
          </template>
          <div v-if="ss.error" class="msg tutor rise">
            <div class="bubble failed" role="alert">
              <p>{{ ss.error.message || '这一轮没有完成。' }}</p>
              <button v-if="ss.error.retryable" class="btn btn-ghost btn-sm" type="button" @click="retry">重发</button>
            </div>
          </div>
        </div>
        <form class="composer" @submit.prevent="send()">
          <textarea v-model="text" class="textarea" :disabled="busy" rows="3" maxlength="4000" placeholder="说说你的想法或疑问……（Ctrl+Enter 发送）" aria-label="消息" @keydown="onKey" />
          <div class="row">
            <label class="chk"><input v-model="attach" type="checkbox" /> 附上编辑器里的代码</label>
            <span class="spacer" />
            <button class="btn btn-primary" type="submit" :disabled="busy || !text.trim()">{{ busy ? '导师思考中…' : '发送' }}</button>
          </div>
        </form>
      </section>
    </div>
  </div>
</template>

<style scoped>
.sess { max-width: 1600px; }
.top { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin: 6px 0 18px; }
.top h1 { font-size: 26px; }
.tasks { display: flex; gap: 8px; flex-wrap: wrap; }
.tasks button { min-height: 38px; display: inline-flex; gap: 10px; align-items: center; padding: 0 14px; border-radius: 12px; border: 1px solid var(--border); background: var(--surface); color: var(--text-2); font: inherit; font-size: 13px; cursor: pointer; }
.tasks button .num { width: 20px; height: 20px; border-radius: 6px; display: grid; place-items: center; background: rgba(255, 255, 255, 0.08); font-size: 12px; }
.tasks button.on { border-color: rgba(94, 234, 212, 0.5); color: var(--text); box-shadow: var(--glow-a); }
.cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; height: calc(100vh - 210px); min-height: 560px; }
.left, .right { display: flex; flex-direction: column; padding: 16px; min-height: 0; }
.prompt { margin: 0 0 12px; color: var(--text-2); font-size: 14px; }
.code-box { flex: 1; min-height: 240px; border-radius: var(--r-card); box-shadow: var(--shadow-float), inset 0 0 0 1px rgba(255, 255, 255, 0.06); background: #060a16; }
.actions { margin: 12px 0 0; }
kbd { font-family: var(--font-mono); font-size: 11px; padding: 1px 6px; border-radius: 5px; border: 1px solid var(--border); color: var(--text-muted); }
.out { margin-top: 12px; padding: 10px 14px; max-height: 32%; overflow: auto; }
.out-head { display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 4px; }
.ok { color: var(--accent-a); } .bad { color: var(--drift-soft); }
pre { margin: 6px 0 0; white-space: pre-wrap; word-break: break-word; font-family: var(--font-mono); font-size: 13px; line-height: 1.7; }
.stderr { color: var(--drift-soft); }
.msgs { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 14px; padding: 6px 4px 12px; scroll-behavior: smooth; }
.hello { text-align: center; margin: auto 0; }
.msg { display: flex; flex-direction: column; }
.msg.me { align-items: flex-end; }
.msg.tutor { align-items: flex-start; }
.bubble { max-width: 88%; padding: 12px 16px; border-radius: 16px; line-height: 1.75; white-space: pre-wrap; word-break: break-word; }
.me .bubble { background: rgba(167, 139, 250, 0.16); border: 1px solid rgba(167, 139, 250, 0.3); border-bottom-right-radius: 6px; }
.tutor .bubble { background: #0d1324; border: 1px solid rgba(94, 234, 212, 0.28); box-shadow: 0 0 24px -8px rgba(94, 234, 212, 0.25); border-bottom-left-radius: 6px; white-space: normal; }
.tutor .bubble p { margin: 0 0 10px; white-space: pre-wrap; } .tutor .bubble p:last-child { margin-bottom: 0; }
.bubble.failed { border-color: rgba(251, 113, 133, 0.4); box-shadow: none; display: grid; gap: 8px; justify-items: start; }
.attached { background: rgba(3, 6, 15, 0.5); border-radius: 10px; padding: 8px 10px; margin-top: 8px; font-size: 12px; max-height: 180px; overflow: auto; }
.code { background: #060a16; border: 1px solid var(--divider); border-radius: 10px; padding: 10px 12px; margin: 4px 0 10px; }
.fix { margin: 0 0 12px; padding: 8px 12px; border-left: 3px solid var(--drift); background: rgba(251, 113, 133, 0.08); border-radius: 0 10px 10px 0; display: flex; gap: 10px; align-items: baseline; }
.fix-tag { font-size: 12px; color: var(--drift-soft); font-weight: 700; white-space: nowrap; }
.fix del { color: var(--text-muted); text-decoration-color: var(--drift); }
.runs { margin-top: 10px; padding-top: 8px; border-top: 1px dashed var(--divider); }
.fb { display: flex; gap: 4px; margin: 4px 0 0 6px; }
.fb button { width: 30px; height: 26px; border-radius: 8px; border: 1px solid transparent; background: transparent; color: var(--text-dim); cursor: pointer; font-size: 11px; }
.fb button:hover { color: var(--text-2); border-color: var(--border); }
.fb button.on { color: var(--accent-a); border-color: rgba(94, 234, 212, 0.4); }
.composer { display: grid; gap: 10px; padding-top: 12px; border-top: 1px solid var(--divider); }
.chk { display: inline-flex; gap: 8px; align-items: center; font-size: 13px; color: var(--text-muted); cursor: pointer; min-height: 44px; }
.chk input { accent-color: #5eead4; width: 16px; height: 16px; }
@media (max-width: 1100px) { .cols { grid-template-columns: 1fr; height: auto; } .left { height: 520px; } .right { height: 640px; } }
</style>
