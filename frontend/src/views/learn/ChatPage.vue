<script setup lang="ts">
// 学生对话页（DOC-04 6.4、DOC-07 5.0 第 5.3 节）：中间是消息流与输入区，代码面板默认收起，
// 宽窗口（≥ 1100px）从右侧并排展开、可拖动分隔线；窄窗口从底部升起，不遮挡输入框。
// 蓝黑墨水：学生是墨蓝气泡，从输入框升起；导师的回复是一张浮起的纸片，新回复一段段从模糊中显影；
// 更正用朱笔把旧说法划掉；导师工作时只有标题前的墨滴在化开；参考讲义是纸片底部的一排卡片。
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from '@/components/Icon.vue'
import LogoMark from '@/components/LogoMark.vue'
import ThinkingCard from '@/components/ThinkingCard.vue'
import ToolbarItems from '@/components/ToolbarItems.vue'
import CitePopover from '@/components/chat/CitePopover.vue'
import CodePanel from '@/components/chat/CodePanel.vue'
import ExerciseCard from '@/components/chat/ExerciseCard.vue'
import PracticeCard from '@/components/chat/PracticeCard.vue'
import RichReply from '@/components/chat/RichReply.vue'
import { api, ApiError } from '@/api/client'
import type { Suggestion, TurnView } from '@/api/types'
import { openCite } from '@/composables/useCitePopover'
import { isMac, pinnedTitle } from '@/composables/useShell'
import { useAuth } from '@/stores/auth'
import { useConversation } from '@/stores/conversation'
import { toastError, toastInfo } from '@/ui'
import type { Cite } from '@/utils/cite'
import { resultWord } from '@/utils/practice'

const route = useRoute()
const router = useRouter()
const cv = useConversation()
const auth = useAuth()
// 课程还没有保存设置（老师还在准备）：不建对话，显示空状态，输入框不可用（U4-01）
// 没有可学的课程（都归档了，U9-09）或课程还没开放：安静的空状态，不取数
const noCourse = computed(() => !auth.course)
const notReady = computed(() => noCourse.value || auth.course?.configured === false)
// 学过、后来不再开放的课程（U11-03）：旧对话照常能看，不能再发消息、要练习
const ended = computed(() => !!auth.course?.ended)
// 课程里没有代码（N8-01）：不显示代码面板、运行与“附上代码”
const hasCode = computed(() => !!auth.course && auth.course.has_code !== false)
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
// 失败的一轮（U11-02a）：学生的话和失败原因都留在对话里；重发成功后，前面那条同样的失败轮次不再显示，刷新前后一致
const shownTurns = computed(() => turns.value.filter((t, i) => !(t.status === 'failed' && t.kind === 'message'
  && turns.value.slice(i + 1).some((n) => n.kind === 'message' && n.student_text === t.student_text && (n.code || null) === (t.code || null)))))
const empty = computed(() => !!cv.view && !turns.value.length && !cv.pending)
const busy = computed(() => cv.busy || sending.value)
// 等待超过 20 秒时提示模型响应较慢（U4-04）
const now = ref(Date.now())
let clock: number | undefined
watch(() => cv.pending?.turn_id, (id) => {
  window.clearInterval(clock)
  if (id) clock = window.setInterval(() => { now.value = Date.now() }, 1000)
})
const slow = computed(() => !!cv.pending && now.value - cv.pending.since > 20000)
const PANEL_KEY = isMac ? '⌘\\' : 'Ctrl+\\'
// 发送太频繁时（E_RATE_LIMITED）倒数还要等几秒，期间发送键不可用（ADV-04）
const cooldown = ref(0)
// 别的对话还有回复没完成、到了同时处理的上限时，提示的是“等回复完成”，不是“发得太快”（R2-06）
const pendingReplies = ref(0)
let cooldownTimer: number | undefined
function startCooldown(sec: number, pending = 0) {
  pendingReplies.value = pending
  cooldown.value = Math.max(1, Math.ceil(sec))
  window.clearInterval(cooldownTimer)
  cooldownTimer = window.setInterval(() => {
    cooldown.value -= 1
    if (cooldown.value <= 0) window.clearInterval(cooldownTimer)
  }, 1000)
}
const coolText = computed(() => pendingReplies.value
  ? '等这条回复完再发'
  : `${cooldown.value} 秒后可以再发`)
