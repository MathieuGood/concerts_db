<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter, type LocationQuery } from 'vue-router'
import InputText from 'primevue/inputtext'
import Button from 'primevue/button'
import Dialog from 'primevue/dialog'
import Popover from 'primevue/popover'
import SelectButton from 'primevue/selectbutton'
import EventForm from '@/views/EventForm.vue'
import LoadError from '@/components/LoadError.vue'
import { eventService } from '@/services/eventService'
import { useAuth } from '@/composables/useAuth'
import { useGoBack } from '@/composables/useGoBack'
import { useInfiniteScroll } from '@/composables/useInfiniteScroll'
import { useNotify } from '@/composables/useNotify'
import { artistNames, festivalName, formatDate, personName, plural } from '@/utils/format'
import { normalize } from '@/utils/search'
import type { Event } from '@/models/Event'

const route = useRoute()
const router = useRouter()
const notify = useNotify()
const goBack = useGoBack()
const { user } = useAuth()

// ── Loading ───────────────────────────────────────────────────────────────────
// shallowRef : Vue ne proxy pas les objets imbriqués (event→concerts→artist…)
// On ne mutate jamais les events individuellement, on remplace toujours le tableau entier.
const events = shallowRef<Event[]>([])
const status = ref<'loading' | 'error' | 'ready'>('loading')
const loadError = ref('')

async function load() {
  status.value = 'loading'
  try {
    events.value = await eventService.getAll()
    status.value = 'ready'
  } catch (e: unknown) {
    loadError.value = e instanceof Error ? e.message : 'Erreur inconnue.'
    status.value = 'error'
    notify.error('Chargement impossible', e)
  }
}
onMounted(load)

// ── Search and filters ────────────────────────────────────────────────────────
type FilterType = 'festival' | 'artist' | 'city' | 'attendee'
interface ActiveFilter { type: FilterType; id: number }
interface Suggestion extends ActiveFilter { label: string }

const FILTERS: Record<FilterType, { icon: string; label: string; entries: (e: Event) => [number, string][] }> = {
  artist: {
    icon: 'pi pi-star',
    label: 'Artiste',
    entries: (e) => e.concerts.flatMap((c) => (c.artist ? [[c.artist.id, c.artist.name] as [number, string]] : [])),
  },
  festival: {
    icon: 'pi pi-ticket',
    label: 'Festival',
    entries: (e) => (e.festival ? [[e.festival.id, festivalName(e.festival)]] : []),
  },
  city: {
    icon: 'pi pi-map-marker',
    label: 'Ville',
    entries: (e) => (e.venue?.city ? [[e.venue.city.id, e.venue.city.name]] : []),
  },
  attendee: {
    icon: 'pi pi-users',
    label: 'Personne',
    entries: (e) => (e.attendees ?? []).map((a) => [a.id, personName(a)]),
  },
}
const FILTER_TYPES = Object.keys(FILTERS) as FilterType[]

type PlayedFilter = 'all' | 'played' | 'not_played'
const playedOptions: { label: string; value: PlayedFilter }[] = [
  { label: 'Tous', value: 'all' },
  { label: 'Sur scène', value: 'played' },
  { label: 'Dans le public', value: 'not_played' },
]

const search = ref('')
const searchDebounced = ref('')
const activeFilter = ref<ActiveFilter | null>(null)
const playedFilter = ref<PlayedFilter>('all')
const newestFirst = ref(true)

let debounceTimer: ReturnType<typeof setTimeout> | undefined
watch(search, (value) => {
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => { searchDebounced.value = value }, 200)
})

// The URL holds the search and the filters, so that they survive a reload and the back button.
function toQuery(): Record<string, string> {
  const query: Record<string, string> = {}
  if (searchDebounced.value.trim()) query.search = searchDebounced.value.trim()
  if (activeFilter.value) query[activeFilter.value.type] = String(activeFilter.value.id)
  if (playedFilter.value !== 'all') query.scene = playedFilter.value === 'played' ? 'oui' : 'non'
  if (!newestFirst.value) query.tri = 'ancien'
  return query
}

