<script setup lang="ts">
// 学生对话页（DOC-04 6.4、DOC-07 3.0 第 5 节）：中间是消息流与输入区，代码面板默认收起，
// 宽窗口（≥ 1100px）从右侧并排展开、可拖动分隔线；窄窗口从底部升起，不遮挡输入框。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import ThinkingCard from '@/components/ThinkingCard.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import CitePopover from '@/components/chat/CitePopover.vue'
import CodePanel from '@/components/chat/CodePanel.vue'
import ExerciseCard from '@/components/chat/ExerciseCard.vue'
import RichReply from '@/components/chat/RichReply.vue'
import { api } from '@/api/client'
import type { Suggestion, TurnView } from '@/api/types'
import { openCite } from '@/composables/useCitePopover'
import { isMac, pinnedTitle } from '@/composables/useShell'
import { useConversation } from '@/stores/conversation'
import { toastError } from '@/ui'
import type { Cite } from '@/utils/cite'

const route = useRoute()
const router = useRouter()
const cv = useConversation()
const text = ref('')
const attach = ref(false)
const attachTouched = ref(false)
const sending = ref(false)
const loading = ref(true)
const scroller = ref<HTMLElement>()
const box = ref<HTMLElement>()
const input = ref<HTMLTextAreaElement>()
const cid = computed(() => (route.params.cid ? Number(route.params.cid) : null))
const turns = computed(() => cv.view?.turns || [])
const empty = computed(() => !!cv.view && !turns.value.length && !cv.pending)
const busy = computed(() => cv.busy || sending.value)
const PANEL_KEY = isMac ? '⌘\\' : 'Ctrl+\\'
// 打开页面时已有的回复不再播放进入动效，只有新到的回复从模糊中显现
const initialIds = ref<Set<number>>(new Set())

const wideQ = window.matchMedia('(min-width: 1100px)')
const wide = ref(wideQ.matches)
const onWide = (e: MediaQueryListEvent) => { wide.value = e.matches }
const sheetH = ref(0.55)

async function load() {
  loading.value = true
  try {
    if (!cid.value) {
      const id = await cv.ensureNew()
      router.replace(`/learn/c/${id}`)
      return
    }
    await cv.open(cid.value)
    initialIds.value = new Set(turns.value.map((t) => t.turn_id))
    scrollDown(false)
    nextTick(() => input.value?.focus())
  } catch (e) { toastError(e) } finally { loading.value = false }
}
onMounted(() => {
  load()
  wideQ.addEventListener('change', onWide)
  window.addEventListener('keydown', onGlobalKey)
})
onBeforeUnmount(() => {
  cv.stop()
  pinnedTitle.value = ''
  wideQ.removeEventListener('change', onWide)
  window.removeEventListener('keydown', onGlobalKey)
})
watch(() => route.params.cid, (n, o) => { if (n !== o) load() })
watch(() => cv.title, (t) => { pinnedTitle.value = cv.view ? t : '' }, { immediate: true })
watch(() => [turns.value.length, cv.pending?.stages.length, cv.error], () => scrollDown())
// 出错时原消息回到输入框（DOC-04 6.4 第 6 条）
watch(() => cv.error, (e) => { if (e?.text && !text.value) text.value = e.text })
// “附上代码”：编辑器展开且有内容时默认打开；用户拨过开关后以用户为准
watch(() => [cv.panelOpen, !!cv.code.trim()], ([open, has]) => { if (!attachTouched.value) attach.value = !!(open && has) }, { immediate: true })

