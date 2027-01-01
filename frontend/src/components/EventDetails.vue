<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'
import LinkedText from './LinkedText.vue'
import MediaGallery from './MediaGallery.vue'
import { eventService } from '@/services/eventService'
import { festivalName, formatDate, ordinal, personName } from '@/utils/format'
import { hasPosition } from '@/models/Position'
import type { Event } from '@/models/Event'
import type { Media, MediaPending } from '@/models/Media'
import type { Ask } from '@/composables/useAsk'

// MapLibre is heavy: the page does not wait for it.
const MiniMap = defineAsyncComponent(() => import('./MiniMap.vue'))

const props = defineProps<{ event: Event; editable?: boolean; ask: Ask }>()
const pending = defineModel<MediaPending>('mediaPending', { default: null })
const emit = defineEmits<{ mediaChange: [change: (media: Media[]) => Media[]] }>()

const artists = computed(() => props.event.concerts.map((c) => c.artist?.name).filter(Boolean) as string[])
// One artist per line, as long as they all fit on the screen
const stacked = computed(() => artists.value.length <= 4)

const place = computed(() => {
  const { venue } = props.event
  // The address often ends with the city
  const { address } = venue ?? {}
  const city = [venue?.city?.name, venue?.city?.country?.name].filter(Boolean).join(', ')
  return address ? (address.includes(venue?.city?.name ?? '') ? address : `${address}, ${city}`) : city
})
const context = computed(() =>
  // The name is already the title when there is no artist
  [props.event.festival && festivalName(props.event.festival), artists.value.length ? props.event.name : null]
    .filter(Boolean).join(' · '),
)

const poster = computed(() => props.event.media?.find((m) => m.kind === 'poster' && m.type === 'image' && m.url))
const gallery = ref<InstanceType<typeof MediaGallery> | null>(null)

const mapPlace = computed(() => {
  const { venue } = props.event
  if (venue && hasPosition(venue)) return { position: venue, zoom: 14 }
  return venue?.city && hasPosition(venue.city) ? { position: venue.city, zoom: 10 } : null
})

// ── How many times each artist was seen ───────────────────────────────────────
const allEvents = shallowRef<Event[]>([])
onMounted(async () => {
  // Only an addition to the page: without it, the names are still there.
  try { allEvents.value = await eventService.getAll() } catch { /* nothing to show */ }
})
function rank(artistId: number) {
  const seen = allEvents.value
    .filter((e) => e.concerts.some((c) => c.artist_id === artistId))
    .sort((a, b) => a.event_date.localeCompare(b.event_date) || a.id - b.id)
  const at = seen.findIndex((e) => e.id === props.event.id)
  if (at < 0) return ''
  return seen.length === 1 ? 'Une seule fois' : `${ordinal(at + 1)} fois sur ${seen.length}`
}
</script>

