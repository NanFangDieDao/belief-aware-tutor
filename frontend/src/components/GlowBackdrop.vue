<template>
  <!-- 背景光晕（DOC-07 2.3）：两角各一个大径向渐变，22–26 秒缓慢漂移，不承载信息 -->
  <div class="backdrop" aria-hidden="true">
    <div class="glow a" />
    <div class="glow b" />
    <div class="grain" />
  </div>
</template>

<style scoped>
.backdrop { position: fixed; inset: 0; z-index: 0; overflow: hidden; pointer-events: none; }
.glow { position: absolute; width: 68vmax; height: 68vmax; border-radius: 50%; filter: blur(40px); }
.a { top: -34vmax; left: -26vmax; background: radial-gradient(circle, rgba(94, 234, 212, 0.26) 0%, rgba(94, 234, 212, 0.06) 42%, transparent 68%); animation: drift-a 24s ease-in-out infinite; }
.b { bottom: -38vmax; right: -28vmax; background: radial-gradient(circle, rgba(167, 139, 250, 0.28) 0%, rgba(167, 139, 250, 0.07) 42%, transparent 68%); animation: drift-b 26s ease-in-out infinite; }
.grain {
  position: absolute; inset: 0; opacity: 0.5;
  background-image: radial-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px);
  background-size: 3px 3px;
  mask-image: linear-gradient(180deg, rgba(0, 0, 0, 0.9), rgba(0, 0, 0, 0.3));
}
</style>
