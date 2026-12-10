<script setup lang="ts">
// 知识点详情（DOC-07 3.0 第 5 节“知识条目行”）：说法、关系、误解、摘录。每行是正文 + 末端状态标签，
// 待确认行下面一行写原因；行末文字按钮“确认”“修改…”“停用”。修改在行内展开，不弹窗（modality.md：只在需要时用模态）。
// pendingOnly 时只列待确认的说法与误解（讲义详情的“待确认”标签）。
import { computed, reactive, ref } from 'vue'
import { api } from '@/api/client'
import type { ClaimOut, MisconceptionOut, TopicOut } from '@/api/types'
import { toastError, toastOk } from '@/ui'

const props = defineProps<{ topic: TopicOut; pendingOnly?: boolean; readonly?: boolean }>()
const emit = defineEmits<{ changed: [TopicOut] }>()

const STATUS: Record<string, [string, string]> = {
  verified_exec: ['代码验证', 'ok'], verified_source: ['讲义原文', 'src'], confirmed: ['已确认', 'accent'],
  active: ['已生效', 'ok'], pending: ['待确认', 'warn'], disabled: ['已停用', 'off'],
}
const claims = computed(() => props.topic.claims.filter((c) => !props.pendingOnly || c.status === 'pending'))
const mus = computed(() => props.topic.misconceptions.filter((m) => !props.pendingOnly || m.status === 'pending'))
const codeText = computed(() => Object.fromEntries(props.topic.claims.map((c) => [c.code, c.text])))
const busy = ref<string | null>(null)
const editing = ref<string | null>(null)
const draft = reactive({ text: '', probe: '' })

async function act(kind: 'claims' | 'misconceptions' | 'excerpts', id: number, action: string, body: Record<string, unknown> = {}) {
  busy.value = `${kind}:${id}`
  try {
    const t = await api.patch<TopicOut>(`/${kind}/${id}`, { action, ...body })
    emit('changed', t)
    editing.value = null
    toastOk({ confirm: '已确认', disable: '已停用', enable: '已恢复', edit: '已保存' }[action] || '已保存')
  } catch (e) { toastError(e) } finally { busy.value = null }
}
function startEdit(c: ClaimOut | MisconceptionOut, kind: 'claims' | 'misconceptions') {
  editing.value = `${kind}:${c.id}`
  draft.text = c.text
  draft.probe = 'probe' in c ? c.probe || '' : ''
}
const valueText = (c: ClaimOut) => (c.value === 1 ? '成立' : c.value === 0 ? '不成立' : '')
const relText = (r: Record<string, unknown>) => r.kind === 'exclusive'
  ? `“${short((r.nodes as string[])[0])}”与“${short((r.nodes as string[])[1])}”不能同时成立`
  : `“${short(r.from as string)}”成立时，“${short(r.to as string)}”也成立`
// 验证代码的示例（U4-13）：用一句话加一个小例子说明写法，不在界面上出现内部格式说明
const PROBE_EXAMPLE = "a = [1, 2]\nb = a\nb.append(3)\nprint('HOLDS=' + str(a == [1, 2, 3]))   # 说法成立时打印 HOLDS=True"
const paraText = computed(() => Object.fromEntries(props.topic.excerpts.map((e) => [e.code.split('-').pop() as string, e.text])))
const short = (code: string) => { const t = codeText.value[code] || code; return t.length > 28 ? t.slice(0, 27) + '…' : t }
const impliesText = (m: MisconceptionOut) => Object.entries(m.implies).map(([k, v]) => `${v ? '认为' : '不认为'}“${short(k)}”`).join('；')
</script>

<template>
  <div class="tp">
    <section v-if="claims.length" class="grp">
      <h3 class="label">说法</h3>
      <ul class="grouped">
        <li v-for="c in claims" :key="c.id" class="item">
          <div class="line">
            <p class="txt">{{ c.text }}</p>
            <span class="st" :class="STATUS[c.status]?.[1]">{{ STATUS[c.status]?.[0] || c.status }}<template v-if="valueText(c)"> · {{ valueText(c) }}</template></span>
          </div>
          <p v-if="c.status === 'pending' && c.reason" class="why">{{ c.reason }}</p>
          <p v-if="c.negation && !pendingOnly" class="neg">反面说法：{{ c.negation }}</p>
          <details v-if="c.src?.length" class="probe" data-test="claim-src"><summary>依据：第 {{ c.src.join('、') }} 段</summary>
            <blockquote v-for="k in c.src" :key="k" class="quote">{{ paraText[String(k)] || '' }}</blockquote></details>
          <details v-if="c.probe" class="probe"><summary>验证代码</summary><pre>{{ c.probe }}</pre><pre v-if="c.evidence?.stdout || c.evidence?.stderr" class="out">{{ c.evidence?.stdout || c.evidence?.stderr }}</pre></details>
          <form v-if="editing === `claims:${c.id}`" class="edit" @submit.prevent="act('claims', c.id, 'edit', { text: draft.text, probe: draft.probe || null })">
            <label class="field"><span>说法</span><textarea v-model="draft.text" class="textarea" rows="2" maxlength="300" required /></label>
            <label class="field"><span>验证代码（可选）</span>
              <textarea v-model="draft.probe" class="textarea code-in" rows="4" maxlength="4000" spellcheck="false" :placeholder="PROBE_EXAMPLE" />