function scrollDown(smooth = true) {
  nextTick(() => scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: smooth ? 'smooth' : 'auto' }))
}
async function send(t = text.value, withCode = attach.value) {
  const msg = t.trim()
  if (!msg || busy.value) return
  sending.value = true
  try {
    await cv.send(msg, withCode && cv.code.trim() ? cv.code : null)
    if (t === text.value) text.value = ''
  } catch (e) { toastError(e) } finally { sending.value = false }
}
const pick = (s: Suggestion) => send(s.text, false)
function retry() {
  if (!cv.error) return
  const t = text.value || cv.error.text
  const withCode = !!cv.error.code_attached
  cv.error = null
  send(t, withCode)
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
function onGlobalKey(e: KeyboardEvent) {
  if (e.key === '\\' && (isMac ? e.metaKey : e.ctrlKey)) { e.preventDefault(); cv.openPanel() }
  else if (e.key === 'Escape' && cv.panelOpen && !e.defaultPrevented) cv.openPanel(false)
}
const suggestionIcon = (s: Suggestion) => (s.label.startsWith('再练') ? 'code' : s.label.startsWith('接着') ? 'arrow' : 'book')
const splitLabel = (s: Suggestion) => { const i = s.label.indexOf('：'); return i < 0 ? ['', s.label] : [s.label.slice(0, i), s.label.slice(i + 1)] }
const showRef = (c: Cite, e: Event) => openCite(c, e.currentTarget as HTMLElement, true)

// 宽窗口：拖动或用方向键调整代码面板宽度（32%–60%）
function dragStart(e: PointerEvent) {
  const el = box.value
  if (!el) return
  const r = el.getBoundingClientRect()
  const move = (ev: PointerEvent) => cv.setPanelWidth((r.right - ev.clientX) / r.width)
  const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); document.body.classList.remove('resizing') }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
  document.body.classList.add('resizing')
  e.preventDefault()
}
function dragKey(e: KeyboardEvent) {
  if (e.key === 'ArrowLeft') { cv.setPanelWidth(cv.panelWidth + 0.02); e.preventDefault() }
  if (e.key === 'ArrowRight') { cv.setPanelWidth(cv.panelWidth - 0.02); e.preventDefault() }
}
// 窄窗口：拖动顶部把手调整底部面板高度
function sheetStart(e: PointerEvent) {
  const el = box.value
  if (!el) return
  const r = el.getBoundingClientRect()
  const move = (ev: PointerEvent) => { sheetH.value = Math.min(0.8, Math.max(0.3, (r.bottom - ev.clientY) / r.height)) }
  const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up) }
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
  e.preventDefault()
}
const panelStyle = computed(() => (wide.value ? { width: `${cv.panelWidth * 100}%` } : { height: `${sheetH.value * 100}%` }))
</script>

