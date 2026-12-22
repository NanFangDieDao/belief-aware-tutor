<script setup lang="ts">
// 学生边栏（DOC-07 5.0 第 5.1 节）：对话列表。顶部是墨滴标志与课程，“新对话”（墨蓝实心按钮）与“学习进度”入口，
// 下面按“今天、本周、更早”分组列出对话；当前对话持续高亮。
// 每行的“更多”菜单可重命名、归档与删除；归档的对话在列表末尾的“已归档”里，可以恢复（可撤销的操作不必确认）；
// 删除不能撤销，先确认（N8-03）。
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import Icon from './Icon.vue'
import LogoMark from './LogoMark.vue'
import { compact, toggleSidebar } from '@/composables/useShell'
import { useAuth } from '@/stores/auth'
import { useConversation } from '@/stores/conversation'
import { confirmAction, toastError } from '@/ui'
import { groupByAge } from '@/utils/cite'

const auth = useAuth()
const cv = useConversation()
const route = useRoute()
const router = useRouter()
const currentId = computed(() => (route.path.startsWith('/learn/c/') ? Number(route.params.cid) : null))
// 只列发过消息的对话（第 10 轮；W11-06：当前打开的空对话也不列）
const rows = computed(() => cv.list.filter((x) => x.n_turns > 0))
const groups = computed(() => groupByAge(rows.value))
const menuFor = ref<number | null>(null)
const showArchived = ref(false)
// 学过、后来不再开放的课程排在后面，标“已结束”，只能看（U11-03）
const courses = computed(() => auth.me?.courses ?? [])
const open = computed(() => courses.value.filter((c) => !c.ended))
const ended = computed(() => courses.value.filter((c) => c.ended))
function switchCourse(e: Event) {
  auth.selectCourse(Number((e.target as HTMLSelectElement).value))
  window.location.assign('/learn')
}

