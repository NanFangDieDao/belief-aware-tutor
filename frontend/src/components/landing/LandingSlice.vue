<script setup lang="ts">
// 落地页三段介绍里的界面切片（第 12 轮 U12-05）：不是图标加三行字，而是一小块真实界面。
// import：上传讲义 → 进度走完 → 章节和知识点一行行出现；practice：随时问、练一练卡片选中答案；
// insights：学情里的常见误解条形与薄弱章节。滚动到时只播一次（shown 由页面给），“减少动态效果”时直接是终态。
defineProps<{ kind: 'import' | 'practice' | 'insights'; shown: boolean }>()
const CHAPTERS = [
  { n: '3.1', t: '冒泡排序与插入排序', k: 4 },
  { n: '3.2', t: '归并排序', k: 3 },
  { n: '3.3', t: '快速排序', k: 5 },
  { n: '3.4', t: '排序的稳定性', k: 2 },
]
const MUS = [
  { t: '以为快速排序总是 O(n log n)', v: 1 },
  { t: '把稳定排序理解成“不改变数组”', v: 0.62 },
  { t: '归并排序不需要额外空间', v: 0.38 },
]
</script>

<template>
  <div class="slice" :class="[kind, { in: shown }]" aria-hidden="true">
    <template v-if="kind === 'import'">
      <div class="file">
        <span class="badge">PDF</span>
        <div class="f-main">
          <div class="f-name">第 3 章 排序.pdf</div>
          <div class="track"><span class="fill" /></div>
        </div>
        <span class="f-state"><span class="busy">正在整理</span><span class="done">已整理</span></span>
      </div>
      <ol class="chapters">
        <li v-for="(c, i) in CHAPTERS" :key="c.n" :style="{ '--d': `${900 + i * 160}ms` }">
          <span class="c-n">{{ c.n }}</span><span class="c-t">{{ c.t }}</span><span class="c-k">{{ c.k }} 个知识点</span>
        </li>
      </ol>
    </template>

    <template v-else-if="kind === 'practice'">
      <div class="ask">讲完了，能出道题练一下吗？</div>
      <div class="card">
        <div class="card-head"><span class="tag">练一练</span><span class="where">线性代数 · 第 2 节</span></div>
        <p class="q">n 阶方阵 A 可逆，下面哪一条一定成立？</p>
        <ul class="opts">
          <li><b>A</b>det A = 0</li>
          <li class="right"><b>B</b>det A ≠ 0<span class="tick">答对了</span></li>
          <li><b>C</b>A 的秩小于 n</li>
          <li><b>D</b>A 有一个特征值是 0</li>
        </ul>
      </div>
    </template>

    <template v-else>
      <div class="ins">
        <div class="ins-head">常见误解</div>
        <ul class="bars">
          <li v-for="(m, i) in MUS" :key="m.t" :style="{ '--v': m.v, '--d': `${200 + i * 140}ms` }">
            <span class="b-t">{{ m.t }}</span><span class="b-track"><span class="b-fill" /></span>
          </li>
        </ul>
        <div class="ins-head second">薄弱章节</div>
        <ul class="weak">
          <li><span>3.3 快速排序</span><span class="pill">仍有误解</span></li>
          <li><span>3.4 排序的稳定性</span><span class="pill muted">练习通过率偏低</span></li>
        </ul>
      </div>
    </template>
  </div>
</template>

<style scoped>
.slice { width: 100%; max-width: 480px; padding: 20px; border-radius: var(--r-panel); background: var(--surface); box-shadow: var(--shadow-float); font-size: var(--fs-subhead); }