function applyQuery(query: LocationQuery) {
  clearTimeout(debounceTimer)
  search.value = searchDebounced.value = typeof query.search === 'string' ? query.search : ''
  const type = FILTER_TYPES.find((t) => Number(query[t]) > 0)
  activeFilter.value = type ? { type, id: Number(query[type]) } : null
  playedFilter.value = query.scene === 'oui' ? 'played' : query.scene === 'non' ? 'not_played' : 'all'
  newestFirst.value = query.tri !== 'ancien'
}

const isCurrentQuery = () => {
  const query = toQuery()
  const keys = new Set([...Object.keys(query), ...Object.keys(route.query)])
  return [...keys].every((key) => query[key] === route.query[key])
}

// Not while an event is open: the query then belongs to the event.
watch(() => route.fullPath, () => {
  if (route.path === '/' && !isCurrentQuery()) applyQuery(route.query)
}, { immediate: true })
watch([searchDebounced, activeFilter, playedFilter, newestFirst], () => {
  if (route.path === '/' && !isCurrentQuery()) router.replace({ query: toQuery() })
})

function clearFilters() {
  applyQuery({})
}

const activeFilterLabel = computed(() => {
  if (!activeFilter.value) return ''
  const { type, id } = activeFilter.value
  for (const event of events.value) {
    const entry = FILTERS[type].entries(event).find(([entryId]) => entryId === id)
    if (entry) return entry[1]
  }
  return FILTERS[type].label
})

// Search text of each event, computed once per load. The date is searchable
// as "18 mai 2006", "2006-05-18", "18/05/2006" and "18052006".
const searchTexts = computed(() => new Map(events.value.map((e) => {
  const [y, m, d] = e.event_date.split('-')
  return [e.id, normalize([
    e.name,
    e.event_date,
    formatDate(e.event_date, { dateStyle: 'long' }),
    `${d}/${m}/${y}`,
    `${d}${m}${y}`,
    e.venue?.name,
    e.venue?.city?.name,
    e.venue?.city?.country?.name,
    e.festival && festivalName(e.festival),
    ...e.concerts.map((c) => c.artist?.name),
  ].filter(Boolean).join('\n'))]
})))

const isPlayed = (e: Event) => e.concerts.some((c) => c.i_played)
const hasPlayedEvents = computed(() => events.value.some(isPlayed))

/** Whole list, filtered and sorted: paging comes after. */
const filtered = computed(() => {
  // Chaque mot doit être présent dans l'event (ET logique entre mots)
  const terms = normalize(searchDebounced.value).split(/\s+/).filter(Boolean)
  const filter = activeFilter.value
  const direction = newestFirst.value ? -1 : 1
  return events.value
    .filter((e) =>
      (!filter || FILTERS[filter.type].entries(e).some(([id]) => id === filter.id))
      && (playedFilter.value === 'all' || isPlayed(e) === (playedFilter.value === 'played'))
      && terms.every((term) => searchTexts.value.get(e.id)!.includes(term)),
    )
    .sort((a, b) => direction * (a.event_date.localeCompare(b.event_date) || a.id - b.id))
})

const { displayed, sentinelRef, displayCount } = useInfiniteScroll(filtered)

const hasPosters = computed(() => events.value.some((e) => e.poster_url))

const yearOf = (e: Event) => e.event_date.slice(0, 4)
const countByYear = computed(() => {
  const counts = new Map<string, number>()
  for (const e of filtered.value) counts.set(yearOf(e), (counts.get(yearOf(e)) ?? 0) + 1)
  return counts
})
const years = computed(() => {
  const groups: { year: string; events: Event[] }[] = []
  for (const event of displayed.value) {
    const last = groups[groups.length - 1]
    if (last?.year === yearOf(event)) last.events.push(event)
    else groups.push({ year: yearOf(event), events: [event] })
  }
  return groups
})