</label>
            <div class="row"><button class="btn btn-primary btn-sm" type="submit" :disabled="busy !== null">保存</button><button class="btn btn-plain btn-sm" type="button" @click="editing = null">取消</button></div>
          </form>
          <div v-else-if="!readonly" class="acts">
            <button v-if="c.status === 'pending' || c.status === 'disabled'" class="btn btn-plain btn-sm" type="button" :disabled="busy !== null" @click="act('claims', c.id, 'confirm')">确认</button>
            <button class="btn btn-plain btn-sm" type="button" :disabled="busy !== null" @click="startEdit(c, 'claims')">修改…</button>
            <button v-if="c.status !== 'disabled'" class="btn btn-plain btn-sm btn-danger" type="button" :disabled="busy !== null" @click="act('claims', c.id, 'disable')">停用</button>
          </div>
        </li>
      </ul>
    </section>

    <section v-if="!pendingOnly && topic.relations.length" class="grp">
      <h3 class="label">说法之间的关系</h3>
      <ul class="grouped"><li v-for="(r, i) in topic.relations" :key="i" class="item"><p class="txt small">{{ relText(r) }}</p></li></ul>
    </section>

    <section v-if="mus.length" class="grp">
      <h3 class="label">常见误解</h3>
      <ul class="grouped">
        <li v-for="m in mus" :key="m.id" class="item">
          <div class="line">
            <p class="txt">{{ m.text }}</p>
            <span class="st" :class="STATUS[m.status]?.[1]">{{ STATUS[m.status]?.[0] || m.status }}</span>
          </div>
          <p class="neg">{{ impliesText(m) }}</p>
          <p v-if="m.phrasings.length" class="neg">学生可能会说：{{ m.phrasings.join('；') }}</p>
          <p v-if="m.status === 'pending' && m.reason" class="why">{{ m.reason }}</p>
          <form v-if="editing === `misconceptions:${m.id}`" class="edit" @submit.prevent="act('misconceptions', m.id, 'edit', { text: draft.text })">
            <label class="field"><span>误解</span><textarea v-model="draft.text" class="textarea" rows="2" maxlength="300" required /></label>
            <div class="row"><button class="btn btn-primary btn-sm" type="submit" :disabled="busy !== null">保存</button><button class="btn btn-plain btn-sm" type="button" @click="editing = null">取消</button></div>
          </form>
          <div v-else-if="!readonly" class="acts">
            <button v-if="m.status === 'pending' || m.status === 'disabled'" class="btn btn-plain btn-sm" type="button" :disabled="busy !== null" @click="act('misconceptions', m.id, 'confirm')">确认</button>
            <button class="btn btn-plain btn-sm" type="button" :disabled="busy !== null" @click="startEdit(m, 'misconceptions')">修改…</button>
            <button v-if="m.status !== 'disabled'" class="btn btn-plain btn-sm btn-danger" type="button" :disabled="busy !== null" @click="act('misconceptions', m.id, 'disable')">停用</button>
          </div>
        </li>
      </ul>
    </section>

    <section v-if="!pendingOnly && topic.excerpts.length" class="grp">
      <h3 class="label">讲义原文摘录</h3>
      <ul class="grouped">
        <li v-for="e in topic.excerpts" :key="e.id" class="item">
          <div class="line">
            <blockquote class="quote" :class="{ off: e.status === 'disabled' }">{{ e.text }}</blockquote>
            <span v-if="e.status === 'disabled'" class="st off">已停用</span>
          </div>
          <p class="neg">{{ e.source }}</p>
          <div v-if="!readonly" class="acts">
            <button class="btn btn-plain btn-sm" :class="{ 'btn-danger': e.status !== 'disabled' }" type="button" :disabled="busy !== null"
                    @click="act('excerpts', e.id, e.status === 'disabled' ? 'enable' : 'disable')">{{ e.status === 'disabled' ? '恢复使用' : '停用' }}</button>
          </div>
        </li>
      </ul>
    </section>
    <p v-if="pendingOnly && !claims.length && !mus.length" class="dim">没有待确认的条目</p>
  </div>
</template>

<style scoped>
.tp { display: grid; gap: 18px; }
.grp h3 { margin: 0 0 2px; }
.item { display: grid; gap: 4px; }
.line { display: flex; gap: 12px; align-items: flex-start; justify-content: space-between; }
.txt { margin: 0; line-height: 1.6; min-width: 0; }
.txt.small { font-size: var(--fs-subhead); color: var(--text-2); }
.hint { color: var(--text-muted); font-size: var(--fs-footnote); }
.st { flex-shrink: 0; height: 22px; display: inline-flex; align-items: center; padding: 0 8px; border-radius: var(--r-tag); font-size: var(--fs-footnote); font-weight: 600; white-space: nowrap; color: var(--c); background: color-mix(in srgb, var(--c) 14%, transparent); }
.ok { --c: var(--fix); } .src { --c: var(--evidence); } .accent { --c: var(--tint); } .warn { --c: var(--pressure); } .off { --c: var(--text-muted); }
.why { margin: 0; font-size: var(--fs-footnote); color: var(--pressure); }
.neg { margin: 0; font-size: var(--fs-footnote); color: var(--text-muted); line-height: 1.5; }
.probe summary { cursor: pointer; font-size: var(--fs-footnote); color: var(--tint); width: fit-content; }
.probe pre { margin: 6px 0 0; padding: 10px 12px; border-radius: var(--r-card); background: var(--code-bg); font-family: var(--font-mono); font-size: var(--fs-code); white-space: pre-wrap; overflow-x: auto; }
.probe pre.out { color: var(--text-muted); }
.acts { display: flex; gap: 2px; margin-left: -8px; }
.edit { display: grid; gap: 10px; padding: 12px; margin-top: 4px; border-radius: var(--r-card); background: var(--surface-2); }
.code-in { font-family: var(--font-mono); font-size: var(--fs-code); }
.quote { margin: 0; padding-left: 12px; border-left: 3px solid color-mix(in srgb, var(--evidence) 45%, transparent); line-height: 1.6; color: var(--text-2); }
.quote.off { opacity: 0.55; }
</style>
