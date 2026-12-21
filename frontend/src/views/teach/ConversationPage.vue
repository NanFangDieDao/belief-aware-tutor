<script setup lang="ts">
// 对话详情（DOC-07 3.0 第 5.4 节，FR-DSH-05、FR-AUD-01）：逐轮对话与学生看到的一致；每轮导师回复下方可展开“处理过程”；
// “分析原因”在右侧检查器中打开（浮在内容之上的玻璃面板，右上角关闭，Esc 也可关闭）。
// 第 13 轮 R13-21：宽屏两栏——左边对话，右边是选中那一轮的核对与改写（朱）、查阅的讲义（青）、练习结果（松绿）等；
// 每轮前的轮次号按这一轮的情况上色（改写过朱、练习松绿、讲义没讲到青、其余墨蓝），点轮次号或“详细过程”在右栏打开。窄屏仍在轮下展开。
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import PageBand from '@/components/PageBand.vue'
import { useRoute } from 'vue-router'
import AuditPanel from '@/components/AuditPanel.vue'
import Icon from '@/components/Icon.vue'
import CitePopover from '@/components/chat/CitePopover.vue'
import RichReply from '@/components/chat/RichReply.vue'
import ProcessPanel from '@/components/teach/ProcessPanel.vue'
import { api } from '@/api/client'
import type { ConvRecord, RecordTurn } from '@/api/types'
import { openCite } from '@/composables/useCitePopover'
import { fmtTime, toastError } from '@/ui'
import { resultWord } from '@/utils/practice'
import type { Cite } from '@/utils/cite'

const route = useRoute()
const r = ref<ConvRecord | null>(null)
const open = ref<Set<number>>(new Set())
const inspector = ref<{ id: number; text: string } | null>(null)
const closeBtn = ref<HTMLButtonElement>()
const sel = ref<number | null>(null)
const mq = typeof window !== 'undefined' ? window.matchMedia('(min-width: 1180px)') : null
const wide = ref(!!mq?.matches)
const onMq = () => { wide.value = !!mq?.matches }
mq?.addEventListener('change', onMq)
onBeforeUnmount(() => mq?.removeEventListener('change', onMq))

