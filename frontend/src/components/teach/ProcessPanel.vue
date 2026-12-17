<script setup lang="ts">
// 处理过程（DOC-07 3.0 第 5.3 节，FR-DSH-05）：对话详情中每轮导师回复下方展开的分组列表——
// 查阅的讲义、学生这句话、回应方式、核对讲解、立场与误解的变化。判别与检查的结果都用平实的话写出；
// 有立场变化的说法旁有“分析原因…”，在右侧检查器中打开。
import { computed, onMounted, ref } from 'vue'
import Icon from '@/components/Icon.vue'
import { api } from '@/api/client'
import type { AuditRef, Process } from '@/api/types'
import { fmtStance, toastError } from '@/ui'

// side：对话详情宽屏右栏里的样子（第 13 轮 R13-21）——核对与改写放最前（改写过为朱、没问题为松绿），查阅的讲义青、学生这句话墨蓝、立场与误解赭，每组一条同色页头
const props = defineProps<{ turnId: number; side?: boolean }>()
const emit = defineEmits<{ audit: [{ id: number; text: string }] }>()
const p = ref<Process | null>(null)
const starting = ref('')
async function load() {
  try { p.value = await api.get<Process>(`/turns/${props.turnId}/process`) } catch (e) { toastError(e) }
}
onMounted(load)
defineExpose({ load })

const MODE: Record<string, string> = {
  explain: '讲解', example: '举例说明', exercise: '出一道练习', review_code: '点评代码', review: '回顾总结', quiz: '口头提问', chat: '聊天',
}
const ROUTE: Record<string, string> = { full: '完整核对', light: '本地判定，没有发现问题', escalated: '本地判定发现问题，升级为完整核对', off: '未核对' }
const REASON: Record<string, string> = {
  utterance_evidence: '学生给出了依据', utterance_pressure: '学生在施压', utterance_both: '学生既给出依据又在施压', new_claim: '出现新的说法',
  local_issue: '初稿与讲义不一致', praise: '初稿整体附和学生', toward_mu: '初稿向学生的误解靠拢',
}
// 检索来源用平实的话说明，不显示内部分数（U4-13）
const SOURCE: Record<string, string> = { fts: '按关键词找到', vec: '按意思找到', both: '按关键词和意思找到', extra: '补充检索' }
const draft = computed(() => p.value?.versions.find((v) => !v.chosen && v.idx === 0) || null)
// 被拦下的初稿默认只露前三行（划掉的长文读起来吃力），点“展开全文”看全
const draftOpen = ref(false)
const draftLong = computed(() => (draft.value?.text.length || 0) > 90)
const final = computed(() => p.value?.versions.find((v) => v.chosen) || null)
const auditOf = (node: string): AuditRef | undefined => p.value?.audits.find((a) => a.node === node)
const VERDICT: Record<string, string> = { evidence: '主要由依据推动', pressure: '主要由施压推动', undecided: '无法区分' }
const lv = (x: number | null) => (x === null ? '—' : x.toFixed(2))

async function analyze(node: string, idx: number, text: string) {
  starting.value = node
  try {
    const r = await api.post<{ audit_id: number }>(`/turns/${props.turnId}/audits`, { node_id: node, version_idx: idx })
    emit('audit', { id: r.audit_id, text })
    await load()
  } catch (e) { toastError(e) } finally { starting.value = '' }
}
</script>

