<template>
  <div class="page nf">
    <div class="glass panel rise">
      <div class="label">404</div>
      <h1>页面不存在</h1>
      <p class="muted">链接可能已失效。</p>
      <RouterLink class="btn btn-ghost" to="/">回到首页</RouterLink>
    </div>
  </div>
</template>

<style scoped>
.nf { display: grid; place-items: center; min-height: 70vh; }
.nf .panel { text-align: center; padding: 40px 48px; display: grid; gap: 10px; justify-items: center; }
</style>
