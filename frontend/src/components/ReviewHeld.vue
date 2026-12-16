<script setup lang="ts">
// 一键处理里要教师定的两组（第 11 轮 R11-02、R11-03）：
// - 讲义这里可能写错了：原说法照讲义写，旁边是建议的写法；教师选按讲义、按建议改或停用，选完立即生效。
// - 这次没处理成：条目保持待确认，“再处理一次”只跑这几条。
// 不计入“先停用”，也不跟着“接受”生效。
import { reactive } from 'vue'
import type { ReviewItem } from '@/api/types'
import SourceQuote from '@/components/SourceQuote.vue'

defineProps<{ suspects: ReviewItem[]; retries: ReviewItem[]; busy: boolean }>()
const emit = defineEmits<{ decide: [ReviewItem, 'lecture' | 'suggested' | 'disable']; retry: [] }>()
const SAMPLE = 3
const all = reactive<Record<string, boolean>>({})
const cut = (key: string, xs: ReviewItem[]) => (all[key] ? xs : xs.slice(0, SAMPLE))
</script>

<template>
  <div class="held">
    <section v-if="suspects.length" class="grp suspect" data-test="review-group-suspect">
      <h4 class="gt"><span class="dot" />讲义这里可能写错了 <b class="num">{{ suspects.length }}</b></h4>
      <TransitionGroup tag="ul" name="it">
        <li v-for="x in cut('s', suspects)" :key="x.id">
          <p class="topic dim">{{ x.topic }}</p>
          <p class="txt">{{ x.before }}</p>
          <p v-if="x.text" class="sug"><span class="lbl">建议</span><ins>{{ x.text }}</ins></p>
          <p v-if="x.why || x.reason" class="note">{{ x.why || x.reason }}</p>
          <SourceQuote v-if="x.source?.length" :paras="x.source.map((p) => p.text)" />
          <div class="pick" role="group" :aria-label="`怎么处理：${x.before}`">
            <button class="btn btn-sm btn-plain" type="button" :disabled="busy" data-test="decide-lecture" @click="emit('decide', x, 'lecture')">按讲义</button>
            <button v-if="x.text" class="btn btn-sm btn-tinted" type="button" :disabled="busy" data-test="decide-suggested" @click="emit('decide', x, 'suggested')">按建议改</button>
            <button class="btn btn-sm btn-plain" type="button" :disabled="busy" data-test="decide-disable" @click="emit('decide', x, 'disable')">停用</button>
          </div>
        </li>
      </TransitionGroup>
      <button v-if="suspects.length > SAMPLE" class="more" type="button" @click="all.s = !all.s">{{ all.s ? '收起' : `其余 ${suspects.length - SAMPLE} 条` }}</button>
    </section>

    <section v-if="retries.length" class="grp retry" data-test="review-group-retry">
      <div class="gh">
        <h4 class="gt"><span class="dot" />这次没处理成 <b class="num">{{ retries.length }}</b></h4>
        <button class="btn btn-sm btn-tinted" type="button" :disabled="busy" data-test="review-retry" @click="emit('retry')">再处理一次</button>
      </div>
      <ul>
        <li v-for="x in cut('r', retries)" :key="x.id" class="row">
          <p class="topic dim">{{ x.topic }}<template v-if="x.kind === 'misconception'"> · 常见误解</template></p>
          <p class="txt">{{ x.before }}</p>
        </li>
      </ul>
      <button v-if="retries.length > SAMPLE" class="more" type="button" @click="all.r = !all.r">{{ all.r ? '收起' : `其余 ${retries.length - SAMPLE} 条` }}</button>
    </section>
  </div>
</template>

<style scoped>
.held { display: grid; gap: 14px; }
.grp { --c: var(--drift); animation: rise 0.5s var(--spring-soft) both; }
.grp.retry { --c: var(--text-muted); }
.gh { display: flex; align-items: center; gap: 10px; }
.gt { flex: 1; display: flex; align-items: center; gap: 8px; min-height: 32px; margin: 0; font-size: var(--fs-subhead); font-weight: 700; color: var(--c); }
.gt b { color: var(--text-muted); font-weight: 600; }
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--c); }
ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
li { display: grid; gap: 4px; padding: 10px 12px; border-radius: 12px; transition: background 0.2s var(--ease); }
li:hover { background: var(--fill); }
li.row { gap: 2px; padding: 6px 12px; }
.topic { margin: 0; font-size: var(--fs-footnote); }
.txt { margin: 0; line-height: 1.6; }
.sug { margin: 0; display: flex; gap: 8px; align-items: baseline; line-height: 1.6; }
.lbl { flex-shrink: 0; font-size: var(--fs-footnote); font-weight: 600; color: var(--c); }
ins { text-decoration: underline; text-decoration-color: color-mix(in srgb, var(--c) 45%, transparent); text-underline-offset: 3px; }
.note { margin: 0; font-size: var(--fs-footnote); color: var(--text-2); }
.pick { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
.more { margin: 2px 0 0 12px; padding: 0; border: none; background: none; font: inherit; font-size: var(--fs-footnote); font-weight: 600; color: var(--tint); cursor: pointer; width: fit-content; }
.more:hover { text-decoration: underline; }
.it-leave-active { transition: opacity 0.2s var(--ease), transform 0.3s var(--ease); }
.it-leave-to { opacity: 0; transform: translateX(8px); }
@keyframes rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) { .grp { animation: none; } .it-leave-active { transition: opacity 0.15s linear; } .it-leave-to { transform: none; } }
</style>
