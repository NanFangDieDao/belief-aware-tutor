<script setup lang="ts">
// 一键处理待确认（第 8 轮 N8-07；DOC-07 3.0 第 5.4 节）：模型逐条给出处理意见并验证，结果分四组摆在教师面前。
// 前三组默认勾选，教师去掉不同意的，再一次接受；“还要你看”留在下面的待确认列表里手动处理。接受后每一条仍可撤回。
// 改写用“朱笔删改”的样子：原说法划去，新说法写在下面（design-system/tutor/MASTER.md 第 4 节）。
// 第 8 轮 R8-05：每条可展开依据原文；“还要你看”展开，其余三组收起时只列前三条；每组可整组不用；处理意见打开时页面收起下面的待确认列表。
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { api } from '@/api/client'
import type { ReviewItem, ReviewOut, ReviewOutcome } from '@/api/types'
import Icon from '@/components/Icon.vue'
import ImportProgress from '@/components/ImportProgress.vue'
import SourceQuote from '@/components/SourceQuote.vue'
import { confirmAction, toastError, toastOk } from '@/ui'

const props = defineProps<{ versionId: number; pending: number }>()
const emit = defineEmits<{ changed: []; open: [boolean] }>()

const r = ref<ReviewOut | null>(null)
const off = reactive<Record<number, boolean>>({})
const busy = ref(false)
const showDone = ref(false)
let timer: number | undefined
const RUNNING = ['queued', 'running', 'paused']

const GROUPS: { key: ReviewOutcome; title: string }[] = [
  { key: 'confirmed', title: '可以确认' }, { key: 'rewritten', title: '已修改' },
  { key: 'disabled', title: '建议停用' }, { key: 'needs_you', title: '还要你看' },
]
const running = computed(() => !!r.value?.task && RUNNING.includes(r.value.task.status))
const proposed = computed(() => (r.value?.items || []).filter((x) => x.status === 'proposed'))
const accepted = computed(() => (r.value?.items || []).filter((x) => x.status === 'accepted'))
const open = computed(() => proposed.value.some((x) => x.outcome !== 'needs_you'))
const groups = computed(() => GROUPS.map((g) => ({ ...g, items: proposed.value.filter((x) => x.outcome === g.key) })).filter((g) => g.items.length))
const chosen = computed(() => proposed.value.filter((x) => x.outcome !== 'needs_you' && !off[x.id]).length)
const SAMPLE = 3
const expanded = reactive<Record<string, boolean>>({ needs_you: true })
const shown = (g: { key: string; items: ReviewItem[] }) => (expanded[g.key] ? g.items : g.items.slice(0, SAMPLE))
const groupOff = (g: { items: ReviewItem[] }) => g.items.every((x) => off[x.id])
function toggleGroup(g: { items: ReviewItem[] }) {
  const v = !groupOff(g)
  for (const x of g.items) off[x.id] = v
}
watch(open, (v) => emit('open', v), { immediate: true })

async function load() {
  try {
    r.value = await api.get<ReviewOut>(`/lecture-versions/${props.versionId}/review`)
  } catch (e) { toastError(e) }
  clearTimeout(timer)
  if (running.value) timer = window.setTimeout(async () => {
    await load()
    if (!running.value) emit('changed')
  }, 1200)
}
watch(() => props.versionId, load, { immediate: true })
onBeforeUnmount(() => clearTimeout(timer))

async function start() {
  busy.value = true
  try {
    r.value = await api.post<ReviewOut>(`/lecture-versions/${props.versionId}/review`)
    for (const k of Object.keys(off)) delete off[Number(k)]
    await load()
  } catch (e) { toastError(e) } finally { busy.value = false }
}
async function stop() {
  if (!r.value?.task) return
  try { await api.post(`/tasks/${r.value.task.id}/cancel`); await load() } catch (e) { toastError(e) }
}
async function accept(all = true) {
  const ex = all ? proposed.value.filter((x) => off[x.id]).map((x) => x.id) : proposed.value.map((x) => x.id)
  if (!all && !(await confirmAction('这些处理意见都不会生效。', '放弃这次处理？', '放弃', '再想想'))) return
  busy.value = true
  try {
    r.value = await api.post<ReviewOut>(`/lecture-versions/${props.versionId}/review/accept`, { exclude: ex })
    if (all) toastOk(`${chosen.value || accepted.value.length} 条已生效`)
    showDone.value = false
    emit('changed')
  } catch (e) { toastError(e) } finally { busy.value = false }
}
async function revert(x: ReviewItem) {
  try {
    r.value = await api.post<ReviewOut>(`/claim-proposals/${x.id}/revert`)
    toastOk('已撤回')
    emit('changed')
  } catch (e) { toastError(e) }
}
const note = (x: ReviewItem) => (x.outcome === 'needs_you' ? x.why || x.reason : x.reason)
</script>