async function handleSendError(e: unknown) {
  if (e instanceof ApiError && e.code === 'E_NOT_FOUND') {      // 这门课刚被归档或对话已不在（U9-10）：提示后回首页
    toastInfo(e.message === '这门课已归档' ? e.message : '对话不存在')
    cv.view = null
    await auth.load()
    cv.listLoaded = false
    router.replace('/learn')
    return
  }
  if (e instanceof ApiError && e.code === 'E_RATE_LIMITED' && Number(e.detail.retry_after) > 0) {
    startCooldown(Number(e.detail.retry_after), e.detail.reason === 'inflight' ? Number(e.detail.busy) || 1 : 0)
  }
  else toastError(e)
}
// 打开页面时已有的回复不再播放进入动效，只有新到的回复从模糊中显现
const initialIds = ref<Set<number>>(new Set())

const wideQ = window.matchMedia('(min-width: 1100px)')
const wide = ref(wideQ.matches)
const onWide = (e: MediaQueryListEvent) => { wide.value = e.matches }
const sheetH = ref(0.55)

async function load() {
  loading.value = true
  try {
    if (notReady.value) { cv.view = null; return }
    if (!cid.value && ended.value) { cv.view = null; return }
    if (!cid.value) {
      const id = await cv.ensureNew()
      router.replace(`/learn/c/${id}`)
      return
    }
    await cv.open(cid.value)
    initialIds.value = new Set(turns.value.map((t) => t.turn_id))
    lastSentCode.value = [...turns.value].reverse().find((t) => t.code)?.code ?? null
    scrollDown(false)
    nextTick(() => input.value?.focus())
  } catch (e) {
    // 对话不存在或不是自己的：回到新对话，而不是留一张空白页（UX-05）
    if (e instanceof ApiError && (e.code === 'E_NOT_FOUND' || e.code === 'E_FORBIDDEN')) {
      toastInfo(e.message === '这门课已归档' ? e.message : '对话不存在')
      cv.view = null
      router.replace('/learn')
      return
    }
    toastError(e)
  } finally { loading.value = false }
}
onMounted(() => {
  load()
  wideQ.addEventListener('change', onWide)
  window.addEventListener('keydown', onGlobalKey)
  window.addEventListener('pagehide', flushDraft)
})
onBeforeUnmount(() => {
  flushDraft()
  window.removeEventListener('pagehide', flushDraft)
  cv.stop()
  pinnedTitle.value = ''
  wideQ.removeEventListener('change', onWide)
  window.removeEventListener('keydown', onGlobalKey)
  window.clearInterval(cooldownTimer)
  window.clearInterval(clock)
})
watch(() => route.params.cid, (n, o) => { if (n !== o) { flushDraft(); load() } })
watch(() => cv.title, (t) => { pinnedTitle.value = cv.view ? t : '' }, { immediate: true })
watch(() => [turns.value.length, cv.pending?.stages.length, turns.value[turns.value.length - 1]?.status], () => scrollDown())
// 编辑器内容按对话存为本机草稿（U4-05），输入停顿 0.4 秒后保存；离开页面时立即保存
let draftTimer: number | undefined
watch(() => [cv.code, cv.exercise?.id], () => {
  window.clearTimeout(draftTimer)
  draftTimer = window.setTimeout(() => cv.saveDraft(), 400)
})
const flushDraft = () => { window.clearTimeout(draftTimer); cv.saveDraft() }
// “附上代码”：编辑器展开且有内容、并且代码在上次附带发送之后改过时默认打开；附带发送一次后自动关闭（U4-06）。
// 用户拨过开关后，直到下次发送都以用户为准
const lastSentCode = ref<string | null>(null)
watch(() => [cv.panelOpen, cv.code, lastSentCode.value] as const, ([open, code, sent]) => {
  if (!attachTouched.value) attach.value = !!(open && code.trim() && code !== sent)
}, { immediate: true })