<template>
  <div ref="box" class="chat" :class="{ wide, 'with-panel': cv.panelOpen }">
    <ToolbarItems area="trailing" keep>
      <button class="btn btn-ghost code-btn" :class="{ on: cv.panelOpen }" type="button" :aria-pressed="cv.panelOpen" aria-label="代码"
              :title="`${cv.panelOpen ? '收起' : '打开'}代码面板（${PANEL_KEY}）`" @click="cv.openPanel()">
        <Icon name="code" :size="16" /><span class="code-lbl">代码</span>
      </button>
    </ToolbarItems>

    <div class="stream">
      <div ref="scroller" class="msgs" aria-live="polite" aria-label="对话内容">
        <div class="inner">
          <div v-if="loading && !cv.view" class="skel-chat" aria-hidden="true">
            <span class="skel b1" /><span class="skel b2" /><span class="skel b3" />
          </div>

          <!-- 新对话：欢迎与开场建议（generative-ai.md › Inputs、Transparency） -->
          <div v-if="empty" class="hello">
            <span class="hello-mark" aria-hidden="true"><Icon name="sparkle" :size="26" /></span>
            <h1 class="hello-t">今天想学点什么？</h1>
            <p class="hello-p">我会依据老师的讲义来讲解，也可能出错；讲解里的编号可以点开看原文。写代码时点右上角的“代码”。</p>
            <div v-if="cv.suggestions.length" class="sugg" role="list" aria-label="开场建议">
              <button v-for="(s, i) in cv.suggestions" :key="s.label" class="pill" type="button" role="listitem"
                      :style="{ '--i': i }" :disabled="busy" @click="pick(s)">
                <Icon :name="suggestionIcon(s)" :size="15" />
                <span class="pill-k">{{ splitLabel(s)[0] }}</span><span class="pill-v">{{ splitLabel(s)[1] }}</span>
              </button>
            </div>
          </div>

          <template v-for="t in turns" :key="t.turn_id">
            <!-- 学生 -->
            <div v-if="t.kind === 'submission'" class="msg me">
              <div class="sub-chip">
                <Icon name="code" :size="14" />
                <span>提交了练习<template v-if="t.submission">：通过 <b class="num">{{ t.submission.passed }}/{{ t.submission.total }}</b></template></span>
              </div>
            </div>
            <div v-else class="msg me">
              <div class="bubble">{{ t.student_text }}<details v-if="t.code" class="attached"><summary>附带的代码</summary><pre>{{ t.code }}</pre></details></div>
            </div>
            <!-- 导师 -->
            <div v-if="t.status === 'done'" class="msg tutor" :class="{ fresh: !initialIds.has(t.turn_id) }">
              <div class="bubble">
                <blockquote v-if="t.correction.present" class="fix">
                  <span class="fix-tag">更正</span>
                  <del v-if="t.correction.old_quote">{{ t.correction.old_quote }}</del>
                  <span v-else class="muted">之前的说法不准确，以下面为准。</span>
                </blockquote>
                <RichReply :text="t.text" :citations="t.citations" />
                <div v-if="t.code_runs.length" class="runs">
                  <div class="dim">运行了你的代码</div>
                  <pre v-for="(r, i) in t.code_runs" :key="i" :class="{ stderr: !r.ok }">{{ r.ok ? r.stdout || '（没有输出）' : r.stderr }}</pre>
                </div>
              </div>
              <p v-if="t.references.length" class="refs">参考讲义：<template v-for="(c, i) in t.references" :key="c.chunk_id"><span v-if="i">、</span><button
                class="ref" type="button" aria-haspopup="dialog" @click="showRef(c, $event)">《{{ c.lecture }}》{{ c.section }}</button></template></p>
              <ExerciseCard v-if="t.exercise" :ex="t.exercise" :active="cv.exercise?.id === t.exercise.id && cv.panelOpen" @start="cv.startExercise(t.exercise)" />
              <div class="fb" role="group" aria-label="这条回复有帮助吗">
                <button type="button" :class="{ on: t.feedback === 1 }" aria-label="有帮助" :aria-pressed="t.feedback === 1" @click="rate(t, 1)"><Icon name="thumb" :size="15" /></button>
                <button type="button" :class="{ on: t.feedback === -1 }" aria-label="没帮助" :aria-pressed="t.feedback === -1" @click="rate(t, -1)"><Icon name="thumb" :size="15" flip /></button>
              </div>
            </div>
            <div v-else-if="t.status === 'failed'" class="msg tutor"><div class="bubble failed">这一轮没有完成。</div></div>
          </template>

          <template v-if="cv.pending">
            <div v-if="!turns.some((t) => t.turn_id === cv.pending?.turn_id)" class="msg me sent">
              <div v-if="cv.pending.kind !== 'message'" class="sub-chip"><Icon name="code" :size="14" /><span>{{ cv.pending.text }}</span></div>
              <div v-else class="bubble">{{ cv.pending.text }}<details v-if="cv.pending.code" class="attached"><summary>附带的代码</summary><pre>{{ cv.pending.code }}</pre></details></div>
            </div>
            <div class="msg tutor thinking">
              <ThinkingCard :stages="cv.pending.stages" :has-code="!!cv.pending.code" :attempt="cv.pending.attempt"
                            :title="cv.pending.kind === 'submission' ? '正在看你的提交' : undefined" />
            </div>
          </template>
          <div v-if="cv.error" class="msg tutor rise">
            <div class="bubble failed" role="alert">
              <p>{{ cv.error.message || '这一轮没有完成。' }}</p>
              <button v-if="cv.error.retryable && cv.error.kind === 'message'" class="btn btn-ghost btn-sm" type="button" @click="retry">重发</button>
            </div>
          </div>
        </div>
      </div>

      <form class="composer" @submit.prevent="send()">
        <div class="field-wrap">
          <textarea ref="input" v-model="text" :disabled="busy" rows="1" maxlength="4000" placeholder="问问题，或者让我出一道练习"
                    aria-label="消息" @keydown="onKey" />
          <button class="send" type="submit" :disabled="busy || !text.trim()" aria-label="发送" :title="busy ? '正在回复' : '发送（Ctrl+Enter）'">
            <span v-if="busy" class="spinner" aria-hidden="true" /><Icon v-else name="arrow-up" :size="18" />
          </button>
        </div>
        <div class="row foot">
          <label v-if="cv.panelOpen || cv.code.trim()" class="switch-row">
            <input v-model="attach" class="switch" type="checkbox" role="switch" @change="attachTouched = true" /> 附上代码
          </label>
          <span class="spacer" />
          <span class="dim">Ctrl+Enter 发送</span>
        </div>
      </form>
    </div>

    <div v-if="cv.panelOpen && wide" class="divider" role="separator" aria-orientation="vertical" aria-label="调整代码面板宽度"
         :aria-valuenow="Math.round(cv.panelWidth * 100)" aria-valuemin="32" aria-valuemax="60" tabindex="0"
         @pointerdown="dragStart" @keydown="dragKey" />
    <Transition :name="wide ? 'side' : 'rise-panel'">
      <aside v-show="cv.panelOpen" class="panel surface" :style="panelStyle">
        <div v-if="!wide" class="grabber" aria-hidden="true" @pointerdown="sheetStart" />
        <CodePanel @send="send(text, true)" @close="cv.openPanel(false)" />
      </aside>
    </Transition>
    <CitePopover />
  </div>