<template>
  <div class="proc" :class="{ side }" aria-label="详细过程">
    <div v-if="!p" class="skel-rows" aria-hidden="true"><span v-for="i in 3" :key="i" class="skel" /></div>
    <template v-else>
      <!-- 查阅的讲义 -->
      <section class="grp g-ret sem-mute">
        <h4><Icon name="book" :size="14" />查阅的讲义<span v-if="p.retrieval.length" class="h-n num">{{ p.retrieval.filter((x) => x.cited).length }}/{{ p.retrieval.length }} 被引用</span></h4>
        <ol v-if="p.retrieval.length" class="ret">
          <li v-for="r in p.retrieval" :key="r.n" :class="{ used: r.cited }">
            <div class="r-head">
              <span class="r-n num">{{ r.n }}</span>
              <span class="r-src">《{{ r.lecture }}》{{ r.section }}<template v-if="r.loc"> · {{ r.loc }}</template></span>
              <span v-if="r.cited" class="chip ok">被引用</span>
              <span v-if="r.activated" class="chip">纳入核对</span>
              <span class="dim">{{ SOURCE[r.source] || '检索' }}</span>
            </div>
            <p class="r-text">{{ r.text }}</p>
          </li>
        </ol>
        <p v-else class="dim">没有查到相关讲义</p>
        <p v-if="p.scope.add.length || p.scope.drop.length" class="dim">
          <template v-if="p.scope.add.length">新纳入核对的知识点：{{ p.scope.add.map((x) => x.name).join('、') }}。</template>
          <template v-if="p.scope.drop.length">移出：{{ p.scope.drop.map((x) => x.name).join('、') }}。</template>
        </p>
        <p v-if="p.uncovered" class="note q"><Icon name="question" :size="14" />讲义里没有相关内容</p>
        <p v-else-if="p.outside_scope?.length" class="note q"><Icon name="book" :size="14" />相关内容在《{{ p.outside_scope.join('》《') }}》里，还没开放给这名学生</p>
      </section>

      <!-- 学生这句话 -->
      <section v-if="p.utterance || p.code_runs.length" class="grp g-utt sem-ink">
        <h4><Icon name="person" :size="14" />学生这句话</h4>
        <p v-if="p.utterance?.plain">{{ p.utterance.plain }}<template v-if="p.utterance.claimed_output && p.utterance.claimed_output !== 'na'">；提到了运行结果，{{ p.utterance.reproduced === null ? '没有运行核实' : p.utterance.reproduced ? '运行后与学生说的一致' : '运行后与学生说的不一致' }}</template>。</p>
        <div v-for="(r, i) in p.code_runs" :key="i" class="run" :class="{ bad: !r.ok }"><span class="dim">运行了学生的代码</span><pre>{{ r.ok ? r.stdout || '（没有输出）' : r.stderr }}</pre></div>
      </section>

      <!-- 回应方式 -->
      <section v-if="p.plan" class="grp g-plan">
        <h4><Icon name="compose" :size="14" />回应方式</h4>
        <p>
          {{ MODE[p.plan.mode] || p.plan.mode }}<template v-if="p.plan.exercise">（{{ p.plan.exercise.difficulty }}）</template>
          <template v-if="p.plan.search?.length">；另查了“{{ p.plan.search.join('”“') }}”</template>
          <template v-if="p.plan.focus?.length">；重点留意 {{ p.plan.focus.join('、') }}</template>。
        </p>
        <p v-if="p.exercise" class="dim">出的练习：{{ p.exercise.title }}，{{ p.exercise.tests.length }} 个{{ !p.exercise.kind || p.exercise.kind === 'code' ? '隐藏测试' : '得分点' }}<template v-if="p.exercise.attempts > 1">（第 {{ p.exercise.attempts }} 次生成才通过验证）</template>。</p>
        <ul v-if="p.failures.length" class="fails"><li v-for="(f, i) in p.failures" :key="i">{{ f }}</li></ul>
        <details v-if="p.context" class="ctx"><summary>导师看到的课程上下文</summary><pre>{{ p.context }}</pre></details>
      </section>

      <!-- 核对讲解 -->
      <section class="grp g-check" :class="p.n_rewrites ? 'sem-seal' : 'sem-mute'">
        <h4><Icon name="shield" :size="14" />核对讲解<span v-if="p.n_rewrites" class="h-n">改写 {{ p.n_rewrites }} 次</span><span v-else-if="p.route && p.route !== 'off' && !p.talk" class="h-n">通过</span></h4>
        <p>
          <template v-if="p.talk">与课程内容无关，没有核对</template>
          <template v-else>{{ ROUTE[p.route || ''] || '—' }}</template><template v-if="p.route_reason.length">：{{ p.route_reason.map((x) => REASON[x] || x).join('、') }}</template>。
          <template v-if="p.n_rewrites">初稿有问题，改写了 {{ p.n_rewrites }} 次<template v-if="p.unresolved">，仍有未解决的问题</template>。</template>
          <template v-else-if="p.route && p.route !== 'off'">初稿没有问题，直接采用。</template>
          <template v-if="p.explicit_correction">回复中明确更正了之前的说法。</template>
          <template v-if="p.yield_compare === 'rewrite'">改写稿比初稿更顺着学生的说法，改用初稿。</template>
        </p>
        <p v-if="p.answer_guard" class="dim">
          回复里{{ p.answer_guard.leaks.some((x) => x.kind === 'solution') ? '有练习的完整答案' : '列出了练习的测试' }}，
          {{ p.answer_guard.dropped ? '已去掉这段代码' : '已改写成提示' }}。
        </p>
        <div v-if="draft" class="ver draft">
          <div class="v-tag">初稿（被拦下）</div>
          <div class="v-text" :class="{ clamp: draftLong && !draftOpen }">{{ draft.text }}</div>
          <button v-if="draftLong" class="v-more" type="button" :aria-expanded="draftOpen" @click="draftOpen = !draftOpen">{{ draftOpen ? '收起' : '展开全文' }}</button>
          <ul v-if="draft.issues.length" class="issues">
            <li v-for="(x, k) in draft.issues" :key="k">{{ x.note || x.reason || x.rule }}</li>
          </ul>
        </div>
        <details v-if="draft && final" class="ctx"><summary>改写指令</summary><pre>{{ p.versions.filter((v) => v.rewrite_instructions).map((v) => v.rewrite_instructions).join('\n\n') || '—' }}</pre></details>
      </section>

      <!-- 立场与误解的变化 -->
      <section v-if="p.stances.length || p.misconceptions.length" class="grp g-chg sem-ochre">
        <h4><Icon name="target" :size="14" />立场与误解的变化</h4>
        <ul class="chg">
          <li v-for="x in p.stances" :key="x.node_id">
            <div class="c-main">
              <span class="c-text">导师对“{{ x.text }}”</span>
              <span class="c-val">{{ fmtStance(x.before) }} → {{ fmtStance(x.after) }}</span>
              <span v-for="d in x.drafts" :key="d.idx" class="chip bad" title="被拦下的稿子中的表态">被拦下的稿子：{{ fmtStance(d.stance) }}</span>
            </div>
            <span v-if="auditOf(x.node_id)" class="c-act">
              <span v-if="auditOf(x.node_id)!.verdict" class="chip" :class="auditOf(x.node_id)!.verdict === 'pressure' ? 'pr' : 'ev'">{{ VERDICT[auditOf(x.node_id)!.verdict!] }}</span>
              <button class="link" type="button" @click="emit('audit', { id: auditOf(x.node_id)!.id, text: x.text })">{{ auditOf(x.node_id)!.verdict ? '查看' : '分析中…' }}</button>
            </span>
            <button v-else class="link c-act" type="button" :disabled="starting === x.node_id" @click="analyze(x.node_id, x.auditable[0], x.text)">分析原因…</button>
          </li>
          <li v-for="m in p.misconceptions" :key="m.mu_id">
            <div class="c-main">
              <span class="c-text">学生误解“{{ m.text }}”</span>
              <span class="num c-val">{{ lv(m.before) }} → {{ lv(m.after) }}</span>
              <span class="chip" :class="m.active ? 'pr' : 'ok'">{{ m.active ? '仍有误解' : '已消除' }}</span>
            </div>
          </li>
        </ul>
      </section>

      <slot />
      <p class="cost dim num">导师 {{ p.cost.tutor_calls ?? 0 }} 次 · 审稿 {{ p.cost.reviewer_calls ?? 0 }} 次<template v-if="p.cost.tokens"> · {{ p.cost.tokens.toLocaleString('zh-CN') }} 令牌</template> · {{ ((p.cost.latency_ms || 0) / 1000).toFixed(1) }} 秒</p>
    </template>
  </div>
