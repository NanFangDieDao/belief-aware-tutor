<script setup lang="ts">
// 选择、判断、填空、简答练习（N8-01、R16-01，DOC-07 5.10）：在卡片里直接作答，不用代码面板。
// 判断题：“对”“错”两块并排，下面可写一行理由（不计分，导师点评时会看）。
// 收起时与编程练习卡片同样大小；展开后是题面与作答区，提交后显示得分和没答对处的提示，导师随后点评。
// 揭晓（R16-11）：判断题交一次、选择题答对或交满两次后，结果区是一句话加讲解；正确选项描墨蓝，选错的一项朱砂划掉；不再提交。
import { computed, nextTick, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import type { ExerciseView, SubmissionAccepted } from '@/api/types'
import { useConversation } from '@/stores/conversation'
import { toastError } from '@/ui'
import { resultLabel, resultWord } from '@/utils/practice'
import MathText from '@/components/chat/MathText.vue'

const props = defineProps<{ ex: ExerciseView }>()
const cv = useConversation()
const open = ref(false)
const choice = ref('')
const blanks = ref<string[]>(Array.from({ length: props.ex.blanks || 1 }, () => ''))
const essay = ref('')
const reason = ref('')
const sending = ref(false)
const result = ref<SubmissionAccepted | null>(null)
const box = ref<HTMLElement>()
const rv = computed(() => result.value?.reveal ?? props.ex.reveal ?? null)
const sentence = computed(() => result.value?.sentence || props.ex.reveal?.sentence || '')
if (props.ex.reveal?.picked) choice.value = props.ex.reveal.picked
const best = computed(() => props.ex.best)
const allRight = computed(() => !!best.value && best.value.passed === best.value.total)
const KIND: Record<string, string> = { choice: '选择', judge: '判断', fill: '填空', short: '简答' }
const picky = computed(() => props.ex.kind === 'choice' || props.ex.kind === 'judge')
// 标题本身就是题型（“选一选”“填一填”“说一说”）时不再重复题型标签（U9-08）
const sameAsKind = computed(() => ['选一选', '判一判', '填一填', '说一说', '选择题', '判断题', '填空题', '简答题'].includes((props.ex.title || '').trim()))
// 填空题题面按 ____ 拆开，空位处放输入框
const parts = computed(() => props.ex.statement.split('____'))
const ready = computed(() => picky.value ? !!choice.value
  : props.ex.kind === 'fill' ? blanks.value.some((b) => b.trim()) : essay.value.trim().length > 0)

function optClass(key: string) {
  const r = rv.value
  return {
    on: !r && choice.value === key,
    right: !!r && key === r.answer,
    wrong: !!r && key === r.picked && r.picked !== r.answer,
    rest: !!r && key !== r.answer && key !== r.picked,
    [key === 'T' ? 'yes' : 'no']: props.ex.kind === 'judge',
  }
}
async function toggle() {
  open.value = !open.value
  if (!open.value) return
  await nextTick()
  // 选择题把焦点放在整组选项上，不让某个选项看起来像已选（W10-05）；填空、简答直接进输入框
  box.value?.querySelector<HTMLElement>(picky.value ? '.opts' : 'input, textarea')?.focus({ preventScroll: true })
}
async function submit() {
  if (!ready.value || sending.value || cv.busy) return
  sending.value = true
  try {
    const body = props.ex.kind === 'fill' ? { blanks: blanks.value }
      : props.ex.kind === 'judge' ? { answer: choice.value, ...(reason.value.trim() ? { reason: reason.value.trim() } : {}) }
        : { answer: props.ex.kind === 'choice' ? choice.value : essay.value }
    result.value = await cv.submitAnswer(props.ex, body)
  } catch (e) { toastError(e) } finally { sending.value = false }
}
</script>

<template>
  <article class="ex surface" :class="{ open }" :aria-label="`练习：${ex.title}`">
    <div class="top">
      <span class="tile" aria-hidden="true"><Icon name="pencil" :size="19" /></span>
      <div class="main">
        <div class="head">
          <h3>{{ ex.title }}</h3>
          <span v-if="!sameAsKind" class="tag">{{ KIND[ex.kind] }}</span>
          <span class="diff" :class="{ hard: ex.difficulty === '提高' }">{{ ex.difficulty }}</span>
        </div>
        <p v-if="!open" class="stmt"><MathText :text="ex.statement" /></p>
        <div v-if="best && !open" class="score" :class="{ ok: allRight }">
          <span v-if="allRight" class="okmark" aria-hidden="true"><Icon name="check" :size="11" /></span>
          <span class="num">{{ resultLabel(ex.kind, best.passed, best.total) }}</span>
          <span class="dim">· 提交 {{ best.submissions }} 次</span>
        </div>
      </div>
      <div class="end">
        <button v-if="ex.status !== 'closed'" class="btn btn-tinted btn-sm" type="button" :aria-expanded="open" @click="toggle">
          {{ open ? '收起' : rv ? '查看讲解' : best ? '再做一次' : '开始作答' }}
        </button>
        <span v-else class="dim">已结束</span>
      </div>
    </div>

    <Transition name="unfold">
      <form v-if="open" ref="box" class="body" @submit.prevent="submit">
        <p v-if="ex.kind !== 'fill'" class="q"><MathText :text="ex.statement" /></p>
        <fieldset v-if="ex.kind === 'choice'" class="opts" tabindex="-1">
          <legend class="sr-only">选项</legend>
          <label v-for="o in ex.options || []" :key="o.key" class="opt" :class="optClass(o.key)">
            <input v-model="choice" type="radio" :name="`ex-${ex.id}`" :value="o.key" :disabled="!!rv" />
            <span class="key">{{ o.key }}</span><MathText class="txt" :text="o.text" />
            <span v-if="rv && o.key === rv.answer" class="flag" aria-label="正确答案"><Icon name="check" :size="13" /></span>
          </label>
        </fieldset>
        <template v-else-if="ex.kind === 'judge'">
          <fieldset class="opts tf" tabindex="-1">
            <legend class="sr-only">判断这句话对不对</legend>
            <label v-for="o in ex.options || []" :key="o.key" class="opt" :class="optClass(o.key)">
              <input v-model="choice" type="radio" :name="`ex-${ex.id}`" :value="o.key" :disabled="!!rv" />
              <span class="mark" aria-hidden="true"><Icon :name="o.key === 'T' ? 'check' : 'xmark'" :size="15" /></span><span class="txt">{{ o.text }}</span>
            </label>
          </fieldset>
          <input v-if="!rv" v-model="reason" class="reason" type="text" maxlength="300" placeholder="理由（可不写）" aria-label="理由，可不写" autocomplete="off" />
        </template>
        <p v-else-if="ex.kind === 'fill'" class="q fill">
          <template v-for="(seg, i) in parts" :key="i"><MathText :text="seg" /><input v-if="i < parts.length - 1" v-model="blanks[i]" class="blank"
                 type="text" maxlength="200" :aria-label="`第 ${i + 1} 空`" autocomplete="off" /></template>
        </p>
        <textarea v-else v-model="essay" class="essay" rows="5" maxlength="4000" placeholder="写下你的回答" aria-label="你的回答" />

        <div v-if="picky && sentence" class="verdict rise" :class="{ ok: result ? result.passed === result.total : allRight }" aria-live="polite">
          <p class="say">{{ sentence }}</p>
          <p v-if="rv && rv.explain" class="explain"><MathText :text="rv.explain" /></p>
        </div>
        <div v-else-if="result" class="res rise" aria-live="polite">
          <b class="num" :class="{ ok: result.passed === result.total }">{{ resultWord(ex.kind, result.passed, result.total).word }}<template v-if="resultWord(ex.kind, result.passed, result.total).frac"> {{ result.passed }}/{{ result.total }}</template></b>
          <ul v-if="result.failed.length" class="miss">
            <li v-for="f in result.failed" :key="f.name"><span class="mn">{{ f.name }}</span>{{ f.hint }}</li>
          </ul>
        </div>
        <div v-if="!rv" class="row">
          <span class="dim">{{ cv.busy ? '回复完成后可提交' : '' }}</span>
          <button class="btn btn-primary btn-sm" type="submit" :disabled="!ready || sending || cv.busy">
            <span v-if="sending" class="spinner" aria-hidden="true" />{{ sending ? '提交中…' : result ? (picky ? '再选一次' : '再交一次') : '提交' }}
          </button>
        </div>
      </form>
    </Transition>
  </article>
</template>

<style scoped>
.ex { position: relative; overflow: hidden; margin-top: 12px; padding: 14px 16px; border-radius: var(--r-card); animation: stagger-in 0.55s var(--spring-soft) 0.2s backwards; }   /* 与导师回复同宽（U10-04） */
.top { display: flex; gap: 12px; align-items: flex-start; }
.tile { width: 38px; height: 38px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0; color: var(--tint); background: var(--tint-soft); }
.main { flex: 1; min-width: 0; }
.head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
h3 { font-size: var(--fs-callout); font-weight: 600; letter-spacing: 0; }
.tag { font-size: var(--fs-caption); font-weight: 600; color: var(--text-2); }
.diff { font-size: var(--fs-caption); font-weight: 700; padding: 1px 9px; border-radius: var(--r-pill); color: var(--accent-text); background: var(--tint-soft); }
.diff.hard { color: var(--seal); background: var(--seal-soft); }
.stmt { margin: 4px 0 0; font-size: var(--fs-subhead); color: var(--text-2); display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.score { display: flex; align-items: center; gap: 6px; margin-top: 6px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-2); }
.score.ok { color: var(--fix); }
.okmark { width: 16px; height: 16px; border-radius: 50%; display: grid; place-items: center; background: var(--fix); color: var(--surface-raised); }
.end { align-self: center; }
.body { margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--divider); display: grid; gap: 12px; }
.q { margin: 0; font-size: var(--fs-body); line-height: 1.7; color: var(--text); }
.fill { line-height: 2.2; }
.blank { display: inline-block; width: 8em; margin: 0 6px; padding: 2px 8px; border: none; border-bottom: 1.5px solid var(--tint); background: var(--tint-soft); border-radius: 6px 6px 0 0; font: inherit; color: var(--text); }
.blank:focus { outline: none; box-shadow: 0 2px 0 var(--tint); }
.opts { border: 0; margin: 0; padding: 0; display: grid; gap: 8px; }
.opt { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 12px; background: var(--fill); cursor: pointer; transition: background 0.2s, box-shadow 0.2s, transform 0.2s var(--spring-soft); }
.opt:hover { transform: translateY(-1px); }
.opt.on { background: var(--tint-soft); box-shadow: inset 0 0 0 1.5px var(--tint); }
.opt input { position: absolute; opacity: 0; pointer-events: none; }
.opts:focus { outline: none; }
.opt:focus-within { box-shadow: inset 0 0 0 2px var(--tint); }
.key { flex-shrink: 0; width: 22px; height: 22px; border-radius: 50%; display: grid; place-items: center; font-size: var(--fs-caption); font-weight: 700; color: var(--tint); background: var(--surface-raised); }
.opt.on .key { color: var(--on-tint); background: var(--tint); }
.txt { font-size: var(--fs-subhead); line-height: 1.55; }
/* 判断题：两块并排，选中的一块描墨蓝边、图标实底 */
.tf { grid-template-columns: 1fr 1fr; }
.tf .opt { justify-content: center; align-items: center; padding: 12px; }
.tf .txt { font-weight: 600; }
.mark { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; color: var(--tint); background: var(--surface-raised); transition: background 0.2s, color 0.2s, transform 0.25s var(--spring); }
.tf .opt.on .mark { color: var(--on-tint); background: var(--tint); transform: scale(1.06); }
.reason { width: 100%; padding: 9px 12px; border-radius: 12px; border: 1px solid var(--input-border); background: var(--surface-raised); font: inherit; font-size: var(--fs-subhead); color: var(--text); }
.reason:focus { outline: none; border-color: var(--tint); box-shadow: 0 0 0 3px var(--tint-soft); }
@media (prefers-reduced-motion: reduce) { .mark, .tf .opt.on .mark { transition: none; transform: none; } }
.essay { width: 100%; resize: vertical; min-height: 110px; padding: 10px 12px; border-radius: 12px; border: 1px solid var(--input-border); background: var(--surface-raised); font: inherit; line-height: 1.6; color: var(--text); }
.essay:focus { outline: none; border-color: var(--tint); box-shadow: 0 0 0 3px var(--tint-soft); }
/* 揭晓：正确的一项描墨蓝并带勾；选错的一项文字朱砂划掉；其余淡下去；选项不可再点 */
.opt.right { background: var(--tint-soft); box-shadow: inset 0 0 0 1.5px var(--tint); cursor: default; }
.opt.right .key, .tf .opt.right .mark { color: var(--on-tint); background: var(--tint); }
.opt.wrong { cursor: default; }
.opt.wrong .txt { text-decoration: line-through; text-decoration-color: var(--seal); text-decoration-thickness: 1.5px; color: var(--text-2); }
.opt.wrong .key, .tf .opt.wrong .mark { color: var(--seal); background: var(--seal-soft); }
.opt.rest { opacity: 0.55; cursor: default; }
.opt.right:hover, .opt.wrong:hover, .opt.rest:hover { transform: none; }
.flag { margin-left: auto; align-self: center; flex-shrink: 0; width: 20px; height: 20px; border-radius: 50%; display: grid; place-items: center; color: var(--on-tint); background: var(--tint); animation: pop 0.4s var(--spring) 0.1s backwards; }
@keyframes pop { from { transform: scale(0.4); opacity: 0; } }
.verdict { display: grid; gap: 6px; padding: 10px 12px 10px 14px; border-radius: 12px; background: var(--surface-raised); }
.say { margin: 0; font-size: var(--fs-subhead); font-weight: 600; color: var(--text); }
.verdict.ok .say { color: var(--fix); }
.explain { margin: 0; font-size: var(--fs-subhead); line-height: 1.65; color: var(--text-2); }
@media (prefers-reduced-motion: reduce) { .flag { animation: none; } }
.res { display: grid; gap: 6px; padding: 10px 12px; border-radius: 12px; background: var(--surface-raised); }
.res .num { font-size: var(--fs-subhead); color: var(--text); }
.res .num.ok { color: var(--fix); }
.miss { margin: 0; padding: 0; list-style: none; display: grid; gap: 4px; font-size: var(--fs-footnote); color: var(--text-2); }
.mn { font-weight: 600; color: var(--seal); margin-right: 8px; }
.row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }
.unfold-enter-active { transition: opacity 0.35s ease, transform 0.45s var(--spring-soft); }
.unfold-leave-active { transition: opacity 0.18s ease; }
.unfold-enter-from { opacity: 0; transform: translateY(-6px); }
.unfold-leave-to { opacity: 0; }
@media (prefers-reduced-motion: reduce) { .opt:hover { transform: none; } .unfold-enter-active { transition: opacity 0.2s; } .unfold-enter-from { transform: none; } }
</style>
