<script setup lang="ts">
import AppHeader from '@/components/AppHeader.vue'
import AppTabBar from '@/components/AppTabBar.vue'
import Toast from 'primevue/toast'
import ConfirmDialog from 'primevue/confirmdialog'
import { getMe, isLoggedIn } from '@/services/authService'

// Public pages answer a dead token as if it were a guest: check it once, a 401 leads to the login page.
if (isLoggedIn()) getMe().catch(() => {})
</script>

<template>
  <div class="min-h-dvh bg-gray-50 dark:bg-gray-950 text-gray-900 dark:text-gray-100">
    <AppHeader />
    <main class="max-w-4xl mx-auto px-4 pt-5 sm:pt-8 pb-[calc(var(--tabbar-height)+2rem)]">
      <router-view />
    </main>
    <AppTabBar />
    <Toast position="bottom-right" />
    <ConfirmDialog :draggable="false" />
  </div>
</template>