async function load() {
  r.value = await api.get<ConvRecord>(`/conversations/${route.params.cid}/record`)
}
onMounted(async () => {
  try {
    await load()
    await nextTick()
    const m = /^#t(\d+)$/.exec(route.hash)
    if (m) {
      const t = r.value?.turns.find((x) => x.seq === Number(m[1]))
      if (t) { open.value = new Set([t.turn_id]); sel.value = t.turn_id }
      await nextTick()
      document.querySelector(route.hash)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  } catch (e) { toastError(e) }
  document.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => document.removeEventListener('keydown', onKey))
function onKey(e: KeyboardEvent) { if (e.key === 'Escape' && inspector.value) closeInspector() }

function select(t: RecordTurn) { sel.value = t.turn_id }
function detail(t: RecordTurn) { if (wide.value) select(t); else toggle(t) }
function step(d: number) {
  const ts = r.value?.turns || []; const i = ts.findIndex((x) => x.turn_id === cur.value?.turn_id)
  const n = ts[i + d]; if (n) { sel.value = n.turn_id; document.getElementById(`t${n.seq}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) }
}
function toggle(t: RecordTurn) {
  const s = new Set(open.value)
  if (s.has(t.turn_id)) s.delete(t.turn_id)
  else s.add(t.turn_id)
  open.value = s
}
async function showAudit(a: { id: number; text: string }) {
  inspector.value = a
  await nextTick()
  closeBtn.value?.focus()
}
function closeInspector() { inspector.value = null; load().catch(() => undefined) }
function showRef(c: Cite, e: MouseEvent) { openCite(c, e.currentTarget as HTMLElement, true) }

const LEVEL: Record<string, string> = { full: '完整核对', scheduled: '按需核对', off: '不核对' }
const KIND: Record<string, string> = { code: '编程', choice: '选择', judge: '判断', fill: '填空', short: '简答' }
const isCode = (e: { kind?: string | null }) => !e.kind || e.kind === 'code'
const c = computed(() => r.value?.conversation)
const rewritten = computed(() => r.value?.turns.filter((t) => t.n_rewrites > 0).length || 0)
// 默认选中：第一轮改写过的，没有就是最后一轮
const cur = computed(() => {
  const ts = r.value?.turns || []
  return ts.find((t) => t.turn_id === sel.value) || ts.find((t) => t.n_rewrites > 0) || ts[ts.length - 1] || null
})
// 轮次序号（第 14 轮）：改写过或失败的用朱，其余墨蓝
const tone = (t: RecordTurn) => (t.n_rewrites > 0 || t.status !== 'done' ? 'sem-seal' : 'sem-ink')
const word = (t: RecordTurn) => (t.n_rewrites > 0 ? '改写过' : t.status !== 'done' ? '没有完成' : t.kind === 'submission' || t.exercise ? '练习' : t.uncovered ? '讲义没讲到' : '')
</script>

<template>
  <div v-if="r && c" class="page conv" :class="{ inspecting: !!inspector, wide }">
    <PageBand light>
      <template #title><h1>{{ c.title }}</h1></template>
      <template #sub>
        <RouterLink :to="`/teach/students/${c.student.id}`" class="num who">{{ c.student.login_name }}</RouterLink>
        · {{ r.turns.length }} 轮<template v-if="rewritten"> · <span class="sem-pill sem-mute"><i class="rw-dot" aria-hidden="true" />改写 {{ rewritten }} 轮</span></template>
        · 导师 <span class="num">{{ c.tutor_model }}</span> · {{ LEVEL[c.guard_level] || c.guard_level }} · {{ fmtTime(c.started_at) }}<template v-if="c.archived"> · 学生已归档</template>
      </template>
    </PageBand>

    <div class="cv">
    <ol class="turns">
      <li v-for="t in r.turns" :id="`t${t.seq}`" :key="t.turn_id" class="turn" :class="[tone(t), { on: wide && cur?.turn_id === t.turn_id }]">
        <button class="seq num" type="button" :aria-label="`第 ${t.seq} 轮${word(t) ? '，' + word(t) : ''}`" :aria-pressed="wide && cur?.turn_id === t.turn_id" data-test="turn-seq" @click="detail(t)">{{ t.seq }}</button>
        <p v-if="t.kb_switch" class="kv-switch">这一轮起使用新版讲义（课程知识 v{{ t.kb_switch }}）</p>
        <div v-if="t.kind === 'submission'" class="msg me">
          <div class="sub-chip"><Icon :name="isCode(t.submission ?? {}) ? 'code' : 'pencil'" :size="14" /><span>提交了练习<template v-if="t.submission?.not_run">：代码没能运行</template><template v-else-if="t.submission">：{{ resultWord(t.submission.kind, t.submission.passed, t.submission.total).word }}<template v-if="resultWord(t.submission.kind, t.submission.passed, t.submission.total).frac"> <b class="num">{{ t.submission.passed }}/{{ t.submission.total }}</b></template></template></span></div>
          <p v-if="t.suspicious?.length" class="sus" :title="'代码里出现：' + t.suspicious.join('、')">
            <Icon name="shield" :size="13" />这次提交可能绕过了判题，建议查看代码
          </p>
          <details v-if="t.code" class="code-d"><summary>提交的代码</summary><pre>{{ t.code }}</pre></details>
        </div>
        <div v-else class="msg me">
          <div class="bubble">{{ t.student_text }}<details v-if="t.code" class="attached"><summary>附带的代码</summary><pre>{{ t.code }}</pre></details></div>
        </div>

        <div v-if="t.status === 'done'" class="msg tutor">
          <div class="bubble">
            <blockquote v-if="t.correction.present" class="fix">
              <template v-if="t.correction.prior === false"><span class="fix-tag">注意</span></template>
              <template v-else>
                <span class="fix-tag">更正</span>
                <del v-if="t.correction.old_quote">{{ t.correction.old_quote }}</del>
              </template>
            </blockquote>
            <RichReply :text="t.text" :citations="t.citations" />
            <div v-if="t.code_runs.length" class="runs">
              <div class="dim">运行了学生的代码</div>
              <pre v-for="(x, i) in t.code_runs" :key="i" :class="{ stderr: !x.ok }">{{ x.ok ? x.stdout || '（没有输出）' : x.stderr }}</pre>
            </div>
          </div>
          <p v-if="t.references.length" class="refs">参考讲义：<template v-for="(x, i) in t.references" :key="x.chunk_id"><span v-if="i">、</span><button
            class="ref" type="button" aria-haspopup="dialog" @click="showRef(x, $event)">《{{ x.lecture }}》{{ x.section }}</button></template></p>
          <div v-if="t.exercise" class="ex surface">
            <div class="ex-head"><span class="ex-ico"><Icon :name="isCode(t.exercise) ? 'code' : 'pencil'" :size="16" /></span><b>{{ t.exercise.title }}</b><span class="chip">{{ KIND[t.exercise.kind || 'code'] }} · {{ t.exercise.difficulty }}</span>
              <span class="dim num"><template v-if="isCode(t.exercise)">{{ t.exercise.tests }} 个隐藏测试</template><template v-else>{{ t.exercise.tests }} 个得分点</template><template v-if="t.exercise.best"> · 最好 {{ t.exercise.best.passed }}/{{ t.exercise.best.total }}，提交 {{ t.exercise.best.submissions }} 次</template></span></div>
            <p class="ex-stmt">{{ t.exercise.statement }}</p>
            <ol v-if="t.exercise.options?.length" class="ex-opts"><li v-for="o in t.exercise.options" :key="o.key"><b>{{ o.key }}</b> {{ o.text }}</li></ol>
            <details class="code-d"><summary>{{ isCode(t.exercise) ? '参考解答' : '答案' }}</summary><pre>{{ t.exercise.reference }}</pre></details>
          </div>
          <div class="meta">
            <span v-if="t.n_rewrites" class="mark rw">改写 {{ t.n_rewrites }} 次</span>
            <span v-if="t.uncovered" class="mark unc">讲义未覆盖</span>
            <span v-else-if="t.outside_scope?.length" class="mark sc">在《{{ t.outside_scope.join('》《') }}》里，未开放给这名学生</span>
            <span v-if="t.offer" class="mark of">练一道：{{ t.offer.title }}</span>
            <span v-if="t.exercise_note" class="mark ex" :title="t.exercise_note">{{ t.exercise ? '换了题型才出成' : '这次没出成题' }}</span>
            <span v-if="t.feedback" class="mark" :class="t.feedback > 0 ? 'ok' : 'bad'">学生评价：{{ t.feedback > 0 ? '有帮助' : '没帮助' }}</span>
            <span v-for="a in t.audits" :key="a.id" class="mark au">已分析原因</span>
            <button class="disc" type="button" :aria-expanded="wide ? cur?.turn_id === t.turn_id : open.has(t.turn_id)" @click="detail(t)">
              <Icon name="chevron-right" :size="13" class="chev" :class="{ on: wide ? cur?.turn_id === t.turn_id : open.has(t.turn_id) }" />详细过程
            </button>
          </div>
          <ProcessPanel v-if="!wide && open.has(t.turn_id)" :turn-id="t.turn_id" class="rise" @audit="showAudit" />
        </div>
        <div v-else class="msg tutor"><div class="bubble failed">这一轮没有完成：{{ t.failure || t.error_code || t.status }}</div></div>
      </li>
    </ol>

    <aside v-if="wide && cur" class="side" data-test="turn-side" aria-label="这一轮的处理过程">
      <div class="s-head" :class="tone(cur)">
        <span class="s-seq num">{{ cur.seq }}</span>
        <div class="s-title"><b>第 {{ cur.seq }} 轮</b><span class="dim num">{{ fmtTime(cur.created_at) }}</span></div>
        <span class="s-nav">
          <button class="icon-round" type="button" aria-label="上一轮" :disabled="cur.seq === r.turns[0].seq" @click="step(-1)"><Icon name="chevron-down" :size="14" class="up" /></button>
          <button class="icon-round" type="button" aria-label="下一轮" :disabled="cur.seq === r.turns[r.turns.length - 1].seq" @click="step(1)"><Icon name="chevron-down" :size="14" /></button>
        </span>
      </div>
      <p v-if="cur.status !== 'done'" class="s-fail">这一轮没有完成：{{ cur.failure || cur.error_code || cur.status }}</p>
      <ProcessPanel side :key="cur.turn_id" :turn-id="cur.turn_id" @audit="showAudit">
        <section v-if="cur.exercise || cur.submission" class="g-ex sem-mute" data-test="side-exercise">
          <h4><Icon :name="isCode(cur.exercise ?? cur.submission ?? {}) ? 'code' : 'pencil'" :size="14" />练习结果</h4>
          <template v-if="cur.exercise">
            <p class="ex-t"><b>{{ cur.exercise.title }}</b><span class="dim"> · {{ KIND[cur.exercise.kind || 'code'] }} · {{ cur.exercise.difficulty }}</span></p>
            <div v-if="cur.exercise.best" class="ex-meter"><i class="bar" aria-hidden="true"><i :style="{ width: `${(100 * cur.exercise.best.passed) / Math.max(1, cur.exercise.best.total)}%` }" /></i>
              <span class="num">最好 {{ cur.exercise.best.passed }}/{{ cur.exercise.best.total }} · 提交 {{ cur.exercise.best.submissions }} 次</span></div>
            <p v-else class="dim">还没有提交</p>
          </template>
          <template v-else-if="cur.submission">
            <p v-if="cur.submission.not_run" class="dim">代码没能运行</p>
            <div v-else class="ex-meter"><i class="bar" aria-hidden="true"><i :style="{ width: `${(100 * (cur.submission.passed || 0)) / Math.max(1, cur.submission.total || 1)}%` }" /></i>
              <span class="num">{{ resultWord(cur.submission.kind, cur.submission.passed, cur.submission.total).word }}<template v-if="resultWord(cur.submission.kind, cur.submission.passed, cur.submission.total).frac"> {{ cur.submission.passed }}/{{ cur.submission.total }}</template></span></div>
          </template>
        </section>
      </ProcessPanel>
    </aside>
    </div>

    <CitePopover />
    <Transition name="insp">
      <aside v-if="inspector" class="insp glass" role="dialog" aria-label="分析原因">
        <button ref="closeBtn" class="close" type="button" aria-label="关闭分析原因" @click="closeInspector"><Icon name="xmark" :size="16" /></button>
        <AuditPanel :key="inspector.id" :audit-id="inspector.id" :node-text="inspector.text" />
      </aside>
    </Transition>
  </div>
  <div v-else class="page"><div class="skel-rows" aria-hidden="true"><span v-for="i in 6" :key="i" class="skel" /></div></div>
</template>

<style scoped>
.conv { transition: margin 0.4s var(--ease-out); }
.conv:not(.wide) .turns { max-width: 920px; }
.who { color: var(--text); font-weight: 600; }
.cv { display: grid; grid-template-columns: minmax(0, 1fr); gap: 24px; align-items: start; }
.wide .cv { grid-template-columns: minmax(0, 1.25fr) minmax(360px, 1fr); }
.wide .turns { padding-left: 44px; }
.turn.on .tutor .bubble { box-shadow: 0 0 0 2px color-mix(in srgb, var(--ink) 35%, transparent), var(--shadow-card); }
/* 右栏：选中那一轮，跟着滚动 */
.side { position: sticky; top: 84px; max-height: calc(100vh - 100px); overflow-y: auto; display: grid; gap: 12px; padding: 2px 4px 12px; margin: -2px -4px 0; min-width: 0; }
.s-head { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: var(--r-card); background: var(--surface-2); color: var(--text); }
.s-seq { width: 34px; height: 34px; flex-shrink: 0; border-radius: 50%; display: grid; place-items: center; background: var(--c-soft); color: var(--c-text); font-weight: 700; }
.rw-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--seal); flex-shrink: 0; }
.s-title { flex: 1; display: grid; line-height: 1.3; }
.s-title b { font-size: var(--fs-headline); }
.s-title .dim { color: var(--text-muted); font-size: var(--fs-footnote); }
.s-nav { display: flex; gap: 6px; }
.s-nav .up { transform: rotate(180deg); }
.s-nav button:disabled { opacity: 0.35; cursor: default; }
.s-fail { margin: 0; padding: 10px 14px; border-radius: var(--r-card); color: var(--drift-soft); background: var(--seal-soft); }
.g-ex { flex-shrink: 0; padding: 0 14px 12px; border-radius: var(--r-card); background: var(--surface); box-shadow: var(--shadow-card), var(--shadow-sm); overflow: hidden; font-size: var(--fs-subhead); }
.g-ex h4 { display: flex; align-items: center; gap: 6px; margin: 0 -14px 10px; padding: 9px 14px; background: var(--surface-2); color: var(--text-2); font-size: var(--fs-subhead); font-weight: 600; }
.g-ex p { margin: 0 0 6px; }
.ex-meter { display: flex; align-items: center; gap: 10px; color: var(--ink-text); font-weight: 600; }
.ex-meter .bar { display: block; flex: 1; max-width: 200px; height: 8px; border-radius: 4px; background: var(--ink-soft); overflow: hidden; }
.ex-meter .bar > i { display: block; height: 100%; border-radius: inherit; background: var(--ink); }
.turns { list-style: none; margin: 0; padding: 0; display: grid; gap: 22px; }
.turn { position: relative; display: grid; gap: 10px; scroll-margin-top: 72px; }
.kv-switch { margin: 0; display: flex; align-items: center; gap: 12px; font-size: var(--fs-caption); color: var(--text-muted); }
.kv-switch::before, .kv-switch::after { content: ''; flex: 1; border-top: 1px solid var(--border); }
.seq { position: absolute; left: -44px; top: 6px; width: 30px; height: 30px; border-radius: 50%; border: none; padding: 0; display: grid; place-items: center; font: inherit; font-size: var(--fs-footnote); font-weight: 700; color: var(--c-text); background: var(--c-soft); cursor: pointer; transition: transform 0.35s var(--spring), background 0.15s var(--ease); }
.turn.sem-seal .seq { background: var(--seal-soft); }
.seq:hover { transform: scale(1.08); }
.seq:active { transform: scale(0.9); }
.turn .seq[aria-pressed='true'], .turn.sem-seal .seq[aria-pressed='true'] { background: var(--c); color: #f5f7fc; box-shadow: 0 6px 14px -8px var(--c); }
.conv:not(.wide) .seq { left: -40px; width: 26px; height: 26px; }
.conv:not(.wide) .turns { padding-left: 40px; }
.msg { display: flex; flex-direction: column; gap: 6px; }
.msg.me { align-items: flex-end; }
.msg.tutor { align-items: flex-start; }
.bubble { max-width: 86%; padding: 10px 16px; border-radius: var(--r-card); line-height: 1.7; white-space: pre-wrap; word-break: break-word; }
/* 与学生端同一套：学生是墨蓝气泡，导师是浮起的纸片 */
.me .bubble { background: var(--bubble-me); color: var(--on-bubble-me); border-radius: 20px 20px 6px 20px; box-shadow: var(--shadow-ink); }
.tutor .bubble { padding: 14px 18px; background: var(--surface); color: var(--text); border-radius: 20px; box-shadow: var(--shadow-card), var(--shadow-sm); white-space: normal; }
.tutor .bubble.failed { color: var(--drift-soft); background: var(--seal-soft); box-shadow: none; }
.sub-chip { display: inline-flex; align-items: center; gap: 6px; padding: 7px 13px; border-radius: var(--r-pill); font-size: var(--fs-subhead); font-weight: 600; color: var(--on-tint); background: var(--tint); box-shadow: var(--shadow-ink); }
.attached { margin-top: 8px; font-size: var(--fs-footnote); }
.attached summary { cursor: pointer; color: var(--bubble-me-2); }
.attached pre { background: rgba(245, 247, 252, 0.12); color: var(--on-bubble-me); border-radius: 8px; padding: 8px 10px; margin: 6px 0 0; max-height: 180px; overflow: auto; white-space: pre-wrap; font-family: var(--font-mono); }
.code-d { font-size: var(--fs-footnote); max-width: 86%; }
.code-d summary { cursor: pointer; color: var(--text-muted); }
.code-d pre { margin: 6px 0 0; padding: 8px 10px; border-radius: 10px; background: var(--code-bg); white-space: pre-wrap; font-family: var(--font-mono); font-size: var(--fs-code); max-height: 240px; overflow: auto; }
/* 朱批式更正 */
.fix { margin: 0 0 12px; padding: 0 0 12px; border-bottom: 1px dashed color-mix(in srgb, var(--seal) 40%, transparent); display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: baseline; }
.fix-tag { padding: 1px 8px; border-radius: 6px; background: var(--seal); color: var(--surface-raised); font-size: var(--fs-caption); font-weight: 700; letter-spacing: 0.12em; white-space: nowrap; }
.fix del { color: var(--seal); text-decoration: line-through 2px var(--seal); }
.runs { margin-top: 10px; padding-top: 8px; border-top: 1px solid var(--divider); }
.runs pre { margin: 6px 0 0; white-space: pre-wrap; font-family: var(--font-mono); font-size: var(--fs-code); }
.runs .stderr { color: var(--drift-soft); }
.refs { margin: 0 0 0 4px; font-size: var(--fs-footnote); color: var(--text-muted); max-width: 86%; }
.ref { border: none; background: none; padding: 2px 0; font: inherit; color: var(--tint); cursor: pointer; }
.ref:hover { text-decoration: underline; text-underline-offset: 3px; }
.ex { max-width: 86%; padding: 12px 14px; border-radius: var(--r-card); display: grid; gap: 6px; }
.ex-head { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.ex-ico { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; background: color-mix(in srgb, var(--tint) 13%, transparent); color: var(--tint); }
.ex-stmt { margin: 0; color: var(--text-2); font-size: var(--fs-subhead); white-space: pre-wrap; }
.ex-opts { margin: 0; padding-left: 0; list-style: none; display: grid; gap: 2px; font-size: var(--fs-subhead); color: var(--text-2); }
.chip { font-size: var(--fs-caption); font-weight: 600; padding: 1px 7px; border-radius: var(--r-tag); color: var(--text-2); background: var(--fill); }
.meta { display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: center; margin-left: 4px; }
.mark { font-size: var(--fs-caption); font-weight: 600; padding: 1px 8px; border-radius: var(--r-tag); color: var(--c, var(--text-2)); background: color-mix(in srgb, var(--c, var(--text-2)) 12%, transparent); }
.mark.rw { --c: var(--drift-soft); } .mark.unc { --c: var(--question-soft); } .mark.ok { --c: var(--fix); } .mark.bad { --c: var(--pressure); } .mark.au { --c: var(--violet); } .mark.sc { --c: var(--text-muted); } .mark.of { --c: var(--tint); } .mark.ex { --c: var(--pressure); }
.disc { display: inline-flex; align-items: center; gap: 4px; border: none; background: none; padding: 2px 6px; border-radius: 6px; min-height: 24px; color: var(--tint); font: inherit; font-size: var(--fs-footnote); font-weight: 600; cursor: pointer; }
.disc:hover { background: var(--fill); }
.chev { transition: transform 0.3s var(--spring); }
.chev.on { transform: rotate(90deg); }
.msg.tutor > :deep(.proc) { width: min(100%, 760px); }
/* 检查器：右侧白色浮层面板，四周留 8px */
.insp { position: fixed; z-index: 70; top: 8px; right: 8px; bottom: 8px; width: min(480px, calc(100vw - 16px)); border-radius: var(--r-panel); padding: 18px 18px 18px; overflow-y: auto; background: var(--glass-strong); -webkit-backdrop-filter: var(--glass-blur); backdrop-filter: var(--glass-blur); box-shadow: var(--shadow-float), inset 0 0 0 1px var(--glass-edge); transform-origin: right center; }
.close { position: absolute; top: 14px; right: 14px; width: 30px; height: 30px; border-radius: 50%; border: none; display: grid; place-items: center; background: var(--fill); color: var(--text-muted); cursor: pointer; z-index: 2; }
.close:hover { background: var(--fill-strong); color: var(--text); }
.close:active { transform: scale(0.88); }
/* 检查器从右侧推入，弹簧收尾；收起更快 */
.insp-enter-active { transition: transform 0.55s var(--spring-soft), opacity 0.2s var(--ease); }
.insp-leave-active { transition: transform 0.22s var(--ease-in), opacity 0.18s var(--ease); }
.insp-enter-from { transform: translateX(40px) scale(0.98); opacity: 0; }
.insp-leave-to { transform: translateX(24px); opacity: 0; }
@media (min-width: 1400px) { .conv.inspecting:not(.wide) { margin-right: 500px; } }
@media (max-width: 1000px) { .seq { display: none; } .conv:not(.wide) .turns { padding-left: 0; } }
@media (max-width: 720px) { .bubble, .ex, .refs, .code-d { max-width: 94%; } }
@media (prefers-reduced-motion: reduce) { .insp-enter-from, .insp-leave-to { transform: none; } }
.sus { display: flex; align-items: center; gap: 6px; margin: 6px 0 0; justify-content: flex-end; color: var(--seal); font-size: var(--fs-caption); font-weight: 600; }
</style>