function scrollDown(smooth = true) {
  nextTick(() => scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: smooth ? 'smooth' : 'auto' }))
}
async function send(t = text.value, withCode = attach.value) {
  const msg = t.trim()
  if (!msg || busy.value || cooldown.value > 0) return
  sending.value = true
  try {
    const code = withCode && cv.code.trim() ? cv.code : null
    await cv.send(msg, code)
    if (t === text.value) text.value = ''
    if (code) lastSentCode.value = code
    attachTouched.value = false
    if (code) attach.value = false
  } catch (e) { handleSendError(e) } finally { sending.value = false }
}
const pick = (s: Suggestion) => send(s.text, false)
// 重发（U11-02a）：发原话，当时附带的代码一起带上（不取编辑器里现在的代码）
async function resend(t: TurnView) {
  if (busy.value || cooldown.value > 0) return
  sending.value = true
  try { await cv.send(t.student_text, t.code || null) } catch (e) { handleSendError(e) } finally { sending.value = false }
}
// 练题入口（N8-00）：导师认为讲完适合练一道时，最新一条回复下面给出“练一道：节名”，点了就在这段对话里就这一节出题
const lastId = computed(() => turns.value[turns.value.length - 1]?.turn_id)
const offering = ref(false)
async function takeOffer(t: TurnView) {
  if (!t.offer || busy.value) return
  offering.value = true
  try { await cv.requestExercise(t.offer.section_id); scrollDown() } catch (e) { toastError(e) } finally { offering.value = false }
}
// 出题没成（W10-04）：回复下面一行固定提示，“再试一次”按原来那一节重出（认不出节时让导师自己挑）
async function retryExercise(t: TurnView) {
  if (!t.exercise_failed || busy.value) return
  offering.value = true
  try { await cv.requestExercise(t.exercise_failed.section_id ?? null); scrollDown() } catch (e) { toastError(e) } finally { offering.value = false }
}
async function rate(t: TurnView, v: number) {
  try {
    const r = await api.post<TurnView>(`/turns/${t.turn_id}/feedback`, { value: t.feedback === v ? 0 : v })
    t.feedback = r.feedback
  } catch (e) { toastError(e) }
}
// 回车发送，Shift+回车换行；输入法正在组字时回车只是选字，不发送（UX-04）
function onKey(e: KeyboardEvent) {
  if (e.key !== 'Enter' || e.isComposing || e.keyCode === 229 || e.shiftKey || e.altKey) return
  e.preventDefault()
  send()
}
const SEND_HINT = isMac ? '⇧ + 回车 换行' : 'Shift + Enter 换行'
function onGlobalKey(e: KeyboardEvent) {
  if (e.key === '\\' && (isMac ? e.metaKey : e.ctrlKey) && hasCode.value) { e.preventDefault(); cv.openPanel() }
  else if (e.key === 'Escape' && cv.panelOpen && !e.defaultPrevented) cv.openPanel(false)
}
const suggestionIcon = (s: Suggestion) => (s.label.startsWith('再练') ? 'code' : s.label.startsWith('接着') ? 'arrow' : 'book')
// 第 13 轮 U13-05：开场建议按语义上色（再练一下 = 松绿练习，接着学 = 墨蓝学习，从这里开始 = 青色新内容）
const suggestionTone = (s: Suggestion) => (s.label.startsWith('再练') ? 'sem-pine' : s.label.startsWith('接着') ? 'sem-ink' : 'sem-teal')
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
  <div ref="box" class="chat" :class="{ wide, 'with-panel': hasCode && cv.panelOpen }">
    <ToolbarItems area="trailing" keep>
      <button v-if="hasCode" class="btn btn-ghost code-btn" :class="{ on: cv.panelOpen }" type="button" :aria-pressed="cv.panelOpen" aria-label="代码"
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

          <!-- 课程还没准备好：正式的空状态（U4-01） -->
          <div v-if="notReady" class="hello">
            <span class="hello-mark drop-in" aria-hidden="true"><LogoMark :size="56" label="" /></span>
            <h1 class="hello-t">{{ noCourse ? '现在没有正在开的课程' : '课程还没开放' }}</h1>
          </div>
          <div v-else-if="ended && !cid" class="hello">
            <span class="hello-mark drop-in" aria-hidden="true"><LogoMark :size="56" label="" /></span>
            <h1 class="hello-t">这门课已经结束</h1>
          </div>

          <!-- 新对话：欢迎与开场建议（generative-ai.md › Inputs、Transparency） -->
          <div v-if="empty && !ended" class="hello hello-new" data-test="chat-hello">
            <span class="hello-tex" aria-hidden="true" />
            <span class="hello-mark drop-in" aria-hidden="true"><LogoMark :size="56" label="" /></span>
            <h1 class="hello-t">今天想学点什么？</h1>
            <div v-if="cv.suggestions.length" class="sugg" role="list" aria-label="开场建议">
              <button v-for="(s, i) in cv.suggestions" :key="s.label" class="pill stagger" :class="suggestionTone(s)" type="button" role="listitem" data-test="chat-suggestion"
                      :style="{ '--i': i + 2 }" :disabled="busy" @click="pick(s)">
                <span class="pill-ico"><Icon :name="suggestionIcon(s)" :size="16" /></span>
                <span class="pill-txt"><span class="pill-k">{{ splitLabel(s)[0] }}</span><span class="pill-v">{{ splitLabel(s)[1] }}</span></span>
                <Icon class="pill-go" name="arrow" :size="15" />
              </button>
            </div>
          </div>

          <template v-for="t in shownTurns" :key="t.turn_id">
            <!-- 学生 -->
            <div v-if="t.kind === 'submission'" class="msg me">
              <div class="sub-chip">
                <Icon :name="!t.submission?.kind || t.submission.kind === 'code' ? 'code' : 'pencil'" :size="14" />
                <span>提交了练习<template v-if="t.submission?.not_run">：代码没能运行</template><template v-else-if="t.submission">：{{ resultWord(t.submission.kind, t.submission.passed, t.submission.total).word }}<template v-if="resultWord(t.submission.kind, t.submission.passed, t.submission.total).frac"> <b class="num">{{ t.submission.passed }}/{{ t.submission.total }}</b></template></template></span>
              </div>
            </div>
            <div v-else class="msg me">
              <div class="bubble">{{ t.student_text }}<details v-if="t.code" class="attached"><summary>附带的代码</summary><pre>{{ t.code }}</pre></details></div>
            </div>
            <!-- 导师 -->
            <div v-if="t.status === 'done'" class="msg tutor" :class="{ fresh: !initialIds.has(t.turn_id) }">
              <div class="who"><span class="ink-mark" aria-hidden="true" /><b>导师</b><span v-if="t.code_runs.length" class="state">运行过你的代码</span></div>
              <div class="bubble paper">
                <!-- 首轮之前导师没有说过话，不说“之前的说法”（U4-10） -->
                <div v-if="t.correction.present && t.correction.prior === false" class="fix" :class="{ 'ink-in': !initialIds.has(t.turn_id) }">
                  <span class="seal-tag">注意</span>
                </div>
                <div v-else-if="t.correction.present" class="fix" :class="{ 'ink-in': !initialIds.has(t.turn_id) }">
                  <span class="seal-tag">更正</span>
                  <span v-if="t.correction.old_quote">之前说的<s class="strike">“{{ t.correction.old_quote }}”</s>不对</span>
                </div>
                <RichReply :class="{ streaming: !initialIds.has(t.turn_id) }" :text="t.text" :citations="t.citations" />
                <figure v-if="t.code_runs.length" class="runs">
                  <figcaption>运行了你的代码</figcaption>
                  <pre v-for="(r, i) in t.code_runs" :key="i" :class="{ stderr: !r.ok }">{{ r.ok ? r.stdout || '（没有输出）' : r.stderr }}</pre>
                </figure>
                <div v-if="t.references.length" class="refs" role="list" aria-label="参考讲义">
                  <button v-for="c in t.references" :key="c.chunk_id" class="ref" type="button" role="listitem" aria-haspopup="dialog" @click="showRef(c, $event)">
                    <Icon name="book" :size="14" /><span class="ref-l">{{ c.lecture }}</span><span class="ref-s">{{ c.section }}</span>
                  </button>
                </div>
              </div>
              <PracticeCard v-if="t.exercise && t.exercise.kind && t.exercise.kind !== 'code'" :ex="t.exercise" />
              <ExerciseCard v-else-if="t.exercise" :ex="t.exercise" :active="cv.exercise?.id === t.exercise.id && cv.panelOpen" @start="cv.startExercise(t.exercise)" />
              <p v-if="t.exercise_failed && !t.exercise" class="ex-fail" data-test="exercise-failed">
                <span>这次没出成题</span><template v-if="t.turn_id === lastId && !busy && !ended"> · <button type="button" :disabled="offering" @click="retryExercise(t)">再试一次</button></template>
              </p>
              <button v-if="t.offer && t.turn_id === lastId && !busy && !ended" class="offer" type="button" :disabled="offering" @click="takeOffer(t)">
                <Icon name="pencil" :size="14" /><span>练一道：{{ t.offer.title }}</span>
              </button>
              <div class="fb" role="group" aria-label="这条回复有帮助吗">
                <button type="button" :class="{ on: t.feedback === 1 }" aria-label="有帮助" :aria-pressed="t.feedback === 1" @click="rate(t, 1)"><Icon name="thumb" :size="15" /></button>
                <button type="button" :class="{ on: t.feedback === -1 }" aria-label="没帮助" :aria-pressed="t.feedback === -1" @click="rate(t, -1)"><Icon name="thumb" :size="15" flip /></button>
              </div>
            </div>
            <div v-else-if="t.status === 'failed'" class="msg tutor" data-test="turn-failed">
              <div class="who"><span class="ink-mark" aria-hidden="true" /><b>导师</b></div>
              <div class="bubble failed" :role="t.turn_id === lastId ? 'alert' : undefined">
                <p>{{ t.error || '这一轮没有完成' }}</p>
                <button v-if="t.turn_id === lastId && t.retryable && t.kind === 'message' && !busy" class="btn btn-ghost btn-sm" type="button"
                        data-test="resend" @click="resend(t)">重发</button>
              </div>
            </div>
          </template>

          <template v-if="cv.pending">
            <div v-if="!turns.some((t) => t.turn_id === cv.pending?.turn_id)" class="msg me sent">
              <div v-if="cv.pending.kind !== 'message'" class="sub-chip"><Icon :name="hasCode ? 'code' : 'pencil'" :size="14" /><span>{{ cv.pending.text }}</span></div>
              <div v-else class="bubble">{{ cv.pending.text }}<details v-if="cv.pending.code" class="attached"><summary>附带的代码</summary><pre>{{ cv.pending.code }}</pre></details></div>
            </div>
            <div class="msg tutor thinking">
              <ThinkingCard :stages="cv.pending.stages" :sections="cv.pending.sections" :attempt="cv.pending.attempt" :slow="slow"
                            :offline="cv.pending.offline"
                            :title="cv.pending.kind === 'submission' ? '正在看你的提交' : undefined" />
            </div>
          </template>
        </div>
      </div>

      <p v-if="ended && cid" class="composer ended" role="status">这门课已经结束</p>
      <form v-else-if="!ended" class="composer" @submit.prevent="send()">
        <div class="field-wrap">
          <textarea ref="input" v-model="text" :disabled="busy || notReady" rows="1" maxlength="4000" placeholder="问问题，或者让我出一道练习"
                    aria-label="消息" @keydown="onKey" />
          <button class="send" type="submit" :disabled="busy || notReady || !text.trim() || cooldown > 0" aria-label="发送"
                  :title="busy ? '正在回复' : cooldown > 0 ? coolText : '发送（回车）'">
            <span v-if="busy" class="spinner" aria-hidden="true" /><Icon v-else name="arrow-up" :size="18" />
          </button>
        </div>
        <div class="row foot">
          <label v-if="hasCode && (cv.panelOpen || cv.code.trim())" class="switch-row">
            <input v-model="attach" class="switch" type="checkbox" role="switch" @change="attachTouched = true" /> 附上代码
          </label>
          <span class="spacer" />
          <span v-if="cooldown > 0" class="cool" role="status">{{ coolText }}</span>
          <span v-else class="dim keys-hint">回车发送 · {{ SEND_HINT }}</span>
        </div>
      </form>
    </div>

    <div v-if="hasCode && cv.panelOpen && wide" class="divider" role="separator" aria-orientation="vertical" aria-label="调整代码面板宽度"
         :aria-valuenow="Math.round(cv.panelWidth * 100)" aria-valuemin="32" aria-valuemax="60" tabindex="0"
         @pointerdown="dragStart" @keydown="dragKey" />
    <Transition v-if="hasCode" :name="wide ? 'side' : 'rise-panel'">
      <aside v-show="cv.panelOpen" class="panel surface" :style="panelStyle">
        <div v-if="!wide" class="grabber" aria-hidden="true" @pointerdown="sheetStart" />
        <CodePanel @send="send(text, true)" @close="cv.openPanel(false)" />
      </aside>
    </Transition>
    <CitePopover />
  </div>