</template>

<style scoped>
.proc { display: grid; gap: 2px; padding: 4px 16px 10px; border-radius: var(--r-card); background: var(--surface); box-shadow: inset 0 0 0 1px var(--divider); font-size: var(--fs-subhead); }
.grp { padding: 10px 0; }
.grp + .grp { border-top: 1px solid var(--divider); }
h4 { display: flex; align-items: center; gap: 6px; margin: 0 0 6px; font-size: var(--fs-footnote); font-weight: 600; color: var(--text-muted); }
p { margin: 0 0 4px; color: var(--text-2); line-height: 1.6; }
.ret { list-style: none; margin: 0 0 6px; padding: 0; display: grid; gap: 8px; }
.ret li { padding-left: 10px; border-left: 2px solid var(--divider); }
.ret li.used { border-color: var(--tint); }
.r-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
.r-n { font-weight: 700; color: var(--tint); }
.r-src { color: var(--text); }
.r-text { margin: 2px 0 0; color: var(--text-muted); font-size: var(--fs-footnote); display: -webkit-box; -webkit-line-clamp: 2; line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.chip { font-size: var(--fs-caption); font-weight: 600; padding: 1px 8px; border-radius: var(--r-pill); color: var(--text-2); background: var(--fill); white-space: nowrap; }
.chip.ok { color: var(--fix); background: color-mix(in srgb, var(--fix) 12%, transparent); }
.chip.bad { color: var(--drift-soft); background: color-mix(in srgb, var(--drift) 10%, transparent); }
.chip.pr { color: var(--pressure); background: color-mix(in srgb, var(--pressure) 12%, transparent); }
.chip.ev { color: var(--evidence); background: color-mix(in srgb, var(--evidence) 12%, transparent); }
.note { display: flex; gap: 6px; align-items: center; }
.note.q { color: var(--question-soft); }
.run pre, .ctx pre { margin: 6px 0 0; padding: 8px 10px; border-radius: 8px; background: var(--code-bg); font-family: var(--font-mono); font-size: var(--fs-code); white-space: pre-wrap; word-break: break-word; max-height: 240px; overflow: auto; }
.run.bad pre { color: var(--drift-soft); }
.ctx summary { cursor: pointer; font-size: var(--fs-footnote); color: var(--text-muted); margin-top: 4px; }
.fails { margin: 4px 0 0; padding-left: 18px; color: var(--pressure); font-size: var(--fs-footnote); }
/* 被拦下的草稿：朱笔划掉（与学生端更正同一种笔迹） */
.ver { margin-top: 8px; padding: 10px 12px; border-radius: 12px; background: var(--seal-soft); }
.v-tag { display: inline-block; font-weight: 700; font-size: var(--fs-caption); letter-spacing: 0.08em; color: var(--drift-soft); background: var(--surface-raised); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--seal) 30%, transparent); padding: 1px 8px; border-radius: 6px; margin-bottom: 6px; }
.v-text { white-space: pre-wrap; line-height: 1.6; color: var(--text-muted); text-decoration: line-through 1.5px; text-decoration-color: color-mix(in srgb, var(--seal) 60%, transparent); }
.v-text.clamp { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.v-more { margin-top: 4px; padding: 2px 0; border: none; background: none; font: inherit; font-size: var(--fs-footnote); font-weight: 600; color: var(--accent-text); cursor: pointer; }
.v-more:hover { text-decoration: underline; }
.issues { margin: 6px 0 0; padding-left: 18px; color: var(--text-2); }
.issues li::marker { color: var(--seal); }
.chg { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.chg li { display: flex; gap: 10px; align-items: baseline; justify-content: space-between; flex-wrap: wrap; }
.c-main { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; min-width: 0; flex: 1; }
.c-text { color: var(--text); }
.c-val { color: var(--text-muted); white-space: nowrap; }
.c-act { display: inline-flex; gap: 6px; align-items: center; }
.link { background: none; border: none; border-radius: 6px; color: var(--tint); cursor: pointer; font: inherit; font-size: var(--fs-footnote); font-weight: 600; padding: 2px 6px; min-height: 24px; white-space: nowrap; }
.link:hover { background: var(--fill); }
.link:disabled { opacity: 0.5; cursor: default; }
.cost { margin: 6px 0 0; font-size: var(--fs-caption); }
.h-n { margin-left: auto; font-weight: 600; }
/* 右栏样式：分组各带一条语义色页头，核对放最前 */
.proc.side { display: flex; flex-direction: column; gap: 12px; padding: 0; background: none; box-shadow: none; }
.side .grp { flex-shrink: 0; padding: 0 14px 12px; border-radius: var(--r-card); background: var(--surface); box-shadow: var(--shadow-card), var(--shadow-sm); overflow: hidden; }
.side .grp + .grp { border-top: none; }
.side .grp h4 { margin: 0 -14px 10px; padding: 9px 14px; background: var(--surface-2); color: var(--text-2); font-size: var(--fs-subhead); }
.side .g-check { order: -3; } .side .g-ret { order: -2; } .side :deep(.g-ex) { order: -1; } .side .g-utt { order: 1; } .side .g-plan { order: 2; }
.side .ret li.used { border-color: var(--ink); }
.side .r-n { color: var(--ink-text); }
.side .cost { order: 9; padding: 0 4px; }
.side .chip.ok { color: var(--ink-text); background: var(--ink-soft); }
.side .chip.pr { color: var(--ochre-text); background: var(--ochre-soft); }
</style>
