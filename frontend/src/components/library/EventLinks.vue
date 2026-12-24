<script setup lang="ts">
import type { Event } from '@/models/Event'
import { formatDate } from '@/utils/format'

defineProps<{
  events: Event[]
  title: (event: Event) => string
  subtitle?: (event: Event) => string
}>()
</script>

<template>
  <p v-if="!events.length" class="py-2 text-sm text-gray-500 dark:text-gray-400">Aucun concert enregistré.</p>
  <ul v-else class="-mx-2">
    <li v-for="event in events" :key="event.id">
      <router-link :to="`/event/${event.id}`"
        class="grid touch:min-h-11 content-center gap-x-4 rounded-lg px-2 py-2 text-sm transition-colors hover:bg-gray-100 active:bg-gray-100 dark:hover:bg-gray-800 dark:active:bg-gray-800 sm:grid-cols-[6.5rem_minmax(0,3fr)_minmax(0,2fr)]">
        <span class="text-xs text-gray-500 dark:text-gray-400 sm:text-sm">
          {{ formatDate(event.event_date) }}<span v-if="event.festival" class="sm:hidden"> · {{ event.festival.name }}</span>
        </span>
        <span class="line-clamp-2">{{ title(event) }}</span>
        <span class="truncate text-gray-500 dark:text-gray-400">
          {{ subtitle?.(event) }}<span v-if="event.festival" class="hidden sm:inline">{{ subtitle ? ' · ' : '' }}{{ event.festival.name }}</span>
        </span>
      </router-link>
    </li>
  </ul>
</template>
