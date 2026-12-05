<script setup lang="ts">
// 学生边栏（DOC-07 4.0 第 5.1 节）：对话列表。顶部是“新对话”（紫色描边按钮）与“学习进度”入口，
// 下面按“今天、本周、更早”分组列出对话；当前对话持续高亮。
// 每行的“更多”菜单可重命名与归档；归档的对话在列表末尾的“已归档”里，可以恢复（可撤销的操作不必确认）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import Icon from './Icon.vue'
import { compact, toggleSidebar } from '@/composables/useShell'
import { useAuth } from '@/stores/auth'
import { useConversation } from '@/stores/conversation'
import { toastError } from '@/ui'
import { groupByAge } from '@/utils/cite'

const auth = useAuth()
const cv = useConversation()
const route = useRoute()
const router = useRouter()
const currentId = computed(() => (route.path.startsWith('/learn/c/') ? Number(route.params.cid) : null))
// 没发过消息的对话只在当前打开时显示（作为“新对话”）
const rows = computed(() => cv.list.filter((x) => x.n_turns > 0 || x.id === currentId.value))
const groups = computed(() => groupByAge(rows.value))
const menuFor = ref<number | null>(null)
const showArchived = ref(false)

onMounted(() => { if (!cv.listLoaded) cv.loadList().catch(toastError) })
function go() { if (compact.value) toggleSidebar(false) }
async function newChat() {
  go()
  try { router.push(`/learn/c/${await cv.ensureNew()}`) } catch (e) { toastError(e) }
}
function toggleMenu(id: number) {
  menuFor.value = menuFor.value === id ? null : id
  if (menuFor.value !== null) nextTick(() => document.querySelector<HTMLElement>('.row-menu [role="menuitem"]')?.focus())
}
const closeMenu = (e: Event) => { if (!(e.target as HTMLElement).closest?.('.row-menu, .more')) menuFor.value = null }
const onEsc = (e: KeyboardEvent) => { if (e.key === 'Escape' && menuFor.value !== null) { menuFor.value = null; e.stopPropagation() } }
onMounted(() => { document.addEventListener('pointerdown', closeMenu); document.addEventListener('keydown', onEsc, true) })
onBeforeUnmount(() => { document.removeEventListener('pointerdown', closeMenu); document.removeEventListener('keydown', onEsc, true) })

async function rename(id: number, title: string | null) {
  menuFor.value = null
  try {
    const r = await ElMessageBox.prompt('', '重命名对话', {
      inputValue: title || '', confirmButtonText: '重命名', cancelButtonText: '取消',
      inputValidator: (v: string) => (!!v.trim() && v.trim().length <= 40) || '标题为 1 至 40 个字',
    })
    await cv.rename(id, r.value.trim())
  } catch (e) { if (e !== 'cancel' && e !== 'close') toastError(e) }
}
async function archive(id: number) {
  menuFor.value = null
  try {
    await cv.archive(id, true)
    if (currentId.value === id) router.push('/learn')
  } catch (e) { toastError(e) }
}
async function toggleArchived() {
  showArchived.value = !showArchived.value
  if (showArchived.value) cv.loadArchived().catch(toastError)
}
async function restore(id: number) {
  try { await cv.archive(id, false) } catch (e) { toastError(e) }
}
const when = (ts: string) => {
  const d = new Date(ts)
  const today = new Date(); today.setHours(0, 0, 0, 0)
  return d >= today ? d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
    : d.toLocaleDateString('zh-CN', { month: 'numeric', day: 'numeric' })
}
</script>

<template>
  <nav class="sb" aria-label="对话">
    <div class="sb-panel">
      <div class="who">
        <span class="mark" aria-hidden="true"><Icon name="sparkle" :size="17" /></span>
        <span class="course">{{ auth.course?.name }}</span>
      </div>
      <div class="actions">
        <button class="btn btn-tinted new" type="button" @click="newChat"><Icon name="compose" :size="16" />新对话</button>
        <RouterLink to="/learn/progress" class="item" :class="{ on: route.path === '/learn/progress' }"
                    :aria-current="route.path === '/learn/progress' ? 'page' : undefined" @click="go">
          <Icon name="target" :size="18" /><span>学习进度</span>
        </RouterLink>
      </div>

      <div v-if="!cv.listLoaded" class="skel-rows" aria-hidden="true"><span v-for="i in 5" :key="i" class="skel" /></div>
      <p v-else-if="!rows.length" class="empty-note">还没有对话。点“新对话”开始，问什么都可以。</p>
      <section v-for="g in groups" :key="g.label" class="group" :aria-label="g.label">
        <div class="g-title">{{ g.label }}</div>
        <ul>
          <li v-for="c in g.items" :key="c.id" class="conv" :class="{ on: c.id === currentId }">
            <RouterLink :to="`/learn/c/${c.id}`" class="conv-link" :aria-current="c.id === currentId ? 'page' : undefined" @click="go">
              <span class="t">{{ c.title || '新对话' }}</span>
              <span class="when num">{{ when(c.last_active_at) }}</span>
            </RouterLink>
            <button class="more" type="button" :aria-label="`${c.title || '新对话'}：更多操作`" aria-haspopup="menu"
                    :aria-expanded="menuFor === c.id" @click="toggleMenu(c.id)"><Icon name="ellipsis" :size="18" /></button>
            <Transition name="menu">
              <div v-if="menuFor === c.id" class="row-menu glass" role="menu">
                <button type="button" role="menuitem" @click="rename(c.id, c.title)"><Icon name="pencil" :size="15" />重命名…</button>
                <button type="button" role="menuitem" @click="archive(c.id)"><Icon name="archive" :size="15" />归档</button>
              </div>
            </Transition>
          </li>
        </ul>
      </section>

      <div v-if="cv.listLoaded" class="arch">
        <button class="arch-toggle" type="button" :aria-expanded="showArchived" @click="toggleArchived">
          <Icon name="chevron-right" :size="14" :class="{ open: showArchived }" />已归档
        </button>
        <ul v-if="showArchived">
          <li v-if="!cv.archived.length" class="empty-note">没有归档的对话。</li>
          <li v-for="c in cv.archived" :key="c.id" class="conv archived">
            <RouterLink :to="`/learn/c/${c.id}`" class="conv-link" @click="go"><span class="t">{{ c.title || '新对话' }}</span></RouterLink>
            <button class="more" type="button" :aria-label="`恢复：${c.title || '新对话'}`" :title="'恢复到对话列表'" @click="restore(c.id)"><Icon name="restore" :size="16" /></button>
          </li>
        </ul>
      </div>
    </div>
  </nav>
