<script setup lang="ts">
// 提交记录（R16-05）：学生交卷后在对话里留一条记录，写练习名和结果，不用学生口吻。学生端、教师端对话记录共用。
// 更早的提交没有存练习名，写“提交了练习”。
import { computed } from 'vue'
import Icon from '@/components/Icon.vue'
import { resultWord } from '@/utils/practice'

const props = defineProps<{
  submission?: { kind?: string | null; passed: number; total: number; not_run?: boolean; title?: string | null } | null
  pending?: string | null      // 还在判分：只写练习名
  code?: boolean
}>()

const r = computed(() => (props.submission ? resultWord(props.submission.kind, props.submission.passed, props.submission.total) : null))
const title = computed(() => props.submission?.title || props.pending || '')
const icon = computed(() => (props.code ?? (!props.submission?.kind || props.submission.kind === 'code')) ? 'code' : 'pencil')
const aria = computed(() => {
  const head = title.value ? `提交了练习《${title.value}》` : '提交了练习'
  if (props.submission?.not_run) return `${head}，代码没能运行`
  if (!r.value) return `${head}，正在判分`
  return `${head}，${r.value.word}${r.value.frac ? ' ' + r.value.frac : ''}`
})
</script>

<template>
  <div class="rec" :aria-label="aria" role="note">
    <Icon :name="icon" :size="14" />
    <span class="t">{{ title ? `《${title}》` : '提交了练习' }}</span>
    <span class="sep" aria-hidden="true" />
    <span v-if="submission?.not_run" class="r bad">代码没能运行</span>
    <span v-else-if="r" class="r" :class="{ bad: !r.ok }">{{ r.word }}<b v-if="r.frac" class="num">{{ r.frac }}</b></span>
    <span v-else class="r wait">判分中</span>
  </div>
</template>

<style scoped>
.rec { display: inline-flex; align-items: center; gap: 8px; max-width: 100%; padding: 7px 14px; border-radius: var(--r-pill); font-size: var(--fs-subhead); color: var(--on-tint); background: var(--tint); box-shadow: var(--shadow-ink); }
.t { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.sep { width: 1px; height: 12px; background: currentColor; opacity: 0.3; flex: none; }
.r { flex: none; display: inline-flex; align-items: baseline; gap: 4px; font-weight: 500; opacity: 0.92; }
.r .num { font-weight: 600; }
.r.wait { opacity: 0.7; }
</style>
