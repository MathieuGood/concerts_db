<script setup lang="ts">
import { computed } from 'vue'
import LinkedText from './LinkedText.vue'
import MediaGallery from './MediaGallery.vue'
import { festivalName, formatDate, personName } from '@/utils/format'
import { hasPosition } from '@/models/Position'
import type { Event } from '@/models/Event'
import type { Media, MediaPending } from '@/models/Media'
import type { Ask } from '@/composables/useAsk'

const props = defineProps<{ event: Event; editable?: boolean; ask: Ask }>()
const pending = defineModel<MediaPending>('mediaPending', { default: null })
const emit = defineEmits<{ mediaChange: [change: (media: Media[]) => Media[]] }>()

const artists = computed(() => props.event.concerts.map((c) => c.artist?.name).filter(Boolean) as string[])
// One artist per line is the most striking, as long as they all fit on the screen
const stacked = computed(() => artists.value.length <= 4)

const place = computed(() => {
  const { venue } = props.event
  return [venue?.name, venue?.city?.name, venue?.city?.country?.name].filter(Boolean).join(', ')
})
const context = computed(() =>
  // The name is already the title when there is no artist
  [props.event.festival && festivalName(props.event.festival), artists.value.length ? props.event.name : null]
    .filter(Boolean).join(' · '),
)
const detailedConcerts = computed(() => props.event.concerts.filter((c) => c.i_played || c.comments || c.setlist))
</script>

<template>
  <article class="space-y-8">
    <header>
      <p class="font-medium text-primary first-letter:uppercase">
        <time :datetime="event.event_date">{{ formatDate(event.event_date, { dateStyle: 'full' }) }}</time>
      </p>
      <h1
        class="mt-2 font-bold tracking-tight leading-tight break-words"
        :class="stacked ? 'text-3xl sm:text-4xl' : 'text-xl sm:text-2xl'"
      >
        <template v-if="stacked && artists.length">
          <span v-for="(artist, i) in artists" :key="i" class="block">{{ artist }}</span>
        </template>
        <template v-else>{{ artists.join(', ') || event.name || 'Sans artiste' }}</template>
      </h1>
      <p class="mt-3 text-lg text-gray-600 dark:text-gray-300">{{ place }}</p>
      <p v-if="event.venue && hasPosition(event.venue)" class="mt-1 text-sm">
        <RouterLink :to="{ path: '/map', query: { salle: event.venue_id } }" class="inline-flex items-center gap-1.5 text-primary hover:underline touch:min-h-11">
          <i class="pi pi-map-marker text-xs!" aria-hidden="true" />{{ event.venue.address ?? 'Voir sur la carte' }}
        </RouterLink>
      </p>
      <p v-if="context" class="mt-1 text-sm text-gray-500 dark:text-gray-400">{{ context }}</p>
    </header>

    <LinkedText v-if="event.comments" :text="event.comments" class="text-gray-700 dark:text-gray-300" />

    <section v-for="concert in detailedConcerts" :key="concert.id" class="space-y-2">
      <h2 class="font-semibold">
        {{ concert.artist?.name ?? 'Sans artiste' }}
        <span v-if="concert.i_played" class="ml-1.5 text-sm font-medium text-primary whitespace-nowrap">
          <i class="pi pi-microphone text-xs!" aria-hidden="true" /> J'ai joué
        </span>
      </h2>
      <LinkedText v-if="concert.comments" :text="concert.comments" class="text-sm text-gray-600 dark:text-gray-400" />
      <p v-if="concert.setlist" class="text-sm text-gray-600 dark:text-gray-400 whitespace-pre-line break-words">{{ concert.setlist }}</p>
    </section>

    <section v-if="event.attendees?.length">
      <h2 class="font-semibold">Avec</h2>
      <p class="mt-1 text-gray-600 dark:text-gray-300">{{ event.attendees.map(personName).join(', ') }}</p>
    </section>

    <MediaGallery v-model:pending="pending" :event-id="event.id" :media="event.media ?? []" :editable="editable" :ask="ask" @change="emit('mediaChange', $event)" />
  </article>
</template>