</template>

<style scoped>
/* 学生侧栏：与教师侧栏同一外观（白色贴左、细描边）；“新对话”是紫色描边按钮 */
.sb { position: sticky; top: 0; height: 100vh; width: 264px; flex-shrink: 0; z-index: 30; background: var(--surface); border-right: 1px solid var(--border); }
.sb-panel { position: relative; height: 100%; overflow-y: auto; padding: 16px 12px; display: flex; flex-direction: column; }
.who { display: flex; align-items: center; gap: 10px; padding: 4px 8px 14px; }
.mark { width: 32px; height: 32px; border-radius: 9px; flex-shrink: 0; display: grid; place-items: center; background: var(--brand-grad); color: #fff; box-shadow: 0 4px 12px -4px rgba(124, 58, 237, 0.5); }
.course { display: block; min-width: 0; font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.actions { display: grid; gap: 4px; padding-bottom: 14px; margin-bottom: 12px; border-bottom: 1px solid var(--divider); }
.new { justify-content: flex-start; padding: 0 12px; min-height: 40px; margin-bottom: 4px; }
.item { display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 0 12px; border-radius: var(--r-input); color: var(--text-2); font-size: var(--fs-callout); font-weight: 500; text-decoration: none !important; transition: background var(--dur-fast), color var(--dur-fast); }
.item .ico { color: var(--text-muted); }
.item:hover { background: var(--surface-2); color: var(--text); }
.item.on { background: var(--tint-soft); color: var(--tint); font-weight: 600; }
.item.on .ico { color: var(--tint); }
.group + .group { margin-top: 14px; }
.g-title { font-size: var(--fs-caption); font-weight: 600; color: var(--text-muted); padding: 0 12px 6px; letter-spacing: 0.02em; }
ul { list-style: none; margin: 0; padding: 0; }
.conv { position: relative; display: flex; align-items: center; border-radius: var(--r-input); transition: background var(--dur-fast); }
.conv:hover { background: var(--surface-2); }
.conv.on { background: var(--tint-soft); }
.conv.on::before { content: ''; position: absolute; left: 0; top: 9px; bottom: 9px; width: 3px; border-radius: 0 3px 3px 0; background: var(--brand-grad); }
.conv-link { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 8px; min-height: 38px; padding: 8px 4px 8px 12px; color: var(--text-2); text-decoration: none !important; font-size: var(--fs-subhead); }
.conv.on .conv-link { color: var(--tint); font-weight: 600; }
.t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.when { font-size: var(--fs-caption); color: var(--text-muted); flex-shrink: 0; }
.more { width: 30px; height: 30px; margin-right: 4px; display: grid; place-items: center; border: none; border-radius: 6px; background: transparent; color: var(--text-muted); cursor: pointer; opacity: 0; transition: opacity var(--dur-fast), background var(--dur-fast); }
.conv:hover .more, .conv.on .more, .more:focus-visible, .more[aria-expanded='true'], .archived .more { opacity: 1; }
.more:hover { background: var(--fill); color: var(--text); }
@media (hover: none) { .more { opacity: 1; } }
.row-menu { position: absolute; right: 4px; top: calc(100% - 2px); z-index: 5; display: grid; min-width: 148px; padding: 4px; border-radius: 10px; background: var(--surface); }
.row-menu button { display: flex; align-items: center; gap: 8px; min-height: 34px; padding: 0 10px; border: none; border-radius: 6px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-subhead); cursor: pointer; text-align: left; }
.row-menu button:hover, .row-menu button:focus-visible { background: var(--tint-soft); color: var(--tint); outline: none; }
.menu-enter-active { transition: opacity var(--dur) var(--ease), transform var(--dur) var(--ease-out); transform-origin: top right; }
.menu-leave-active { transition: opacity 0.12s var(--ease); }
.menu-enter-from { opacity: 0; transform: translateY(-4px) scale(0.97); }
.menu-leave-to { opacity: 0; }
.empty-note { padding: 6px 12px; font-size: var(--fs-subhead); color: var(--text-muted); }
.skel-rows { padding: 0 12px; }
.arch { margin-top: auto; padding-top: 16px; }
.arch-toggle { display: flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 12px; border: none; background: transparent; color: var(--text-muted); font: inherit; font-size: var(--fs-footnote); font-weight: 600; cursor: pointer; border-radius: 6px; }
.arch-toggle:hover { background: var(--surface-2); }
.arch-toggle .ico { transition: transform var(--dur) var(--ease); }
.arch-toggle .ico.open { transform: rotate(90deg); }
.archived .conv-link { color: var(--text-muted); }
@media (pointer: coarse) { .conv-link, .item, .new { min-height: 44px; } .more { width: 40px; height: 40px; } }
@media (max-width: 900px) { .sb { position: fixed; left: 0; top: 0; bottom: 0; height: auto; z-index: 60; box-shadow: var(--shadow-xl); } }
</style>
