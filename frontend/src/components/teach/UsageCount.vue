<script setup lang="ts">
// 用在哪些课程（第 12 轮 U12-03，DOC-07 5.20 第 5.2 节）：一行计数，如“导师 · 12 门课　审稿 · 12 门课”；
// 全部在用的课程都用它时写“全部课程”，只有一门时直接写课程名，一门也没有写“未使用”。点开是按角色分组的课程列表，课程名可点。
// 模型与体检的“使用中”、教师账号的“任教课程”共用。
import { computed } from 'vue'
import Icon from '@/components/Icon.vue'
import PopOver from '@/components/PopOver.vue'

interface Item { id: number; name: string }
// popOnly 的一组（如已归档的课程）不进计数，只在弹出列表最后列出；只有这一组时才写进按钮（W12-04）
interface Part { label?: string; items: Item[]; popOnly?: boolean }
const props = defineProps<{ parts: Part[]; total?: number; to: (id: number) => string; label: string; empty?: string }>()
const listed = computed(() => props.parts.filter((p) => p.items.length))
const shown = computed(() => (listed.value.some((p) => !p.popOnly) ? listed.value.filter((p) => !p.popOnly) : listed.value))
const word = (p: { items: Item[] }) => (props.total && props.total > 1 && p.items.length >= props.total ? '全部课程' : p.items.length === 1 ? p.items[0].name : `${p.items.length} 门课`)
</script>

<template>
  <span v-if="!shown.length" class="none">{{ empty || '未使用' }}</span>
  <PopOver v-else :label="label" :width="300">
    <template #trigger="{ attrs }">
      <button class="uc" type="button" v-bind="attrs" data-test="usage">
        <span v-for="(p, i) in shown" :key="i" class="part"><template v-if="p.label"><span class="lab">{{ p.label }}</span> · </template>{{ word(p) }}<Icon v-if="i === shown.length - 1" name="chevron-down" :size="12" /></span>
      </button>
    </template>
    <template #default>
      <div class="uc-pop">
        <section v-for="(p, i) in listed" :key="i">
          <div class="pop-title">{{ p.label ? `${p.label}（${p.items.length}）` : `${p.items.length} 门课` }}</div>
          <RouterLink v-for="c in p.items" :key="c.id" class="pop-mi" :to="to(c.id)">{{ c.name }}</RouterLink>
        </section>
      </div>
    </template>
  </PopOver>
</template>

<style scoped>
.none { color: var(--text-muted); }
.uc { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 0 14px; min-height: 30px; padding: 0 8px; margin-left: -8px; max-width: 100%; border: none; border-radius: 8px; background: transparent; color: var(--text); font: inherit; cursor: pointer; text-align: left; transition: background var(--dur-fast); }
.uc:hover, .uc[aria-expanded='true'] { background: var(--fill); }
.uc .ico { color: var(--text-muted); flex-shrink: 0; margin-left: 6px; vertical-align: -1px; }
.part { white-space: nowrap; }
.lab { color: var(--text-muted); }
.uc-pop { max-height: 360px; overflow-y: auto; }
.uc-pop section + section { margin-top: 4px; border-top: 1px solid var(--divider); padding-top: 2px; }
</style>