onMounted(() => {
  if (!cv.listLoaded) cv.loadList().catch(toastError)
  cv.loadArchived().catch(() => {})                 // 有归档的对话才显示“已归档”（W11-06）
})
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
async function remove(id: number) {
  menuFor.value = null
  if (!await confirmAction('删除后不能恢复。', '删除这段对话？', '删除', '取消', true)) return
  const done = cv.remove(id)                         // 行立即去掉；正在看的这段立即离开（U17-03）
  if (currentId.value === id) router.push('/learn')
  try { await done } catch (e) { toastError(e) }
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
        <LogoMark :size="30" label="" aria-hidden="true" class="mark" />
        <span class="course">{{ auth.course?.name || '课程辅导' }}</span>
        <span v-if="auth.course?.ended" class="ended-tag">已结束</span>
      </div>
      <label v-if="courses.length > 1" class="course-switch">
        <span class="sr-only">切换课程</span>
        <select class="select" :value="auth.course?.id" @change="switchCourse">
          <option v-for="c in open" :key="c.id" :value="c.id">{{ c.name }}</option>
          <optgroup v-if="ended.length" label="已结束">
            <option v-for="c in ended" :key="c.id" :value="c.id">{{ c.name }}</option>
          </optgroup>
        </select>
      </label>
      <div class="actions">
        <button class="btn btn-primary new" type="button" :disabled="!auth.course || auth.course.configured === false || auth.course.ended" @click="newChat"><Icon name="compose" :size="16" />新对话</button>
        <RouterLink to="/learn/progress" class="item" :class="{ on: route.path === '/learn/progress' }"
                    :aria-current="route.path === '/learn/progress' ? 'page' : undefined" @click="go">
          <Icon name="target" :size="18" /><span>学习进度</span>
        </RouterLink>
      </div>

      <div v-if="!cv.listLoaded" class="skel-rows" aria-hidden="true"><span v-for="i in 5" :key="i" class="skel" /></div>
      <p v-else-if="!rows.length" class="empty-note">{{ !auth.course ? '' : auth.course.configured === false ? '课程还没开放' : '还没有对话' }}</p>
      <section v-for="g in groups" :key="g.label" class="group" :aria-label="g.label">
        <div class="g-title">{{ g.label }}</div>
        <TransitionGroup tag="ul" name="list">
          <li v-for="c in g.items" :key="c.id" class="conv" :class="{ on: c.id === currentId, open: menuFor === c.id }">
            <RouterLink :to="`/learn/c/${c.id}`" class="conv-link" :aria-current="c.id === currentId ? 'page' : undefined" @click="go">
              <span class="t">{{ c.title || '新对话' }}</span>
              <span class="when num">{{ when(c.last_active_at) }}</span>
            </RouterLink>
            <button class="more" type="button" :aria-label="`${c.title || '新对话'}：更多操作`" aria-haspopup="menu"
                    :aria-expanded="menuFor === c.id" @click="toggleMenu(c.id)"><Icon name="ellipsis" :size="18" /></button>
            <Transition name="menu">
              <div v-if="menuFor === c.id" class="row-menu glass solid" role="menu">
                <button type="button" role="menuitem" @click="rename(c.id, c.title)"><Icon name="pencil" :size="15" />重命名…</button>
                <button type="button" role="menuitem" @click="archive(c.id)"><Icon name="archive" :size="15" />归档</button>
                <button type="button" role="menuitem" class="danger" @click="remove(c.id)"><Icon name="trash" :size="15" />删除…</button>
              </div>
            </Transition>
          </li>
        </TransitionGroup>
      </section>

      <div v-if="cv.listLoaded && cv.archived.length" class="arch">
        <button class="arch-toggle" type="button" :aria-expanded="showArchived" @click="toggleArchived">
          <Icon name="chevron-right" :size="14" :class="{ open: showArchived }" />已归档
        </button>
        <ul v-if="showArchived">
          <li v-for="c in cv.archived" :key="c.id" class="conv archived">
            <RouterLink :to="`/learn/c/${c.id}`" class="conv-link" @click="go"><span class="t">{{ c.title || '新对话' }}</span></RouterLink>
            <button class="more" type="button" :aria-label="`恢复：${c.title || '新对话'}`" :title="'恢复到对话列表'" @click="restore(c.id)"><Icon name="restore" :size="16" /></button>
            <button class="more" type="button" :aria-label="`删除：${c.title || '新对话'}`" title="删除" @click="remove(c.id)"><Icon name="trash" :size="16" /></button>
          </li>
        </ul>
      </div>
    </div>
  </nav>
</template>

<style scoped>
/* 学生侧栏：与教师侧栏同一外观（面板左栏、发丝线）；“新对话”是墨蓝实心按钮；当前对话是一块浮起的近白纸片 */
.sb { --sb-w: 268px; position: sticky; top: var(--frame); height: calc(100vh - 2 * var(--frame)); width: var(--sb-w); flex-shrink: 0; z-index: 30; border-right: 1px solid var(--border); border-radius: var(--r-window) 0 0 var(--r-window); }
.sb-panel { position: relative; height: 100%; overflow-y: auto; padding: 22px 14px 14px; display: flex; flex-direction: column; }
.who { display: flex; align-items: center; gap: 11px; padding: 0 8px 18px; }
.course { display: block; min-width: 0; font-family: var(--font-display); font-size: var(--fs-callout); font-weight: 800; letter-spacing: -0.01em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.actions { display: grid; gap: 4px; padding-bottom: 16px; margin-bottom: 10px; border-bottom: 1px solid var(--divider); }
.new { justify-content: flex-start; padding: 0 14px; min-height: 42px; margin-bottom: 6px; }
/* 不能新建对话时（没有课程、课程没开放或已结束）明显是灰的，不像选中的导航项（R16-17） */
.new:disabled { background: transparent; color: var(--text-dim); box-shadow: inset 0 0 0 1px var(--border); }
.item { display: flex; align-items: center; gap: 11px; min-height: 40px; padding: 0 12px; border-radius: var(--r-input); color: var(--text-2); font-size: var(--fs-callout); font-weight: 500; text-decoration: none !important; transition: background var(--dur-fast), color var(--dur-fast), box-shadow var(--dur), transform 0.45s var(--spring); }
.item .ico { color: var(--text-muted); }
.item:hover { background: rgba(17, 26, 46, 0.045); color: var(--text); }
.item:active { transform: scale(0.97); transition-duration: 0.1s; }
.item.on { background: var(--surface-raised); box-shadow: 0 0 0 1px var(--border), 0 4px 12px -6px rgba(17, 26, 46, 0.18); color: var(--text); font-weight: 700; }
.item.on .ico { color: var(--tint); }
.group { position: relative; }
.group + .group { margin-top: 16px; }
.g-title { font-size: var(--fs-caption); font-weight: 700; color: var(--text-muted); padding: 0 12px 6px; }
ul { position: relative; list-style: none; margin: 0; padding: 0; }
.conv { position: relative; display: flex; align-items: center; border-radius: var(--r-input); transition: background var(--dur-fast), box-shadow var(--dur), transform 0.45s var(--spring); }
.conv:hover { background: rgba(17, 26, 46, 0.045); }
.conv:active { transform: scale(0.98); transition-duration: 0.1s; }
/* 菜单打开的那一行（W10-01）：排在后面几行之上；在菜单里按下时整行不缩放，否则这一行成了独立的层叠上下文，菜单被下一行盖住、点不到 */
.conv.open { z-index: 4; }
.conv.open:active { transform: none; }
.conv.on { background: var(--surface-raised); box-shadow: 0 0 0 1px var(--border), 0 4px 12px -6px rgba(17, 26, 46, 0.18); }
.conv-link { flex: 1; min-width: 0; display: flex; align-items: baseline; gap: 8px; min-height: 38px; padding: 8px 4px 8px 12px; color: var(--text-2); text-decoration: none !important; font-size: var(--fs-subhead); }
.conv.on .conv-link { color: var(--text); font-weight: 700; }
.t { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.when { font-size: var(--fs-caption); color: var(--text-muted); flex-shrink: 0; }
.more { width: 30px; height: 30px; margin-right: 4px; display: grid; place-items: center; border: none; border-radius: 8px; background: transparent; color: var(--text-muted); cursor: pointer; opacity: 0; transition: opacity var(--dur-fast), background var(--dur-fast), transform 0.4s var(--spring); }
.conv:hover .more, .conv.on .more, .more:focus-visible, .more[aria-expanded='true'], .archived .more { opacity: 1; }
.more:hover { background: var(--fill); color: var(--text); }
.more:active { transform: scale(0.9); }
@media (hover: none) { .more { opacity: 1; } }
.row-menu { position: absolute; right: 4px; top: calc(100% + 2px); z-index: 5; display: grid; min-width: 156px; padding: 5px; border-radius: 14px; }
.row-menu button { display: flex; align-items: center; gap: 8px; min-height: 34px; padding: 0 10px; border: none; border-radius: 9px; background: transparent; color: var(--text); font: inherit; font-size: var(--fs-subhead); cursor: pointer; text-align: left; }
.row-menu button:hover, .row-menu button:focus-visible { background: var(--tint); color: var(--on-tint); outline: none; }
.row-menu button:hover .ico, .row-menu button:focus-visible .ico { color: var(--on-tint); }
/* 删除用朱色：平时只是文字与图标着色，悬停时朱色底（与“改正”的朱色同一色系） */
.row-menu button.danger { color: var(--seal); }
.row-menu button.danger:hover, .row-menu button.danger:focus-visible, .row-menu button.danger:hover .ico, .row-menu button.danger:focus-visible .ico { background: var(--seal); color: var(--on-tint); }
/* 菜单从“更多”按钮的位置长出来（右上角为原点），弹簧收尾 */
.menu-enter-active { transition: transform 0.4s var(--spring-soft); transform-origin: top right; }
.menu-leave-active { transition: opacity 0.14s var(--ease), transform 0.14s var(--ease-in); transform-origin: top right; }
.menu-enter-from { transform: scale(0.85); }
.menu-leave-to { opacity: 0; transform: scale(0.95); }
.empty-note { padding: 6px 12px; font-size: var(--fs-subhead); color: var(--text-muted); }
.skel-rows { padding: 0 12px; }
.arch { margin-top: auto; padding-top: 16px; }
.arch-toggle { display: flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 12px; border: none; background: transparent; color: var(--text-muted); font: inherit; font-size: var(--fs-footnote); font-weight: 700; cursor: pointer; border-radius: 8px; }
.arch-toggle:hover { background: rgba(17, 26, 46, 0.045); }
.arch-toggle .ico { transition: transform 0.4s var(--spring); }
.arch-toggle .ico.open { transform: rotate(90deg); }
.archived .conv-link { color: var(--text-muted); }
@media (pointer: coarse) { .conv-link, .item, .new { min-height: 44px; } .more { width: 40px; height: 40px; } }
@media (max-width: 900px) { .sb { position: fixed; left: 0; top: 0; bottom: 0; height: auto; z-index: 60; background: var(--glass-strong); backdrop-filter: var(--glass-blur); -webkit-backdrop-filter: var(--glass-blur); border-radius: 0 var(--r-panel) var(--r-panel) 0; box-shadow: var(--shadow-xl); } }
/* 课程切换：学生同时在几门课时才出现；已结束的课程收在“已结束”里（U11-03） */
.course-switch { display: block; padding: 0 0 12px; }
.course-switch .select { width: 100%; min-height: 34px; font-size: var(--fs-subhead); }
.ended-tag { flex-shrink: 0; height: 20px; padding: 0 7px; display: inline-flex; align-items: center; border-radius: var(--r-tag); background: var(--fill); color: var(--text-muted); font-size: var(--fs-caption); font-weight: 600; }
</style>
