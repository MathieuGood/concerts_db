<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import Menu from 'primevue/menu'
import type { MenuItem } from 'primevue/menuitem'
import { useAuth } from '@/composables/useAuth'
import { useNavigation } from '@/composables/useNavigation'
import { useTheme } from '@/composables/useTheme'

const router = useRouter()
const { user, isAdmin, confirmLogout } = useAuth()
const { isDark, toggleTheme } = useTheme()
const { links, scrollToTop } = useNavigation()

const userMenu = ref<InstanceType<typeof Menu> | null>(null)
const userMenuItems = computed<MenuItem[]>(() => [
  { label: 'Profil', icon: 'pi pi-user', command: () => router.push('/profile') },
  ...(isAdmin.value
    ? [
        { label: 'Utilisateurs', icon: 'pi pi-users', command: () => router.push('/admin') },
        { label: 'Import et export', icon: 'pi pi-database', command: () => router.push('/import') },
      ]
    : []),
  {
    label: isDark.value ? 'Thème clair' : 'Thème sombre',
    icon: isDark.value ? 'pi pi-sun' : 'pi pi-moon',
    command: toggleTheme,
  },
  { separator: true },
  { label: 'Se déconnecter', icon: 'pi pi-sign-out', command: confirmLogout },
])
</script>

<template>
  <header
    class="sticky top-0 z-50 pt-[env(safe-area-inset-top)] bg-gray-50 dark:bg-gray-950 sm:bg-white/95 sm:dark:bg-gray-900/95 sm:backdrop-blur border-b border-gray-200/70 dark:border-gray-800"
  >
    <div class="max-w-4xl mx-auto px-4 h-14 flex items-center justify-between gap-4">
      <RouterLink to="/" class="font-logo text-xl text-primary py-2" @click="scrollToTop('/')">ConcertsDB</RouterLink>

      <nav aria-label="Navigation principale" class="hidden sm:flex items-center gap-1 mr-auto">
        <RouterLink
          v-for="link in links"
          :key="link.to"
          :to="link.to"
          :aria-current="link.isActive() ? 'page' : undefined"
          class="inline-flex items-center touch:min-h-11 px-3 py-2 rounded-lg text-sm font-medium transition-colors"
          :class="link.isActive()
            ? 'text-primary bg-primary/10'
            : 'text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-800'"
          @click="scrollToTop(link.to)"
        >
          {{ link.label }}
        </RouterLink>
      </nav>

      <div class="flex items-center gap-2">
        <template v-if="user">
          <!-- On phones, the profile page holds what the menu offers -->
          <Button
            class="sm:hidden!"
            icon="pi pi-user"
            rounded
            text
            severity="secondary"
            aria-label="Profil"
            @click="router.push('/profile')"
          />
          <Button
            class="max-sm:hidden!"
            icon="pi pi-plus"
            label="Nouveau concert"
            size="small"
            @click="router.push('/event/new')"
          />
          <Button
            class="max-sm:hidden!"
            icon="pi pi-user"
            rounded
            text
            severity="secondary"
            aria-label="Menu du compte"
            aria-haspopup="menu"
            aria-controls="user-menu"
            @click="userMenu?.toggle($event)"
          />
          <Menu id="user-menu" ref="userMenu" :model="userMenuItems" popup>
            <template #start>
              <p class="px-3 pt-2 pb-1 text-sm text-gray-500 dark:text-gray-400 truncate">
                {{ user.name || user.email }}
              </p>
            </template>
          </Menu>
        </template>
        <template v-else>
          <!-- Signed-in users find the theme in their menu or profile -->
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            rounded
            text
            severity="secondary"
            :aria-label="isDark ? 'Passer au thème clair' : 'Passer au thème sombre'"
            @click="toggleTheme"
          />
          <Button
            label="Connexion"
            size="small"
            outlined
            severity="secondary"
            @click="router.push('/login')"
          />
        </template>
      </div>
    </div>
  </header>
</template>
