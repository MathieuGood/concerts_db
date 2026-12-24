<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAuth } from '@/composables/useAuth'
import { useNavigation } from '@/composables/useNavigation'

const route = useRoute()
const { user } = useAuth()
const { links, scrollToTop } = useNavigation()

const [concerts, library, stats] = links

const account = computed(() =>
  user.value
    ? { to: '/profile', label: 'Profil', icon: 'pi pi-user', isActive: () => ['/profile', '/admin', '/import'].includes(route.path) }
    : { to: '/login', label: 'Connexion', icon: 'pi pi-sign-in', isActive: () => route.path === '/login' },
)
</script>

<template>
  <nav
    aria-label="Navigation principale"
    class="sm:hidden fixed bottom-0 inset-x-0 z-40 h-(--tabbar-height) pb-[env(safe-area-inset-bottom)] flex bg-white/95 dark:bg-gray-900/95 backdrop-blur border-t border-gray-200/70 dark:border-gray-800"
  >
    <template v-for="tab in [concerts, library, null, stats, account]" :key="tab?.to ?? 'new'">
      <RouterLink
        v-if="tab"
        :to="tab.to"
        :aria-current="tab.isActive() ? 'page' : undefined"
        class="flex-1 min-w-0 flex flex-col items-center justify-center gap-1 text-[11px] font-medium"
        :class="tab.isActive() ? 'text-primary' : 'text-gray-500 dark:text-gray-400'"
        @click="scrollToTop(tab.to)"
      >
        <i :class="tab.icon" class="text-lg!" aria-hidden="true" />
        {{ tab.label }}
      </RouterLink>
      <div v-else-if="user" class="flex-1 flex items-center justify-center">
        <RouterLink
          to="/event/new"
          aria-label="Nouveau concert"
          class="size-12 rounded-full bg-primary text-primary-contrast flex items-center justify-center shadow-md active:scale-95 transition-transform"
        >
          <i class="pi pi-plus text-lg!" aria-hidden="true" />
        </RouterLink>
      </div>
    </template>
  </nav>
</template>
