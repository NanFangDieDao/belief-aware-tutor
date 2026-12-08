<script setup lang="ts">
// 代码面板（DOC-07 3.0 第 5.1 节）：顶部为练习标题与“提交”（作答练习时）或“运行”，下面为编辑器与结果。
// 编辑器（Monaco）在第一次打开面板时才加载（DOC-04 6.1）。Ctrl+Enter 运行，Ctrl+Shift+Enter 附代码发送。
import { defineAsyncComponent, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import { useConversation } from '@/stores/conversation'
import { toastError } from '@/ui'

const CodeEditor = defineAsyncComponent(() => import('@/components/CodeEditor.vue'))
const emit = defineEmits<{ send: []; close: [] }>()
const cv = useConversation()
const running = ref(false)
const submitting = ref(false)
const showStmt = ref(true)

async function run() {
  if (!cv.code.trim() || running.value) return
  running.value = true
  try { await cv.runCode() } catch (e) { toastError(e) } finally { running.value = false }
}
async function submit() {
  if (!cv.code.trim() || submitting.value || cv.busy) return
  submitting.value = true
  try { await cv.submit() } catch (e) { toastError(e) } finally { submitting.value = false }
}
// 结束作答：回到作答前自己写的代码（U4-05）
const leaveExercise = () => cv.leaveExercise()
const LIMIT: Record<string, string> = { timeout: '超时', memory: '内存超限', forbidden: '使用了不允许的操作' }
</script>

<template>
  <section class="cp" aria-label="代码面板">
    <header class="cp-head">
      <div class="cp-title">
        <template v-if="cv.exercise">
          <span class="eyebrow-sm">练习</span>
          <h2>{{ cv.exercise.title }}</h2>
        </template>
        <h2 v-else>代码</h2>
      </div>
      <button class="btn btn-ghost btn-sm" type="button" :disabled="running || !cv.code.trim()" :title="'运行（Ctrl+Enter）'" @click="run">
        <span v-if="running" class="spinner" aria-hidden="true" /><Icon v-else name="play" :size="14" />{{ running ? '运行中…' : '运行' }}
      </button>
      <button v-if="cv.exercise" class="btn btn-primary btn-sm" type="button" :disabled="submitting || cv.busy || !cv.code.trim()"
              :title="cv.busy ? '等这一轮回复完成后再提交' : '提交并判题'" @click="submit">
        <span v-if="submitting" class="spinner" aria-hidden="true" />{{ submitting ? '判题中…' : '提交' }}
      </button>
      <button class="icon-x" type="button" aria-label="收起代码面板" title="收起（Esc）" @click="emit('close')"><Icon name="xmark" :size="16" /></button>
    </header>

    <div v-if="cv.exercise" class="stmt-wrap">
      <button class="stmt-toggle" type="button" :aria-expanded="showStmt" @click="showStmt = !showStmt">
        <Icon name="chevron-right" :size="13" :class="{ open: showStmt }" />题目
      </button>
      <button v-if="!cv.result" class="btn btn-plain btn-sm leave" type="button" title="回到作答前编辑器里的代码；作答会保留" @click="leaveExercise">结束作答</button>
      <p v-if="showStmt" class="stmt">{{ cv.exercise.statement }}</p>
    </div>

    <div class="ed">
      <CodeEditor v-if="cv.panelEverOpened" v-model="cv.code" height="100%" @run="run" @send="emit('send')" />
    </div>

    <div v-if="cv.result && cv.exercise" class="res rise" aria-live="polite">
      <div class="res-head" :class="{ ok: cv.result.passed === cv.result.total }">
        <span>{{ cv.result.not_run ? '代码没能运行' : cv.result.passed === cv.result.total ? '全部通过' : `通过 ${cv.result.passed}/${cv.result.total}` }}</span>
        <button class="btn btn-plain btn-sm" type="button" @click="leaveExercise">结束作答</button>
      </div>
      <!-- 标题已写“代码没能运行”，正文只写错误本身 -->
      <p v-if="cv.result.error" class="err">{{ cv.result.not_run ? cv.result.error.replace(/^代码没能运行：/, '') : cv.result.error }}</p>
      <ul v-if="cv.result.failed.length && !cv.result.not_run" class="failed">
        <li v-for="f in cv.result.failed" :key="f.name"><b>{{ f.name }}</b><span v-if="f.hint">：{{ f.hint }}</span></li>
      </ul>
    </div>
    <div v-else-if="cv.run" class="res rise" aria-live="polite">
      <div class="res-head"><span :class="cv.run.ok ? 'okc' : 'bad'">{{ cv.run.ok ? '运行完成' : LIMIT[cv.run.limited || ''] || '运行出错' }}</span><span class="dim num">{{ cv.run.elapsed_ms }} ms</span></div>
      <p v-if="cv.run.truncated" class="cut">输出较长，只显示最后 2000 字</p>
      <pre v-if="cv.run.stdout">{{ cv.run.stdout }}</pre>
      <pre v-if="cv.run.stderr" class="stderr">{{ cv.run.stderr }}</pre>
      <p v-if="!cv.run.stdout && !cv.run.stderr" class="dim">（没有输出）</p>
    </div>
    <p v-else class="hint dim">在沙箱中运行，5 秒内、512 MB 内存。<kbd>Ctrl ↵</kbd> 运行</p>
  </section>
</template>

<style scoped>
.cp { display: flex; flex-direction: column; height: 100%; min-height: 0; padding: 12px 14px 14px; gap: 10px; }
.cp-head { display: flex; align-items: center; gap: 8px; }
.cp-title { flex: 1; min-width: 0; line-height: 1.25; }
.cp-title h2 { font-size: var(--fs-card-title); font-weight: 600; letter-spacing: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.eyebrow-sm { font-size: var(--fs-caption); font-weight: 600; color: var(--tint); }
.icon-x { width: 32px; height: 32px; display: grid; place-items: center; border: none; border-radius: 50%; transition: background var(--dur-fast), transform 0.35s var(--spring); background: var(--fill); color: var(--text-2); cursor: pointer; flex-shrink: 0; }
.icon-x:hover { background: var(--fill-strong); }
.icon-x:active { transform: scale(0.88); transition-duration: 0.08s; }
.stmt-wrap { font-size: var(--fs-subhead); }
.stmt-wrap .leave { float: right; }
.stmt-toggle { display: inline-flex; align-items: center; gap: 4px; border: none; background: none; padding: 2px 0; color: var(--text-muted); font: inherit; font-weight: 600; cursor: pointer; }
.stmt-toggle .ico { transition: transform 0.3s var(--spring); }
.stmt-toggle .ico.open { transform: rotate(90deg); }
.stmt { margin: 4px 0 0; color: var(--text-2); white-space: pre-wrap; max-height: 9em; overflow-y: auto; }
.ed { flex: 1; min-height: 200px; border-radius: 14px; overflow: hidden; background: var(--code-bg); box-shadow: inset 0 0 0 1px var(--border); }
.res { padding: 12px 14px; max-height: 34%; overflow: auto; border-radius: 14px; background: var(--surface-2); flex-shrink: 0; animation: stagger-in 0.45s var(--spring-soft) backwards; }
.res-head { display: flex; justify-content: space-between; align-items: center; font-size: var(--fs-subhead); font-weight: 600; }
.res-head.ok { color: var(--fix); }
.okc { color: var(--fix); } .bad { color: var(--drift-soft); }
.failed { margin: 6px 0 0; padding-left: 18px; font-size: var(--fs-subhead); color: var(--text-2); display: grid; gap: 4px; }
.err { margin: 6px 0 0; color: var(--drift-soft); font-size: var(--fs-subhead); }
pre { margin: 6px 0 0; white-space: pre-wrap; word-break: break-word; font-family: var(--font-mono); font-size: var(--fs-code); line-height: 1.6; }
.stderr { color: var(--drift-soft); }
.hint { margin: 0; }
.cut { margin: 0 0 6px; color: var(--text-muted); font-size: var(--fs-footnote); font-weight: 600; }
</style>
