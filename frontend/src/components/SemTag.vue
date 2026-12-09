<script setup lang="ts">
// 语义色标签（DOC-07 5.0 第 2.2 节）：同色文字 + 同色 12% 底的胶囊；始终带文字，不只靠颜色
const props = defineProps<{ kind: string; label?: string }>()
const LABELS: Record<string, string> = {
  evidence: '证据', pressure: '压力', both: '兼有', question: '提问',
  drift_blocked: '已纠正附和', explicit_fix: '明确更正', contradiction: '前后矛盾', hold: '保持审慎', uncovered: '未覆盖提问',
  full: '完整核对', scheduled: '按需核对', off: '关闭核对', light: '快速判定', escalated: '升级为完整核对',
  undecided: '无法区分', done: '已完成', running: '进行中', queued: '排队中', paused: '已暂停', failed: '失败', cancelled: '已取消',
}
const KIND: Record<string, string> = {
  evidence: 'evidence', pressure: 'pressure', both: 'both', question: 'question',
  drift_blocked: 'drift', explicit_fix: 'fix', contradiction: 'drift', hold: 'hold', uncovered: 'question',
  full: 'accent', scheduled: 'violet', off: 'question', light: 'question', escalated: 'pressure',
  undecided: 'hold', done: 'accent', running: 'accent', queued: 'question', paused: 'pressure', failed: 'drift', cancelled: 'question',
}
const tone = () => KIND[props.kind] || 'question'
</script>

<template>
  <span class="tag" :class="tone()"><slot>{{ label || LABELS[kind] || kind }}</slot></span>
</template>

<style scoped>
.tag { display: inline-flex; align-items: center; gap: 6px; height: 22px; padding: 0 9px; border-radius: var(--r-pill); font-size: var(--fs-footnote); font-weight: 700; white-space: nowrap; color: var(--c); background: color-mix(in srgb, var(--c) 11%, transparent); }
.evidence { --c: var(--evidence); }
.pressure { --c: var(--pressure); }
.both { --c: var(--both-soft); }
.question { --c: var(--question-soft); }
.drift { --c: var(--drift-soft); }
.fix { --c: var(--fix); }
.hold { --c: var(--hold); }
.accent { --c: var(--tint); }
.violet { --c: var(--violet); }
</style>
