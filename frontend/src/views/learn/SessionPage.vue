<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import CodeEditor from '@/components/CodeEditor.vue'
import Icon from '@/components/Icon.vue'
import SegmentedControl from '@/components/SegmentedControl.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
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
const taskOptions = computed(() => (unit.value?.tasks || []).map((t, i) => ({ value: i, label: `${i + 1}  ${t.title}` })))
const busy = computed(() => !!ss.pending || sending.value)
// 打开页面时已有的回复不再播放进入动效，只有新到的回复从模糊中显现
const initialIds = ref<Set<number> | null>(null)

onMounted(async () => {
  try {
    await ss.open(sid.value)
    initialIds.value = new Set((ss.view?.turns || []).map((t) => t.turn_id))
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
watch(taskIdx, (i, o) => { if (i !== o) pickTask(i) })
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
        <span class="eyebrow">单元 {{ ss.view?.unit_id }}</span>
        <h1>{{ ss.view?.unit_title }}</h1>
      </div>
      <ToolbarItems v-if="unit" area="center"><SegmentedControl v-model="taskIdx" label="练习任务" :options="taskOptions" /></ToolbarItems>
    </div>

    <div class="cols">
      <!-- 左：任务、编辑器与运行结果 -->
      <section class="left surface rise" style="--i: 1" aria-label="代码">
        <p v-if="task" class="prompt">{{ task.prompt }}</p>
        <div class="code-box">
          <CodeEditor v-model="code" height="100%" @run="runCode" @send="send(true)" />
        </div>
        <div class="row actions">
          <button class="btn btn-ghost" type="button" :disabled="running" @click="runCode"><span v-if="running" class="spinner" aria-hidden="true" /><Icon v-else name="play" :size="15" />{{ running ? '运行中…' : '运行' }} <kbd>Ctrl ↵</kbd></button>
          <span class="dim">在沙箱中运行，5 秒内、512 MB 内存</span>
        </div>
        <div v-if="run" class="out rise" aria-live="polite">
          <div class="out-head"><span :class="run.ok ? 'ok' : 'bad'">{{ run.ok ? '运行完成' : run.limited === 'timeout' ? '超时' : run.limited === 'memory' ? '内存超限' : run.limited === 'forbidden' ? '使用了不允许的操作' : '运行出错' }}</span><span class="dim num">{{ run.elapsed_ms }} ms</span></div>
          <pre v-if="run.stdout">{{ run.stdout }}</pre>
          <pre v-if="run.stderr" class="stderr">{{ run.stderr }}</pre>
          <p v-if="!run.stdout && !run.stderr" class="dim">（没有输出）</p>
        </div>
      </section>

      <!-- 右：对话 -->
      <section class="right surface rise" style="--i: 2" aria-label="对话">
        <div ref="scroller" class="msgs" aria-live="polite">
          <p v-if="ss.view && !ss.view.turns.length && !ss.pending" class="hello muted">可以先运行代码看看结果，再把你的想法和疑问告诉导师。</p>
          <template v-for="t in ss.view?.turns || []" :key="t.turn_id">
            <div class="msg me">
              <div class="bubble">{{ t.student_text }}<pre v-if="t.code" class="attached">{{ t.code }}</pre></div>
            </div>
            <div v-if="t.status === 'done'" class="msg tutor" :class="{ fresh: initialIds && !initialIds.has(t.turn_id) }">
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
                <button type="button" :class="{ on: t.feedback === 1 }" aria-label="有帮助" :aria-pressed="t.feedback === 1" @click="rate(t, 1)"><Icon name="thumb" :size="15" /></button>
                <button type="button" :class="{ on: t.feedback === -1 }" aria-label="没帮助" :aria-pressed="t.feedback === -1" @click="rate(t, -1)"><Icon name="thumb" :size="15" flip /></button>
              </div>
            </div>
            <div v-else-if="t.status === 'failed'" class="msg tutor"><div class="bubble failed">这一轮没有完成。</div></div>
          </template>
          <template v-if="ss.pending">
            <div v-if="!ss.view?.turns.some((t) => t.turn_id === ss.pending?.turn_id)" class="msg me sent">
              <div class="bubble">{{ ss.pending.text }}<pre v-if="ss.pending.code" class="attached">{{ ss.pending.code }}</pre></div>
            </div>
            <div class="msg tutor thinking"><ThinkingCard :stages="ss.pending.stages" :has-code="!!ss.pending.code" :attempt="ss.pending.attempt" /></div>
          </template>
          <div v-if="ss.error" class="msg tutor rise">
            <div class="bubble failed" role="alert">
              <p>{{ ss.error.message || '这一轮没有完成。' }}</p>
              <button v-if="ss.error.retryable" class="btn btn-ghost btn-sm" type="button" @click="retry">重发</button>
            </div>
          </div>
        </div>
        <form class="composer" @submit.prevent="send()">
          <div class="field-wrap">
            <textarea v-model="text" :disabled="busy" rows="2" maxlength="4000" placeholder="说说你的想法或疑问" aria-label="消息" @keydown="onKey" />
            <button class="send" type="submit" :disabled="busy || !text.trim()" aria-label="发送" :title="busy ? '导师正在回复' : '发送（Ctrl+Enter）'">
              <span v-if="busy" class="spinner" aria-hidden="true" /><Icon v-else name="arrow-up" :size="18" />
            </button>
          </div>
          <div class="row">
            <label class="switch-row"><input v-model="attach" class="switch" type="checkbox" role="switch" /> 附上编辑器里的代码</label>
            <span class="spacer" />
            <span class="dim">Ctrl+Enter 发送</span>
          </div>
        </form>
      </section>
    </div>
  </div>
</template>

<style scoped>
.sess { max-width: 1560px; }
.top { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin: 0 0 16px; }
.top h1 { font-size: var(--fs-title-2); }
.cols { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 16px; height: calc(100dvh - 176px); min-height: 560px; }
.left, .right { display: flex; flex-direction: column; padding: 16px; min-height: 0; }
.prompt { margin: 0 0 12px; color: var(--text-2); font-size: var(--fs-callout); }
.code-box { flex: 1; min-height: 240px; border-radius: var(--r-card); overflow: hidden; background: var(--code-bg); box-shadow: inset 0 0 0 0.5px var(--border); }
.actions { margin: 12px 0 0; }
.actions .btn { gap: 8px; }
.out { margin-top: 12px; padding: 10px 14px; max-height: 32%; overflow: auto; border-radius: var(--r-card); background: var(--surface-2); }
.out-head { display: flex; justify-content: space-between; font-size: var(--fs-subhead); font-weight: 600; margin-bottom: 4px; }
.ok { color: var(--fix); } .bad { color: var(--drift-soft); }
pre { margin: 6px 0 0; white-space: pre-wrap; word-break: break-word; font-family: var(--font-mono); font-size: var(--fs-code); line-height: 1.6; }
.stderr { color: var(--drift-soft); }
.msgs { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 10px; padding: 14px 2px 12px; scroll-behavior: smooth; mask-image: linear-gradient(to bottom, transparent 0, #000 18px); -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 18px); }
.hello { text-align: center; margin: auto 0; font-size: var(--fs-subhead); }
.msg { display: flex; flex-direction: column; }
.msg.me { align-items: flex-end; }
.msg.tutor { align-items: flex-start; }
.bubble { max-width: 86%; padding: 9px 14px; border-radius: 18px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; font-size: var(--fs-body); }
.me .bubble { background: linear-gradient(180deg, color-mix(in srgb, var(--bubble-me) 90%, #fff), var(--bubble-me)); color: var(--on-bubble-me); border-bottom-right-radius: 6px; }
/* 发出的消息从输入框方向弹上来；新到的回复从模糊中显现；“正在准备”卡片稍晚一点淡入 */
.msg.sent { transform-origin: bottom right; animation: send-in 0.5s var(--spring) backwards; }
.msg.fresh { transform-origin: top left; animation: materialize 0.6s var(--ease-out) backwards; }
.msg.thinking { animation: rise 0.45s var(--ease-out) 0.18s backwards; }
@keyframes send-in { from { opacity: 0; transform: translateY(24px) scale(0.6); } 40% { opacity: 1; } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .msg.sent { animation: fade 0.2s var(--ease) backwards; } }
.tutor .bubble { background: var(--bubble-tutor); color: var(--text); border-bottom-left-radius: 6px; white-space: normal; }
.tutor .bubble p { margin: 0 0 8px; white-space: pre-wrap; } .tutor .bubble p:last-child { margin-bottom: 0; }
.bubble.failed { display: grid; gap: 8px; justify-items: start; color: var(--drift-soft); }
.attached { background: rgba(0, 0, 0, 0.18); color: inherit; border-radius: 10px; padding: 8px 10px; margin-top: 8px; font-size: var(--fs-footnote); max-height: 180px; overflow: auto; }
.code { background: var(--code-bg); border-radius: 10px; padding: 10px 12px; margin: 4px 0 8px; }
.fix { margin: 2px 0 10px; padding: 6px 10px; border-left: 3px solid var(--drift); background: color-mix(in srgb, var(--drift) 9%, transparent); border-radius: 0 8px 8px 0; display: flex; gap: 10px; align-items: baseline; }
.fix-tag { font-size: var(--fs-footnote); color: var(--drift-soft); font-weight: 700; white-space: nowrap; }
.fix del { color: var(--text-muted); text-decoration-color: var(--drift); }
.runs { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--divider); }
.fb { display: flex; gap: 8px; margin: 2px 0 0 4px; }
.fb button { width: 32px; height: 32px; display: grid; place-items: center; border-radius: 8px; border: none; background: transparent; color: var(--text-dim); cursor: pointer; }
.fb button:hover { color: var(--text-2); background: var(--fill); }
.fb button.on { color: var(--tint); }
.fb button.on .ico { animation: bounce 0.45s var(--spring); }
.fb button:active { transform: scale(0.9); }
.composer { display: grid; gap: 6px; padding-top: 12px; border-top: 1px solid var(--divider); }
.field-wrap { position: relative; display: flex; align-items: flex-end; border-radius: 20px; background: var(--surface); box-shadow: inset 0 0 0 1px var(--border-strong); transition: box-shadow 0.15s; }
.field-wrap:focus-within { box-shadow: inset 0 0 0 1px var(--tint), 0 0 0 3px color-mix(in srgb, var(--tint) 20%, transparent); }
.field-wrap textarea { flex: 1; resize: none; border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-body); line-height: 1.5; padding: 10px 6px 10px 16px; min-height: 44px; max-height: 180px; field-sizing: content; }
.field-wrap textarea:focus { outline: none; }
.field-wrap textarea::placeholder { color: var(--text-dim); }
.send { flex-shrink: 0; width: 32px; height: 32px; margin: 0 6px 6px 0; border-radius: 50%; border: none; display: grid; place-items: center; background: var(--tint); color: var(--on-tint); cursor: pointer; transition: background 0.2s, color 0.2s, transform 0.45s var(--spring); }
.send:not(:disabled) { animation: pop 0.35s var(--spring); }
.send:disabled { background: var(--fill-strong); color: var(--text-dim); cursor: default; }
.send:not(:disabled):active { transform: scale(0.86); transition-duration: 0.08s; }
@media (pointer: coarse) { .send { width: 36px; height: 36px; } }
@media (max-width: 1100px) { .cols { grid-template-columns: 1fr; height: auto; } .left { height: 520px; } .right { height: 640px; } }
</style>