// ── Filters behind the button ─────────────────────────────────────────────────
const orderOptions = [{ label: 'Plus récents', value: true }, { label: 'Plus anciens', value: false }]
const filtersRef = ref<InstanceType<typeof Popover> | null>(null)
/** Shown under the search, to be seen and removed without opening the filters. */
const chips = computed(() => {
  const list: { label: string; icon: string; remove: () => void }[] = []
  if (activeFilter.value) {
    list.push({ label: activeFilterLabel.value, icon: FILTERS[activeFilter.value.type].icon, remove: () => { activeFilter.value = null } })
  }
  const played = playedOptions.find((o) => o.value === playedFilter.value)!
  if (played.value !== 'all') list.push({ label: played.label, icon: 'pi pi-microphone', remove: () => { playedFilter.value = 'all' } })
  if (!newestFirst.value) list.push({ label: 'Plus anciens d’abord', icon: 'pi pi-arrow-up', remove: () => { newestFirst.value = true } })
  return list
})

// ── A concert of the same month, another year ─────────────────────────────────
const memory = computed(() => {
  if (searchDebounced.value.trim() || chips.value.length) return null
  const today = new Date()
  const [year, month, day] = [today.getFullYear(), today.getMonth() + 1, today.getDate()]
  const past = events.value
    .filter((e) => Number(yearOf(e)) < year && Number(e.event_date.slice(5, 7)) === month)
    .sort((a, b) => a.event_date.localeCompare(b.event_date))
  const sameDay = past.filter((e) => Number(e.event_date.slice(8)) === day)
  const pool = sameDay.length ? sameDay : past
  // Another one each day, the same all day long
  const event = pool[day % pool.length]
  if (!event) return null
  const ago = `il y a ${plural(year - Number(yearOf(event)), 'an')}`
  const of = today.toLocaleDateString('fr-FR', { month: 'long' })
  return { event, when: sameDay.length ? `Un ${day} ${of}, ${ago}` : `Un mois ${/^[ao]/.test(of) ? 'd’' : 'de '}${of}, ${ago}` }
})

// ── Suggestions ───────────────────────────────────────────────────────────────
const showSuggestions = ref(false)
const highlightedIndex = ref(-1)
const inputRef = ref<{ $el: HTMLInputElement } | null>(null)

const suggestions = computed<Suggestion[]>(() => {
  const q = normalize(searchDebounced.value.trim())
  if (q.length < 2) return []
  return FILTER_TYPES.flatMap((type) => {
    const found = new Map<number, string>()
    for (const event of events.value) {
      for (const [id, label] of FILTERS[type].entries(event)) {
        if (!found.has(id) && normalize(label).includes(q)) found.set(id, label)
      }
    }
    return [...found].slice(0, 4).map(([id, label]) => ({ type, id, label }))
  })
})
watch(suggestions, () => { highlightedIndex.value = -1 })
const suggestionsOpen = computed(() => showSuggestions.value && suggestions.value.length > 0)

function applySuggestion({ type, id }: Suggestion) {
  clearTimeout(debounceTimer)
  activeFilter.value = { type, id }
  search.value = searchDebounced.value = ''
  showSuggestions.value = false
  inputRef.value?.$el.blur()
}

function onSearchKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') showSuggestions.value = false
  if (e.key === 'Enter') {
    const item = suggestionsOpen.value ? suggestions.value[highlightedIndex.value] : undefined
    if (item) applySuggestion(item)
    else inputRef.value?.$el.blur() // hides the keyboard on mobile
  }
  if (!suggestionsOpen.value || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return
  e.preventDefault()
  const next = highlightedIndex.value + (e.key === 'ArrowDown' ? 1 : -1)
  highlightedIndex.value = Math.max(-1, Math.min(next, suggestions.value.length - 1))
}