<template>
  <section class="cr" data-test="claim-review">
    <div v-if="running && r?.task" class="cr-run">
      <ImportProgress class="grow" :done="r.task.done" :total="r.task.total" :step="r.task.total > 1 ? '按知识点逐个处理' : '准备中'" compact />
      <button class="btn btn-sm btn-ghost" type="button" @click="stop"><Icon name="stop" :size="14" />停止</button>
    </div>

    <template v-else-if="open">
      <header class="cr-head">
        <h3>处理意见</h3>
      </header>
      <div v-for="(g, gi) in groups" :key="g.key" class="cr-grp" :class="[g.key, { closed: !expanded[g.key] }]" :style="{ '--i': gi }" :data-test="`review-group-${g.key}`">
        <div class="gh">
          <button class="gt" type="button" :aria-expanded="!!expanded[g.key]" @click="expanded[g.key] = !expanded[g.key]">
            <span class="dot" />{{ g.title }} <b class="num">{{ g.items.length }}</b>
            <Icon name="chevron" :size="12" class="caret" :class="{ on: expanded[g.key] }" />
          </button>
          <span v-if="g.key !== 'needs_you' && groupOff(g)" class="dim small">这一组不会生效</span>
          <button v-if="g.key !== 'needs_you'" class="btn btn-sm btn-plain" type="button" data-test="review-group-toggle" @click="toggleGroup(g)">{{ groupOff(g) ? '整组采用' : '整组不用' }}</button>
        </div>
        <TransitionGroup tag="ul" name="it">
          <li v-for="x in shown(g)" :key="x.id" :class="{ off: off[x.id] }">
            <label v-if="g.key !== 'needs_you'" class="pick">
              <input type="checkbox" :checked="!off[x.id]" :aria-label="`采用：${x.text || x.before}`" @change="off[x.id] = !($event.target as HTMLInputElement).checked">
            </label>
            <div class="body">
              <p class="topic dim">{{ x.topic }}<template v-if="x.kind === 'misconception'"> · 常见误解</template></p>
              <p v-if="x.text && x.text !== x.before" class="txt"><del>{{ x.before }}</del><ins>{{ x.text }}</ins></p>
              <p v-else class="txt">{{ x.before }}</p>
              <p v-if="note(x)" class="note">{{ note(x) }}</p>
              <SourceQuote v-if="x.source?.length" :paras="x.source.map((p) => p.text)" />
              <details v-if="x.probe" class="code"><summary>{{ x.outcome === 'needs_you' ? '试过的验证代码' : '新的验证代码' }}</summary><pre>{{ x.probe }}</pre></details>
            </div>
          </li>
        </TransitionGroup>
        <button v-if="g.items.length > SAMPLE" class="more" type="button" @click="expanded[g.key] = !expanded[g.key]">
          {{ expanded[g.key] ? '收起' : `其余 ${g.items.length - SAMPLE} 条` }}
        </button>
      </div>
      <div class="cr-bar glass">
        <span class="num">{{ chosen }} 条将生效</span>
        <span class="sp" />
        <button class="btn btn-sm btn-plain" type="button" :disabled="busy" @click="accept(false)">放弃</button>
        <button class="btn btn-sm btn-primary" type="button" :disabled="busy || !chosen" data-test="review-accept" @click="accept()">接受</button>
      </div>
    </template>

    <div v-else class="cr-idle">
      <button v-if="pending" class="btn btn-sm btn-tinted" type="button" :disabled="busy" data-test="review-start" @click="start">
        <Icon name="bolt" :size="15" />一键处理
      </button>
      <button v-if="accepted.length" class="btn btn-sm btn-plain" type="button" :aria-expanded="showDone" @click="showDone = !showDone">
        上次处理生效 {{ accepted.length }} 条
      </button>
    </div>

    <ul v-if="showDone && !open && !running" class="cr-done">
      <li v-for="x in accepted" :key="x.id">
        <span class="tag" :class="x.outcome">{{ GROUPS.find((g) => g.key === x.outcome)?.title }}</span>
        <span class="txt">{{ x.text || x.before }}</span>
        <button class="btn btn-sm btn-plain" type="button" @click="revert(x)">撤回</button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.cr { display: grid; gap: 14px; margin-bottom: 18px; }
