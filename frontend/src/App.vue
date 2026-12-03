<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import AppHeader from '@/components/AppHeader.vue'
import GlowBackdrop from '@/components/GlowBackdrop.vue'

const route = useRoute()
const bare = computed(() => route.path === '/login' || !route.matched.length)
</script>

<template>
  <GlowBackdrop />
  <AppHeader v-if="!bare" />
  <main id="main">
    <RouterView v-slot="{ Component, route: r }">
      <Transition name="page" mode="out-in">
        <component :is="Component" :key="r.path" />
      </Transition>
    </RouterView>
  </main>
</template>

<style>
#app { position: relative; min-height: 100vh; }
.page-enter-active { transition: opacity 0.45s var(--ease), transform 0.45s var(--ease); }
.page-leave-active { transition: opacity 0.18s ease; }
.page-enter-from { opacity: 0; transform: translateY(10px); }
.page-leave-to { opacity: 0; }
</style>
