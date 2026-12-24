<script setup lang="ts">
import { computed } from 'vue'
import { useAuth } from '@/composables/useAuth'

const { user } = useAuth()

const sections = [
  { label: 'Artistes', icon: 'pi-star', to: '/artists', description: 'Tous les artistes vus sur scène' },
  { label: 'Salles', icon: 'pi-building', to: '/venues', description: 'Les lieux et leurs concerts' },
  { label: 'Villes', icon: 'pi-map-marker', to: '/cities', description: 'Les villes visitées pour un concert' },
  { label: 'Pays', icon: 'pi-globe', to: '/countries', description: 'Les pays visités pour un concert' },
  { label: 'Festivals', icon: 'pi-ticket', to: '/festivals', description: 'Les festivals, édition par édition' },
  { label: 'Personnes', icon: 'pi-users', to: '/attendees', description: 'Les amis qui vous accompagnaient', private: true },
]
const visibleSections = computed(() => sections.filter((s) => !s.private || user.value))
</script>

<template>
  <div class="space-y-4">
    <h1 class="flex min-h-11 items-center text-2xl font-semibold tracking-tight">Bibliothèque</h1>
    <ul class="divide-y divide-gray-100 overflow-hidden rounded-xl bg-white dark:divide-gray-800 dark:bg-gray-900">
      <li v-for="s in visibleSections" :key="s.to">
        <router-link :to="s.to"
          class="flex min-h-16 items-center gap-4 px-4 py-2.5 transition-colors hover:bg-gray-50 active:bg-gray-50 dark:hover:bg-gray-800/50 dark:active:bg-gray-800/50">
          <i class="pi text-primary" :class="s.icon" />
          <span class="min-w-0 flex-1">
            <span class="block font-medium">{{ s.label }}</span>
            <span class="block truncate text-sm text-gray-500 dark:text-gray-400">{{ s.description }}</span>
          </span>
          <i class="pi pi-chevron-right !text-xs text-gray-400" />
        </router-link>
      </li>
    </ul>
  </div>
</template>