<template>
  <article class="space-y-8">
    <!-- A ticket: what, then where under the perforation -->
    <div class="overflow-hidden rounded-2xl bg-white dark:bg-gray-900">
      <button v-if="poster" type="button" class="block w-full cursor-pointer -outline-offset-4!" aria-label="Voir l’affiche" @click="gallery?.open(poster.id)">
        <img :src="poster.url!" alt="" class="h-64 w-full object-cover object-top sm:h-80" />
      </button>

      <header class="px-5 py-5 sm:px-6">
        <p class="font-logo text-primary">
          <time :datetime="event.event_date">{{ formatDate(event.event_date, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) }}</time>
        </p>
        <h1
          class="mt-2 font-bold tracking-tight leading-tight break-words text-gray-900 dark:text-gray-100"
          :class="stacked ? 'text-3xl sm:text-4xl' : 'text-xl sm:text-2xl'"
        >
          <template v-if="stacked && artists.length">
            <span v-for="(artist, i) in artists" :key="i" class="block" :class="{ 'mt-1 text-xl sm:text-2xl font-semibold': i }">{{ artist }}</span>
          </template>
          <template v-else>{{ artists.join(', ') || event.name || 'Sans artiste' }}</template>
        </h1>
        <p v-if="context" class="mt-2 text-sm text-gray-500 dark:text-gray-400">{{ context }}</p>
      </header>

      <!-- The notches show the page behind the ticket -->
      <div class="relative mx-5 border-t-2 border-dashed border-gray-200 dark:border-gray-700" aria-hidden="true">
        <span class="absolute -top-3 -left-8 size-6 rounded-full bg-gray-50 dark:bg-gray-950" />
        <span class="absolute -top-3 -right-8 size-6 rounded-full bg-gray-50 dark:bg-gray-950" />
      </div>

      <component
        :is="mapPlace ? RouterLink : 'div'"
        :to="mapPlace ? { path: '/map', query: { salle: event.venue_id } } : undefined"
        class="block"
        :class="{ 'hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors -outline-offset-2!': mapPlace }"
      >
        <div class="flex items-center gap-3 px-5 py-4 sm:px-6">
          <div class="min-w-0 flex-1">
            <p class="font-semibold break-words">{{ event.venue?.name }}</p>
            <p class="text-sm text-gray-500 dark:text-gray-400">{{ place }}</p>
          </div>
          <span v-if="mapPlace" class="shrink-0 text-sm font-medium text-primary">Voir sur la carte</span>
        </div>
        <MiniMap v-if="mapPlace" :key="event.venue_id" v-bind="mapPlace" class="h-32 w-full bg-gray-100 dark:bg-gray-800" />
      </component>
    </div>

    <LinkedText v-if="event.comments" :text="event.comments" class="text-gray-700 dark:text-gray-300" />

    <section v-if="event.concerts.length">
      <h2 class="mb-2 font-semibold">{{ event.concerts.length > 1 ? 'Artistes' : 'Artiste' }}</h2>
      <ul class="divide-y divide-gray-100 overflow-hidden rounded-xl bg-white dark:divide-gray-800 dark:bg-gray-900">
        <li v-for="concert in event.concerts" :key="concert.id">
          <RouterLink
            :to="`/artists/${concert.artist_id}`"
            class="flex min-h-12 items-center gap-3 px-4 py-2 hover:bg-gray-50 dark:hover:bg-gray-800/50 -outline-offset-2! transition-colors"
          >
            <span class="min-w-0 flex-1 font-medium break-words">
              {{ concert.artist?.name ?? 'Sans artiste' }}
              <span v-if="concert.i_played" class="ml-1 text-sm text-primary whitespace-nowrap">
                <i class="pi pi-microphone text-xs!" aria-hidden="true" /> J'ai joué
              </span>
            </span>
            <span class="shrink-0 text-sm text-gray-500 dark:text-gray-400 tabular-nums">{{ rank(concert.artist_id) }}</span>
            <i class="pi pi-chevron-right text-xs! text-gray-400" aria-hidden="true" />
          </RouterLink>
          <div v-if="concert.comments || concert.setlist" class="space-y-2 px-4 pb-4 text-sm text-gray-600 dark:text-gray-400">
            <LinkedText v-if="concert.comments" :text="concert.comments" />
            <p v-if="concert.setlist" class="whitespace-pre-line break-words">{{ concert.setlist }}</p>
          </div>
        </li>
      </ul>
    </section>

    <section v-if="event.attendees?.length">
      <h2 class="mb-2 font-semibold">Avec</h2>
      <ul class="flex flex-wrap gap-2">
        <li v-for="person in event.attendees" :key="person.id">
          <RouterLink
            :to="{ path: '/', query: { attendee: person.id } }"
            class="inline-flex min-h-9 touch:min-h-11 items-center rounded-full bg-white px-4 text-sm font-medium hover:bg-gray-100 dark:bg-gray-900 dark:hover:bg-gray-800 transition-colors"
          >{{ personName(person) }}</RouterLink>
        </li>
      </ul>
    </section>

    <MediaGallery ref="gallery" v-model:pending="pending" :event-id="event.id" :media="event.media ?? []" :editable="editable" :ask="ask" @change="emit('mediaChange', $event)" />
  </article>
</template>