</template>

<style scoped>
.chat { position: relative; display: flex; height: calc(100dvh - 60px); min-height: 420px; padding: 0 12px 12px var(--gutter); gap: 0; }
.chat:not(.wide) { flex-direction: column; padding: 0 12px 12px; }
.stream { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.msgs { flex: 1; overflow-y: auto; padding: 8px 0 12px; mask-image: linear-gradient(to bottom, transparent 0, #000 18px); -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 18px); }
.inner { max-width: 760px; margin: 0 auto; display: flex; flex-direction: column; gap: 10px; padding: 0 8px; min-height: 100%; }

/* 新对话 */
.hello { margin: auto 0; padding: 32px 0 24px; display: grid; justify-items: center; text-align: center; gap: 10px; }
.hello-mark { width: 56px; height: 56px; border-radius: 17px; display: grid; place-items: center; color: #fff; background: var(--brand-grad); box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 12px 28px -12px color-mix(in srgb, var(--brand-b) 70%, transparent); animation: materialize 0.7s var(--ease-out) backwards; }
.hello-t { font-family: var(--font-rounded); font-size: var(--fs-title-2); font-weight: 700; animation: rise 0.5s var(--ease-out) 0.08s backwards; }
.hello-p { margin: 0; max-width: 460px; color: var(--text-muted); font-size: var(--fs-subhead); animation: rise 0.5s var(--ease-out) 0.14s backwards; }
.sugg { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; margin-top: 12px; max-width: 620px; }
.pill {
  display: inline-flex; align-items: center; gap: 6px; min-height: 38px; padding: 0 14px; border-radius: var(--r-pill); border: none; cursor: pointer;
  background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-callout); box-shadow: var(--shadow-card);
  transition: transform 0.45s var(--spring), box-shadow 0.25s var(--ease), background 0.15s; animation: rise 0.5s var(--ease-out) backwards; animation-delay: calc(0.2s + var(--i) * 0.05s);
}
.pill .ico { color: var(--tint); }
.pill-k { color: var(--text-muted); }
.pill-k:empty { display: none; }
.pill-v { font-weight: 500; }
@media (hover: hover) { .pill:hover { transform: translateY(-1px); box-shadow: var(--shadow-lift); } }
.pill:active { transform: scale(0.96); transition-duration: 0.08s; }
.pill:disabled { opacity: 0.5; cursor: default; }

/* 消息 */
.msg { display: flex; flex-direction: column; }
.msg.me { align-items: flex-end; }
.msg.tutor { align-items: flex-start; }
.bubble { max-width: 86%; padding: 9px 14px; border-radius: 18px; line-height: 1.6; white-space: pre-wrap; word-break: break-word; font-size: var(--fs-body); }
.me .bubble { background: linear-gradient(180deg, color-mix(in srgb, var(--bubble-me) 90%, #fff), var(--bubble-me)); color: var(--on-bubble-me); border-bottom-right-radius: 6px; }
.tutor .bubble { background: var(--bubble-tutor); color: var(--text); border-bottom-left-radius: 6px; white-space: normal; }
.sub-chip { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: var(--r-pill); font-size: var(--fs-subhead); color: var(--tint); background: color-mix(in srgb, var(--tint) 13%, transparent); }
.msg.sent { transform-origin: bottom right; animation: send-in 0.5s var(--spring) backwards; }
.msg.fresh { transform-origin: top left; animation: materialize 0.6s var(--ease-out) backwards; }
.msg.thinking { animation: rise 0.45s var(--ease-out) 0.18s backwards; }
@keyframes send-in { from { opacity: 0; transform: translateY(24px) scale(0.6); } 40% { opacity: 1; } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .msg.sent { animation: fade 0.2s var(--ease) backwards; } }
.bubble.failed { display: grid; gap: 8px; justify-items: start; color: var(--drift-soft); }
.bubble.failed p { margin: 0; }
.attached { margin-top: 8px; font-size: var(--fs-footnote); }
.attached summary { cursor: pointer; opacity: 0.85; }
.attached pre { background: rgba(0, 0, 0, 0.18); border-radius: 10px; padding: 8px 10px; margin: 6px 0 0; max-height: 180px; overflow: auto; white-space: pre-wrap; font-family: var(--font-mono); }
.fix { margin: 2px 0 10px; padding: 6px 10px; border-left: 3px solid var(--drift); background: color-mix(in srgb, var(--drift) 9%, transparent); border-radius: 0 8px 8px 0; display: flex; gap: 10px; align-items: baseline; }
.fix-tag { font-size: var(--fs-footnote); color: var(--drift-soft); font-weight: 700; white-space: nowrap; }
.fix del { color: var(--text-muted); text-decoration-color: var(--drift); }
.runs { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--divider); }
.runs pre { margin: 6px 0 0; white-space: pre-wrap; font-family: var(--font-mono); font-size: var(--fs-code); }
.stderr { color: var(--drift-soft); }
.refs { margin: 6px 0 0 4px; font-size: var(--fs-footnote); color: var(--text-muted); max-width: 86%; }
.ref { border: none; background: none; padding: 2px 0; font: inherit; color: var(--tint); cursor: pointer; }
.ref:hover { text-decoration: underline; text-underline-offset: 3px; }
.fb { display: flex; gap: 8px; margin: 2px 0 0 4px; }
.fb button { width: 32px; height: 32px; display: grid; place-items: center; border-radius: 8px; border: none; background: transparent; color: var(--text-dim); cursor: pointer; }
.fb button:hover { color: var(--text-2); background: var(--fill); }
.fb button.on { color: var(--tint); }
.fb button.on .ico { animation: bounce 0.45s var(--spring); }
.skel-chat { display: grid; gap: 14px; padding-top: 24px; }
.skel-chat .skel { height: 44px; border-radius: 18px; }
.skel-chat .b1 { width: 46%; justify-self: end; } .skel-chat .b2 { width: 72%; height: 96px; } .skel-chat .b3 { width: 38%; justify-self: end; }

/* 输入区 */
.composer { max-width: 760px; width: 100%; margin: 0 auto; display: grid; gap: 4px; padding: 6px 8px 0; }
.field-wrap { position: relative; display: flex; align-items: flex-end; border-radius: 22px; background: var(--surface); box-shadow: var(--shadow-card), inset 0 0 0 1px var(--border); transition: box-shadow 0.15s; }
.field-wrap:focus-within { box-shadow: var(--shadow-card), inset 0 0 0 1px var(--tint), 0 0 0 3px color-mix(in srgb, var(--tint) 20%, transparent); }
.field-wrap textarea { flex: 1; resize: none; border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-body); line-height: 1.5; padding: 11px 6px 11px 18px; min-height: 46px; max-height: 200px; field-sizing: content; }
.field-wrap textarea:focus { outline: none; }
.field-wrap textarea::placeholder { color: var(--text-dim); }
.send { flex-shrink: 0; width: 34px; height: 34px; margin: 0 6px 6px 0; border-radius: 50%; border: none; display: grid; place-items: center; background: var(--tint); color: var(--on-tint); cursor: pointer; transition: background 0.2s, color 0.2s, transform 0.45s var(--spring); }
.send:not(:disabled) { animation: pop 0.35s var(--spring); }
.send:disabled { background: var(--fill-strong); color: var(--text-dim); cursor: default; }
.send:not(:disabled):active { transform: scale(0.86); transition-duration: 0.08s; }
.foot { min-height: 28px; padding: 0 6px; }
.foot .switch-row { min-height: 28px; }

/* 代码面板与分隔线 */
.code-btn.on { color: var(--tint); }
.divider { width: 13px; margin: 0 -1px; cursor: col-resize; position: relative; flex-shrink: 0; outline: none; touch-action: none; }
.divider::after { content: ''; position: absolute; top: 16px; bottom: 16px; left: 6px; width: 1px; background: var(--divider); transition: background 0.15s, width 0.15s; }
.divider:hover::after, .divider:focus-visible::after { background: var(--tint); width: 2px; left: 5.5px; }
.panel { flex-shrink: 0; min-height: 0; overflow: hidden; display: flex; flex-direction: column; }
.wide .panel { height: 100%; }
.chat:not(.wide) .panel { width: 100%; margin-top: 8px; border-radius: 22px 22px var(--r-panel) var(--r-panel); }
.grabber { width: 40px; height: 18px; margin: 0 auto -6px; cursor: row-resize; position: relative; touch-action: none; flex-shrink: 0; }
.grabber::after { content: ''; position: absolute; left: 2px; right: 2px; top: 7px; height: 5px; border-radius: 3px; background: var(--fill-strong); }
.side-enter-active { transition: opacity 0.25s var(--ease), transform 0.5s var(--sheet); }
.side-leave-active { transition: opacity 0.18s var(--ease), transform 0.3s var(--sheet); }
.side-enter-from, .side-leave-to { opacity: 0; transform: translateX(32px); }
.rise-panel-enter-active { transition: transform 0.45s var(--sheet), opacity 0.2s; }
.rise-panel-leave-active { transition: transform 0.28s var(--sheet), opacity 0.2s; }
.rise-panel-enter-from, .rise-panel-leave-to { transform: translateY(40%); opacity: 0; }
@media (max-width: 720px) { .chat { padding: 0 8px 8px; } .bubble { max-width: 92%; } .code-lbl { display: none; } .code-btn { padding: 0 12px; } }
@media (pointer: coarse) { .send { width: 38px; height: 38px; } }
</style>

<style>
body.resizing { cursor: col-resize; user-select: none; }
</style>