// ── Event dialog, open when the route targets an event ────────────────────────
const eventId = computed(() => (route.params.id ? Number(route.params.id) : null))
const isEditing = computed(() => route.path === '/event/new' || route.query.edit === 'true')
const dialogOpen = computed({
  get: () => route.path !== '/' && route.meta.eventList === true,
  // Esc or a click outside: too easy to do by accident while filling the form
  set: (open) => { if (!open && !isEditing.value) goBack() },
})

// Back to the list: pick up any change (served from the cache when there is none), without moving the list.
async function refresh() {
  if (status.value !== 'ready') return
  try {
    const list = await eventService.getAll()
    if (list === events.value) return
    const shown = displayCount.value
    events.value = list
    displayCount.value = shown
  } catch (e: unknown) {
    notify.error('Actualisation impossible', e)
  }
}
watch(dialogOpen, (open) => { if (!open) refresh() })
</script>

<template>
  <div>
    <h1 class="sr-only">Concerts</h1>

    <div class="space-y-3">
      <div class="flex gap-2">
      <div class="relative min-w-0 flex-1" @focusout="showSuggestions = false">
        <i
          class="pi pi-search pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-sm! text-gray-400"
          aria-hidden="true"
        />
        <InputText
          ref="inputRef"
          v-model="search"
          type="text"
          role="combobox"
          placeholder="Artiste, salle, ville, date"
          aria-label="Rechercher un concert"
          aria-autocomplete="list"
          aria-controls="search-suggestions"
          :aria-expanded="suggestionsOpen"
          :aria-activedescendant="highlightedIndex >= 0 ? `suggestion-${highlightedIndex}` : undefined"
          autocomplete="off"
          enterkeyhint="search"
          class="w-full min-h-11 px-10!"
          @focus="showSuggestions = true"
          @input="showSuggestions = true"
          @keydown="onSearchKeydown"
        />
        <button
          v-if="search"
          type="button"
          aria-label="Effacer la recherche"
          class="absolute right-0 top-0 h-full w-11 grid place-items-center cursor-pointer text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
          @mousedown.prevent
          @click="search = ''"
        >
          <i class="pi pi-times text-sm!" aria-hidden="true" />
        </button>

        <ul
          v-show="suggestionsOpen"
          id="search-suggestions"
          role="listbox"
          aria-label="Suggestions"
          class="absolute z-30 top-full inset-x-0 mt-1 p-1 max-h-[60dvh] overflow-y-auto rounded-xl bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 shadow-lg"
        >
          <li
            v-for="(item, i) in suggestions"
            :id="`suggestion-${i}`"
            :key="`${item.type}-${item.id}`"
            role="option"
            :aria-selected="i === highlightedIndex"
            class="flex items-center gap-3 px-3 min-h-11 rounded-lg cursor-pointer hover:bg-gray-100 dark:hover:bg-gray-800"
            :class="{ 'bg-gray-100 dark:bg-gray-800': i === highlightedIndex }"
            @mousedown.prevent
            @click="applySuggestion(item)"
          >
            <i :class="FILTERS[item.type].icon" class="text-sm! text-gray-400" aria-hidden="true" />
            <span class="flex-1 truncate">{{ item.label }}</span>
            <span class="text-xs text-gray-500 dark:text-gray-400">{{ FILTERS[item.type].label }}</span>
          </li>
        </ul>
      </div>
        <Button
          v-if="status === 'ready' && events.length"
          icon="pi pi-sliders-h"
          label="Filtrer"
          severity="secondary"
          class="shrink-0 max-sm:px-3.5!"
          aria-haspopup="dialog"
          @click="filtersRef?.toggle($event)"
        />
        <Popover ref="filtersRef" aria-label="Filtres">
          <div class="w-[min(20rem,calc(100vw-4rem))] space-y-4">
            <div v-if="hasPlayedEvents">
              <p class="mb-1.5 text-sm font-medium">Concerts</p>
              <SelectButton v-model="playedFilter" :options="playedOptions" option-label="label" option-value="value" :allow-empty="false" aria-label="Filtrer les concerts" class="played-filter" />
            </div>
            <div>
              <p class="mb-1.5 text-sm font-medium">Ordre</p>
              <SelectButton v-model="newestFirst" :options="orderOptions" option-label="label" option-value="value" :allow-empty="false" aria-label="Ordre des dates" class="played-filter" />
            </div>
          </div>
        </Popover>
      </div>

      <template v-if="status === 'ready' && events.length">
        <ul v-if="chips.length" class="flex flex-wrap gap-2">
          <li v-for="chip in chips" :key="chip.label" class="min-w-0 max-w-full">
            <button
              type="button"
              :aria-label="`Retirer le filtre ${chip.label}`"
              class="flex max-w-full items-center gap-2 px-4 min-h-9 touch:min-h-11 rounded-full bg-primary/10 text-primary text-sm font-medium cursor-pointer"
              @click="chip.remove"
            >
              <i :class="chip.icon" class="text-xs!" aria-hidden="true" />
              <span class="truncate">{{ chip.label }}</span>
              <i class="pi pi-times text-xs!" aria-hidden="true" />
            </button>
          </li>
        </ul>

        <p v-if="searchDebounced.trim() || chips.length" role="status" class="text-sm text-gray-500 dark:text-gray-400">
          {{ plural(filtered.length, 'concert') }}
        </p>

        <RouterLink
          v-if="memory"
          :to="`/event/${memory.event.id}`"
          class="mt-4 flex items-center gap-4 rounded-xl bg-gray-900 px-4 py-3.5 text-gray-100 hover:bg-gray-800 dark:bg-gray-800 dark:hover:bg-gray-700 transition-colors"
        >
          <span class="min-w-0 flex-1">
            <span class="block text-sm text-gray-300">{{ memory.when }}</span>
            <span class="mt-0.5 block font-semibold line-clamp-2 break-words">{{ artistNames(memory.event) }}</span>
            <span class="block truncate text-sm text-gray-300">{{ [memory.event.venue?.name, memory.event.venue?.city?.name].filter(Boolean).join(', ') }}</span>
          </span>
          <img v-if="memory.event.poster_url" :src="memory.event.poster_url" alt="" class="h-16 w-12 shrink-0 rounded object-cover" />
          <time v-else :datetime="memory.event.event_date" class="font-logo shrink-0 text-center leading-tight text-[#ff79c6]">
            <span class="block text-2xl">{{ formatDate(memory.event.event_date, { day: 'numeric' }) }}</span>
            <span class="block text-xs">{{ yearOf(memory.event) }}</span>
          </time>
        </RouterLink>
      </template>
    </div>

    <div v-if="status === 'loading'" role="status" aria-label="Chargement" class="mt-8 animate-pulse space-y-2">
      <div v-for="n in 8" :key="n" class="h-20 rounded-xl bg-gray-200/60 dark:bg-gray-900" />
    </div>

    <LoadError v-else-if="status === 'error'" :message="loadError" @retry="load" />

    <div v-else-if="!events.length" class="py-20 text-center">
      <p class="font-medium">Aucun concert pour le moment</p>
      <Button v-if="user" label="Ajouter le premier" icon="pi pi-plus" class="mt-4" @click="router.push('/event/new')" />
    </div>

    <div v-else-if="!filtered.length" class="py-20 text-center">
      <p class="font-medium">Aucun concert ne correspond</p>
      <Button label="Effacer les filtres" text size="small" class="mt-2" @click="clearFilters" />
    </div>

    <template v-else>
      <section v-for="(group, i) in years" :key="group.year" :aria-labelledby="`year-${group.year}`" class="mb-6" :class="{ 'mt-3': !i }">
        <h2
          :id="`year-${group.year}`"
          class="sticky top-(--header-height) z-10 -mx-4 px-4 py-2 flex items-baseline justify-between gap-2 bg-gray-50/95 dark:bg-gray-950/95 backdrop-blur"
        >
          <span class="font-logo text-xl">{{ group.year }}</span>
          <span class="text-sm text-gray-500 dark:text-gray-400">{{ plural(countByYear.get(group.year)!, 'concert') }}</span>
        </h2>

        <ul class="rounded-xl overflow-hidden bg-white dark:bg-gray-900 divide-y divide-gray-100 dark:divide-gray-800">
          <li v-for="event in group.events" :key="event.id">
            <RouterLink
              :to="`/event/${event.id}`"
              class="flex items-center gap-4 px-4 py-3.5 hover:bg-gray-50 dark:hover:bg-gray-800/50 active:bg-gray-100 dark:active:bg-gray-800 -outline-offset-2! transition-colors"
            >
              <time :datetime="event.event_date" class="font-logo w-11 shrink-0 text-center leading-tight">
                <span class="block text-2xl">{{ formatDate(event.event_date, { day: 'numeric' }) }}</span>
                <span class="block text-xs text-gray-500 dark:text-gray-400">{{ formatDate(event.event_date, { month: 'short' }) }}</span>
              </time>

              <span class="flex-1 min-w-0 sm:flex sm:items-center sm:gap-6">
                <span class="block sm:flex-1 sm:min-w-0">
                  <span class="font-semibold line-clamp-2 break-words">
                    {{ artistNames(event) }}
                    <i v-if="isPlayed(event)" role="img" aria-label="Sur scène" class="pi pi-microphone text-xs! text-primary" />
                  </span>
                  <span class="block sm:hidden mt-0.5 text-sm text-gray-500 dark:text-gray-400 truncate">
                    {{ [event.venue?.name, event.venue?.city?.name].filter(Boolean).join(', ') }}
                  </span>
                  <span v-if="event.festival" class="block mt-0.5 text-xs text-gray-500 dark:text-gray-400 truncate">
                    {{ festivalName(event.festival) }}
                  </span>
                </span>
                <span class="hidden sm:block w-60 shrink-0 text-sm">
                  <span class="block truncate">{{ event.venue?.name }}</span>
                  <span class="block truncate text-gray-500 dark:text-gray-400">{{ event.venue?.city?.name }}</span>
                </span>
              </span>
              <img v-if="event.poster_url" :src="event.poster_url" alt="" loading="lazy" class="h-14 w-10.5 shrink-0 rounded object-cover" />
              <!-- Keeps the venues aligned -->
              <span v-else-if="hasPosters" class="hidden w-10.5 shrink-0 sm:block" />
            </RouterLink>
          </li>
        </ul>
      </section>
    </template>

    <div ref="sentinelRef" class="h-px" />

    <Dialog
      v-model:visible="dialogOpen"
      modal
      dismissable-mask
      :draggable="false"
      :show-header="false"
      :pt="{
        root: { class: 'event-dialog', 'aria-label': eventId === null ? 'Nouveau concert' : 'Concert', 'aria-labelledby': null },
        content: { class: 'p-0! flex-1' },
      }"
    >
      <EventForm :key="eventId ?? 'new'" :event-id="eventId" :refresh-list="refresh" />
    </Dialog>
  </div>
</template>

<style>
.event-dialog {
  width: min(42rem, calc(100vw - 2rem));
  max-height: min(90dvh, 60rem) !important;
  overflow: hidden;
}

/* Full screen on mobile */
@media (max-width: 639px) {
  .event-dialog {
    width: 100vw;
    max-width: 100vw;
    height: 100dvh;
    max-height: 100dvh !important;
    margin: 0 !important;
    border: 0 !important;
    border-radius: 0 !important;
  }
}
</style>