/* 讲义导入：进度条走完，章节一行行出现 */
.file { display: flex; align-items: center; gap: 12px; padding-bottom: 14px; border-bottom: 1px solid var(--divider); }
.badge { width: 38px; height: 38px; border-radius: 10px; display: grid; place-items: center; flex-shrink: 0; background: var(--surface-2); box-shadow: inset 0 0 0 1px var(--border); color: var(--text-2); font-weight: 700; font-size: var(--fs-caption); }
.f-main { flex: 1; min-width: 0; display: grid; gap: 7px; }
.f-name { font-weight: 600; }
.track { height: 5px; border-radius: 3px; background: var(--fill); overflow: hidden; }
.fill { display: block; height: 100%; background: var(--tint); transform-origin: left; transform: scaleX(0.04); transition: transform 0.9s var(--ease-out) 0.1s; }
.in .fill { transform: scaleX(1); }
.f-state { position: relative; font-size: var(--fs-caption); color: var(--text-muted); min-width: 4em; text-align: right; }
.f-state .done { position: absolute; right: 0; opacity: 0; color: var(--accent-text); font-weight: 600; transition: opacity 0.3s var(--ease) 1s; }
.f-state .busy { transition: opacity 0.3s var(--ease) 1s; }
.in .f-state .done { opacity: 1; } .in .f-state .busy { opacity: 0; }
.chapters { list-style: none; margin: 10px 0 0; padding: 0; display: grid; }
.chapters li { display: grid; grid-template-columns: 36px minmax(0, 1fr) auto; gap: 8px; align-items: center; min-height: 40px; opacity: 0; transform: translateY(8px); transition: opacity 0.4s var(--ease-out) var(--d), transform 0.5s var(--spring-soft) var(--d); }
.chapters li + li { border-top: 1px solid var(--divider); }
.in .chapters li { opacity: 1; transform: none; }
.c-n { color: var(--text-muted); font-variant-numeric: tabular-nums; }
.c-t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.c-k { color: var(--text-muted); font-size: var(--fs-caption); font-variant-numeric: tabular-nums; }

/* 练一练：提问气泡 + 练习卡片，选中正确答案 */
.ask { justify-self: end; width: fit-content; margin: 0 0 12px auto; max-width: 80%; padding: 8px 13px; border-radius: 16px 16px 6px 16px; background: var(--bubble-me); color: var(--on-bubble-me); }
.card { padding: 14px 16px; border-radius: var(--r-card); background: var(--surface-2); box-shadow: inset 0 0 0 1px var(--border); }
.card-head { display: flex; align-items: center; gap: 8px; }
.tag { height: 22px; padding: 0 9px; display: inline-flex; align-items: center; border-radius: var(--r-pill); background: var(--tint); color: var(--on-tint); font-size: var(--fs-caption); font-weight: 700; }
.where { color: var(--text-muted); font-size: var(--fs-caption); }
.q { margin: 10px 0 10px; font-weight: 600; color: var(--text); }
.opts { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; }
.opts li { display: flex; align-items: center; gap: 10px; min-height: 36px; padding: 0 12px; border-radius: 10px; background: var(--surface); box-shadow: inset 0 0 0 1px var(--border); transition: box-shadow 0.3s var(--ease) 0.9s, background 0.3s var(--ease) 0.9s; }
.opts b { width: 18px; color: var(--text-muted); font-weight: 700; }
.in .opts li.right { background: var(--tint-soft); box-shadow: inset 0 0 0 1.5px var(--tint); }
.tick { margin-left: auto; font-size: var(--fs-caption); font-weight: 700; color: var(--accent-text); opacity: 0; transform: translateX(-6px); transition: opacity 0.3s var(--ease) 1.2s, transform 0.45s var(--spring) 1.2s; }
.in .tick { opacity: 1; transform: none; }

/* 学情：常见误解条形长出来，薄弱章节两行 */
.ins-head { font-size: var(--fs-caption); font-weight: 700; color: var(--text-muted); margin-bottom: 8px; }
.ins-head.second { margin-top: 18px; }
.bars { list-style: none; margin: 0; padding: 0; display: grid; gap: 12px; }
.bars li { display: grid; gap: 5px; }
.b-t { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.b-track { height: 8px; border-radius: 4px; background: var(--fill); overflow: hidden; }
.b-fill { display: block; height: 100%; width: calc(var(--v) * 100%); border-radius: 4px; background: var(--series-1); transform-origin: left; transform: scaleX(0); transition: transform 0.9s var(--ease-out) var(--d); }
.in .b-fill { transform: scaleX(1); }
.weak { list-style: none; margin: 0; padding: 0; }
.weak li { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 40px; }
.weak li + li { border-top: 1px solid var(--divider); }

@media (prefers-reduced-motion: reduce) {
  .fill, .f-state .done, .f-state .busy, .chapters li, .opts li, .tick, .b-fill { transition: none; }
}
</style>