</template>

<style scoped>
/* 对话页（DOC-07 5.0 第 5.3 节）。高度扣掉工具栏与窗口外框，消息流在浮起的面板内滚动 */
.chat { position: relative; display: flex; height: calc(100dvh - 64px - 2 * var(--frame)); min-height: 420px; padding: 0 16px 16px var(--gutter); gap: 0; }
.chat:not(.wide) { flex-direction: column; padding: 0 12px 12px; }
.stream { flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column; }
.msgs { flex: 1; overflow-y: auto; padding: 8px 0 20px; mask-image: linear-gradient(to bottom, transparent 0, #000 24px); -webkit-mask-image: linear-gradient(to bottom, transparent 0, #000 24px); }
.inner { max-width: 780px; margin: 0 auto; display: flex; flex-direction: column; gap: 22px; padding: 0 8px; min-height: 100%; }

/* 新对话：墨滴落下，标题里只有一处墨色 */
.hello { margin: auto 0; padding: 32px 0 24px; display: grid; justify-items: center; text-align: center; gap: 12px; }
.hello-mark { display: grid; place-items: center; margin-bottom: 6px; }
.hello-t { font-size: var(--fs-large-title); font-weight: 800; letter-spacing: -0.025em; animation: rise 0.5s var(--ease-out) 0.18s backwards; }
.sugg { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 18px; width: 100%; max-width: 640px; }
.pill {
  display: flex; align-items: center; gap: 12px; min-height: 62px; padding: 10px 14px; border-radius: var(--r-card); border: none; cursor: pointer; text-align: left;
  background: var(--surface); color: var(--text); font: inherit; font-size: var(--fs-subhead); box-shadow: var(--shadow-card), var(--shadow-sm);
  transition: transform 0.45s var(--spring-soft), box-shadow var(--dur) var(--ease);
}
.pill-ico { width: 32px; height: 32px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0; background: var(--c, var(--tint)); color: #f5f7fc; box-shadow: 0 6px 14px -8px var(--c, var(--tint)); }
.pill[class*='sem-'] { background: linear-gradient(135deg, var(--c-tint, var(--c-soft)) 0%, var(--c-soft) 70%, var(--surface) 100%); }
.pill[class*='sem-'] .pill-k { color: var(--c-text); }
.hello-new { position: relative; isolation: isolate; }
.hello-tex { position: absolute; z-index: -1; left: 50%; top: -6%; width: min(980px, 120%); height: 112%; transform: translateX(-50%); pointer-events: none;
  background: var(--ink); opacity: 0.1; -webkit-mask: var(--ink-tex) center / 100% 100% no-repeat, radial-gradient(closest-side, #000 55%, transparent) center / 100% 100% no-repeat; -webkit-mask-composite: source-in; mask: var(--ink-tex) center / 100% 100% no-repeat, radial-gradient(closest-side, #000 55%, transparent) center / 100% 100% no-repeat; mask-composite: intersect;
  animation: hello-drift 50s linear infinite alternate; }
@keyframes hello-drift { to { transform: translateX(-50%) translate3d(-3%, 4%, 0) scale(1.04); } }
@media (prefers-reduced-motion: reduce) { .hello-tex { animation: none; } }
.pill-txt { flex: 1; min-width: 0; display: grid; line-height: 1.4; }
.pill-k { color: var(--text-muted); font-size: var(--fs-caption); font-weight: 600; }
.pill-k:empty { display: none; }
.pill-v { font-weight: 600; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.pill-go { color: var(--text-dim); flex-shrink: 0; transition: transform 0.4s var(--spring), color var(--dur); }
@media (hover: hover) { .pill:not(:disabled):hover { transform: translateY(-2px); box-shadow: var(--shadow-card), var(--shadow-lift); } .pill:not(:disabled):hover .pill-go { color: var(--c-text, var(--tint)); transform: translateX(3px); } }
.pill:not(:disabled):active { transform: scale(0.97); transition-duration: 0.1s; }
.pill:disabled { opacity: 0.5; cursor: not-allowed; }
@media (max-width: 560px) { .sugg { grid-template-columns: 1fr; } }

/* 消息：学生是墨蓝气泡；导师是一张浮起的纸片，上方一行墨滴与名字 */
.msg { display: flex; flex-direction: column; }
.msg.me { align-items: flex-end; }
.msg.tutor { align-items: stretch; }
.who { display: flex; align-items: center; gap: 10px; margin: 0 0 8px 4px; font-size: var(--fs-footnote); color: var(--text-muted); }
.who .ink-mark { width: 18px; height: 18px; }
.who b { color: var(--text); font-weight: 800; font-size: var(--fs-subhead); }
.who .state { padding: 1px 8px; border-radius: var(--r-pill); background: var(--fill); font-weight: 600; }
.bubble { max-width: 82%; line-height: 1.7; white-space: pre-wrap; word-break: break-word; font-size: var(--fs-body); }
.me .bubble { padding: 11px 17px; border-radius: 20px 20px 6px 20px; background: var(--bubble-me); color: var(--on-bubble-me); box-shadow: var(--shadow-ink); }
.paper { max-width: 100%; padding: 20px 24px; border-radius: 20px; background: var(--surface); color: var(--text); white-space: normal; line-height: 1.85; box-shadow: var(--shadow-card), var(--shadow-md); }
.sub-chip { display: inline-flex; align-items: center; gap: 6px; padding: 7px 13px; border-radius: var(--r-pill); font-size: var(--fs-subhead); font-weight: 600; color: var(--on-tint); background: var(--tint); box-shadow: var(--shadow-ink); }
/* 学生的消息从输入框升起；导师的纸片落位 */
.msg.sent { animation: send-in 0.55s var(--spring-soft) backwards; transform-origin: right bottom; }
.msg.fresh .paper { animation: stagger-in 0.6s var(--spring-soft) backwards; }
.msg.fresh .who { animation: fade 0.3s var(--ease) backwards; }
.msg.thinking { animation: stagger-in 0.5s var(--spring-soft) 0.1s backwards; }
.bubble.failed { display: grid; gap: 8px; justify-items: start; max-width: 100%; padding: 12px 16px; border-radius: var(--r-card); color: var(--drift-soft); background: var(--seal-soft); white-space: normal; }
.bubble.failed p { margin: 0; }
.attached { margin-top: 8px; font-size: var(--fs-footnote); }
.attached summary { cursor: pointer; color: var(--bubble-me-2); font-weight: 600; }
.attached pre { background: rgba(245, 247, 252, 0.12); color: var(--on-bubble-me); border-radius: 10px; padding: 8px 10px; margin: 6px 0 0; max-height: 180px; overflow: auto; white-space: pre-wrap; font-family: var(--font-mono); }
/* 朱批式更正：朱笔从左到右划掉旧说法，下方一条朱色虚线隔开 */
.fix { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px 10px; margin: 0 0 14px; padding: 0 0 14px; border-bottom: 1px dashed color-mix(in srgb, var(--seal) 40%, transparent); color: var(--text-2); font-size: var(--fs-callout); line-height: 1.7; }
.fix > span:last-child { flex: 1 1 240px; }
.strike { color: var(--seal); text-decoration: none; background: linear-gradient(var(--seal), var(--seal)) no-repeat 0 58% / 100% 2px; animation: strike 0.7s var(--ease-out) 0.45s backwards; }
/* 运行结果：深墨底 */
.runs { margin: 14px 0 4px; }
.runs figcaption { font-size: var(--fs-footnote); color: var(--text-muted); font-weight: 600; margin-bottom: 6px; }
.runs pre { margin: 0 0 6px; padding: 12px 14px; border-radius: 14px; background: var(--text); color: #e6eaf3; white-space: pre-wrap; font-family: var(--font-mono); font-size: var(--fs-code); line-height: 1.6; }
.runs pre.stderr { background: var(--seal-soft); color: var(--drift-soft); }
/* 参考讲义：纸片底部的一排卡片 */
.refs { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0 0; padding-top: 14px; border-top: 1px solid var(--divider); }
.ref { display: inline-flex; align-items: center; gap: 6px; max-width: 100%; min-height: 32px; padding: 0 12px; border-radius: var(--r-pill); border: none; background: var(--surface-2); font: inherit; font-size: var(--fs-footnote); color: var(--text-2); cursor: pointer; transition: background var(--dur-fast), color var(--dur-fast), transform 0.4s var(--spring); }
.ref .ico { color: var(--tint); flex-shrink: 0; }
.ref-l { font-weight: 700; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 16em; }
.ref-s { color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 14em; }
.ref:hover { background: var(--tint-soft); }
.ref:active { transform: scale(0.96); transition-duration: 0.1s; }
/* 练题入口：一枚墨蓝浅底的胶囊，回复落定后稍晚浮现，不抢正文 */
.offer { align-self: flex-start; display: inline-flex; align-items: center; gap: 7px; max-width: 100%; min-height: 36px; margin: 12px 0 0; padding: 0 16px 0 13px; border: 1px solid color-mix(in srgb, var(--tint) 22%, transparent); border-radius: var(--r-pill); background: var(--tint-soft); color: var(--accent-text); font: inherit; font-size: var(--fs-subhead); font-weight: 600; cursor: pointer; animation: offer-in 0.5s var(--sheet) 0.35s both; transition: background var(--dur-fast), color var(--dur-fast), box-shadow var(--dur), transform 0.35s var(--spring); }
/* 触屏没有 Shift（W10-09）：不显示按键提示 */
@media (hover: none) and (pointer: coarse) { .keys-hint { display: none; } }
.ex-fail { margin: 10px 0 0; font-size: var(--fs-footnote); color: var(--text-muted); }
.ex-fail button { padding: 0; border: none; background: none; color: var(--accent-text); font: inherit; font-weight: 600; cursor: pointer; }
.ex-fail button:hover { text-decoration: underline; }
.offer span { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.offer:hover { background: var(--tint); color: var(--on-tint); box-shadow: var(--shadow-ink); }
.offer:active { transform: scale(0.96); transition-duration: 0.08s; }
.offer:disabled { opacity: 0.6; cursor: default; }
@keyframes offer-in { from { opacity: 0; transform: translateY(6px); } }
@media (prefers-reduced-motion: reduce) { .offer { animation: none; } }
.fb { display: flex; gap: 4px; margin: 8px 0 0 4px; }
.fb button { width: 32px; height: 32px; display: grid; place-items: center; border-radius: 50%; border: none; background: transparent; color: var(--text-dim); cursor: pointer; transition: background var(--dur-fast), color var(--dur-fast), transform 0.35s var(--spring); }
.fb button:hover { color: var(--text); background: var(--fill); }
.fb button:active { transform: scale(0.88); transition-duration: 0.08s; }
.fb button.on { color: var(--tint); background: var(--tint-soft); }
.fb button.on .ico { animation: bounce 0.45s var(--spring); }
.skel-chat { display: grid; gap: 16px; padding-top: 24px; }
.skel-chat .skel { height: 44px; border-radius: 18px; }
.skel-chat .b1 { width: 46%; justify-self: end; } .skel-chat .b2 { width: 72%; height: 110px; } .skel-chat .b3 { width: 38%; justify-self: end; }

/* 输入区：一张浮起的纸片，聚焦时墨色光圈；发送是圆形墨滴按钮 */
.composer { max-width: 780px; width: 100%; margin: 0 auto; display: grid; gap: 6px; padding: 6px 8px 0; }
.composer.ended { justify-items: center; margin-bottom: 14px; padding: 14px 8px; border-top: 1px solid var(--border); color: var(--text-3); font-size: var(--fs-subhead); }
.field-wrap { position: relative; display: flex; align-items: flex-end; border-radius: 22px; background: var(--surface); box-shadow: 0 18px 40px -24px rgba(17, 26, 46, 0.35), inset 0 0 0 1px var(--border); transition: box-shadow var(--dur) var(--ease); }
.field-wrap:focus-within { box-shadow: 0 18px 40px -24px rgba(17, 26, 46, 0.35), inset 0 0 0 1.5px var(--tint), var(--ring); }
.field-wrap textarea { flex: 1; resize: none; border: none; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-body); line-height: 1.5; padding: 15px 8px 15px 20px; min-height: 54px; max-height: 200px; field-sizing: content; }
.field-wrap textarea:focus { outline: none; }
.field-wrap textarea::placeholder { color: var(--text-dim); }
.send { flex-shrink: 0; width: 40px; height: 40px; margin: 0 7px 7px 0; border-radius: 50%; border: none; display: grid; place-items: center; background: var(--cta); color: var(--on-cta); cursor: pointer; box-shadow: var(--shadow-ink); transition: background var(--dur), color var(--dur), transform 0.4s var(--spring), box-shadow var(--dur); }
.send:not(:disabled):hover { background: var(--cta-hover); transform: translateY(-1px); }
.send:disabled { background: var(--fill); color: var(--text-dim); box-shadow: none; cursor: not-allowed; transform: scale(0.92); }
.send:not(:disabled):active { transform: scale(0.88); transition-duration: 80ms; }
.foot { min-height: 28px; padding: 0 8px; }
.foot .switch-row { min-height: 28px; }
.foot .cool { color: var(--text-2); font-size: var(--fs-footnote); font-weight: 600; font-variant-numeric: tabular-nums; }

/* 代码面板与分隔线 */
.code-btn.on { color: var(--on-tint); background: var(--tint); box-shadow: var(--shadow-ink); }
.divider { width: 15px; margin: 0 -1px; cursor: col-resize; position: relative; flex-shrink: 0; outline: none; touch-action: none; }
.divider::after { content: ''; position: absolute; top: 16px; bottom: 16px; left: 7px; width: 1px; background: var(--border); transition: background var(--dur-fast), width var(--dur-fast); }
.divider:hover::after, .divider:focus-visible::after { background: var(--tint); width: 3px; left: 6px; border-radius: 2px; }
.panel { flex-shrink: 0; min-height: 0; overflow: hidden; display: flex; flex-direction: column; border-radius: var(--r-panel); box-shadow: var(--shadow-card), var(--shadow-md); }
.wide .panel { height: 100%; }
.chat:not(.wide) .panel { width: 100%; margin-top: 8px; border-radius: 20px 20px var(--r-panel) var(--r-panel); }
.grabber { width: 40px; height: 18px; margin: 0 auto -6px; cursor: row-resize; position: relative; touch-action: none; flex-shrink: 0; }
.grabber::after { content: ''; position: absolute; left: 2px; right: 2px; top: 7px; height: 5px; border-radius: 3px; background: var(--fill-strong); }
/* 面板从右侧推入、弹簧收尾；收起更快 */
.side-enter-active { transition: opacity var(--dur) var(--ease), transform 0.55s var(--spring-soft); }
.side-leave-active { transition: opacity 0.15s var(--ease), transform 0.22s var(--ease-in); }
.side-enter-from { opacity: 0; transform: translateX(32px) scale(0.98); }
.side-leave-to { opacity: 0; transform: translateX(24px); }
.rise-panel-enter-active { transition: transform 0.5s var(--sheet), opacity var(--dur); }
.rise-panel-leave-active { transition: transform 0.25s var(--ease-in), opacity var(--dur); }
.rise-panel-enter-from, .rise-panel-leave-to { transform: translateY(40%); opacity: 0; }
@media (max-width: 720px) { .chat { padding: 0 8px 8px; } .me .bubble { max-width: 92%; } .paper { padding: 16px 18px; } .code-lbl { display: none; } .code-btn { padding: 0 12px; } }
@media (pointer: coarse) { .send { width: 44px; height: 44px; } }
@media (prefers-reduced-motion: reduce) { .strike { animation: none; } }
</style>

<style>
body.resizing { cursor: col-resize; user-select: none; }
</style>