.cr-run { display: flex; align-items: center; gap: 14px; padding: 12px 14px; border-radius: var(--r-card); background: var(--surface-2); }
.grow { flex: 1; }
.cr-idle { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.cr-head { display: flex; align-items: baseline; gap: 12px; flex-wrap: wrap; }
.cr-head h3 { margin: 0; font-size: var(--fs-headline); }
.cr-grp { --c: var(--tint); animation: rise 0.5s var(--spring-soft) both; animation-delay: calc(var(--i) * 60ms); }
.cr-grp.confirmed { --c: var(--fix); } .cr-grp.rewritten { --c: var(--tint); } .cr-grp.disabled { --c: var(--text-muted); } .cr-grp.needs_you { --c: var(--pressure); }
.gh { display: flex; align-items: center; gap: 10px; margin-bottom: 4px; }
.gt { flex: 1; display: flex; align-items: center; gap: 8px; min-height: 32px; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-subhead); font-weight: 700; color: var(--c); cursor: pointer; text-align: left; }
.gt b { color: var(--text-muted); font-weight: 600; }
.caret { color: var(--text-dim); transition: transform 0.35s var(--spring); }
.caret.on { transform: rotate(90deg); }
.small { font-size: var(--fs-footnote); }
.more { margin: 2px 0 0 39px; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-footnote); font-weight: 600; color: var(--tint); cursor: pointer; }
.more:hover { text-decoration: underline; }
.it-enter-active { transition: opacity 0.25s var(--ease), transform 0.4s var(--spring-soft); }
.it-enter-from { opacity: 0; transform: translateY(-6px); }
.it-leave-active { transition: opacity 0.15s var(--ease); }
.it-leave-to { opacity: 0; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--c); }
.cr-grp ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.cr-grp li { display: flex; gap: 10px; padding: 10px 12px; border-radius: 12px; transition: background 0.2s var(--ease), opacity 0.2s var(--ease); }
.cr-grp li:hover { background: var(--fill); }
.cr-grp li.off { opacity: 0.5; }
.pick { padding-top: 3px; }
.pick input { width: 17px; height: 17px; accent-color: var(--tint); cursor: pointer; }
.body { display: grid; gap: 3px; min-width: 0; }
.topic { margin: 0; font-size: var(--fs-footnote); }
.txt { margin: 0; line-height: 1.6; display: grid; gap: 2px; }
del { color: var(--text-muted); text-decoration-color: var(--drift-soft); text-decoration-thickness: 1.5px; }
ins { text-decoration: none; }
.note { margin: 0; font-size: var(--fs-footnote); color: var(--text-2); }
.needs_you .note { color: var(--pressure); }
.code summary { cursor: pointer; font-size: var(--fs-footnote); color: var(--tint); width: fit-content; }
.code pre { margin: 6px 0 0; padding: 10px 12px; border-radius: var(--r-card); background: var(--code-bg); font-family: var(--font-mono); font-size: var(--fs-code); white-space: pre-wrap; overflow-x: auto; }
.cr-bar { position: sticky; bottom: 16px; z-index: 5; display: flex; align-items: center; gap: 10px; padding: 10px 12px 10px 18px; border-radius: 16px; }
.sp { flex: 1; }
.cr-done { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.cr-done li { display: flex; align-items: center; gap: 10px; padding: 6px 10px; border-radius: 10px; }
.cr-done li:hover { background: var(--fill); }
.cr-done .txt { flex: 1; min-width: 0; display: block; font-size: var(--fs-subhead); }
.tag { flex-shrink: 0; height: 22px; padding: 0 8px; display: inline-flex; align-items: center; border-radius: var(--r-tag); font-size: var(--fs-footnote); font-weight: 600; color: var(--c); background: color-mix(in srgb, var(--c) 12%, transparent); }
.tag.confirmed { --c: var(--fix); } .tag.rewritten { --c: var(--tint); } .tag.disabled { --c: var(--text-muted); }
@keyframes rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .cr-grp { animation: none; } .it-enter-active { transition: opacity 0.15s linear; } .it-enter-from { transform: none; } }
</style>
