<script setup lang="ts">
import { ref, shallowRef, computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ProgressSpinner from 'primevue/progressspinner'
import SelectButton from 'primevue/selectbutton'
import LoadError from '@/components/LoadError.vue'
import { eventService } from '@/services/eventService'
import { useNotify } from '@/composables/useNotify'
import { artistNames, festivalName, formatDate, plural } from '@/utils/format'
import type { Event } from '@/models/Event'

const route = useRoute()
const router = useRouter()
const notify = useNotify()

const events = shallowRef<Event[]>([])
const loading = ref(true)
const loadError = ref('')

const yearOf = (e: Event) => Number(e.event_date.slice(0, 4))
const isPlayed = (e: Event) => e.concerts.some((c) => c.i_played)

type PlayedFilter = 'all' | 'played' | 'not_played'
// The year and the filter live in the URL, to be found again when coming back from a concert.
const playedFilter = computed<PlayedFilter>({
  get: () => (route.query.scene === 'oui' ? 'played' : route.query.scene === 'non' ? 'not_played' : 'all'),
  set: (value) => {
    const scene = value === 'all' ? undefined : value === 'played' ? 'oui' : 'non'
    router.replace({ query: { ...route.query, scene } })
  },
})
const playedOptions: { label: string; value: PlayedFilter }[] = [
  { label: 'Tous', value: 'all' },
  { label: 'Sur scène', value: 'played' },
  { label: 'Dans le public', value: 'not_played' },
]
const hasPlayedEvents = computed(() => events.value.some(isPlayed))

const filteredEvents = computed(() =>
  playedFilter.value === 'all'
    ? events.value
    : events.value.filter((e) => isPlayed(e) === (playedFilter.value === 'played')),
)

/** The latest year with a concert, until one is chosen. */
const selectedYear = computed<number>({
  get: () => Number(route.query.annee) || Math.max(...filteredEvents.value.map(yearOf)),
  set: (year) => { router.replace({ query: { ...route.query, annee: String(year) } }) },
})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    events.value = await eventService.getAll()
  } catch (e: unknown) {
    loadError.value = e instanceof Error ? e.message : 'Erreur inconnue.'
    notify.error('Chargement impossible', e)
  } finally {
    loading.value = false
  }
}
onMounted(load)

// ── Bands played with ─────────────────────────────────────────────────────────
// Computed on every event, so that a band keeps its shade whatever the filter.
const playedBand = (e: Event) => e.concerts.find((c) => c.i_played)?.artist?.name
const OTHERS = 'Autres groupes'
const MAX_SHADES = 3

const bands = computed(() => {
  const counts = new Map<string, number>()
  for (const e of events.value) {
    const name = playedBand(e)
    if (name) counts.set(name, (counts.get(name) ?? 0) + 1)
  }
  const names = [...counts].sort(([a, m], [b, n]) => n - m || a.localeCompare(b, 'fr')).map(([name]) => name)
  return names.length > MAX_SHADES ? [...names.slice(0, MAX_SHADES - 1), OTHERS] : names
})

// ── Year chart ────────────────────────────────────────────────────────────────

/** Every year between the first and the last concert, including those without any. */
const yearStats = computed(() => {
  const all = events.value.map(yearOf)
  const first = Math.min(...all)
  const stats = Array.from({ length: Math.max(...all) - first + 1 }, (_, i) => ({
    year: first + i,
    count: 0,
    perBand: bands.value.map(() => 0),
  }))
  for (const e of filteredEvents.value) {
    const stat = stats[yearOf(e) - first]!
    stat.count++
    if (!isPlayed(e)) continue
    const band = bands.value.indexOf(playedBand(e) ?? '')
    stat.perBand[band < 0 ? bands.value.length - 1 : band]!++
  }
  return stats
})

const sum = (counts: number[]) => counts.reduce((total, n) => total + n, 0)
const maxYearCount = computed(() => Math.max(...yearStats.value.map((y) => y.count), 1))
/** "’06" rather than "2006" once four digits no longer fit under a bar. */
const shortYears = computed(() => yearStats.value.length > 20)

// On touch screens the chart may be wider than its card: it scrolls, and fades where it goes on.
const chartRef = ref<HTMLElement | null>(null)
const fade = ref({ left: false, right: false })

function updateFade() {
  const el = chartRef.value
  if (!el) return
  fade.value = { left: el.scrollLeft > 1, right: el.scrollLeft + el.clientWidth < el.scrollWidth - 1 }
}

watch(chartRef, (el, _, onCleanup) => {
  if (!el) return
  const selected = el.querySelector<HTMLElement>('[aria-pressed="true"]')
  if (selected) el.scrollLeft = selected.offsetLeft - (el.clientWidth - selected.offsetWidth) / 2
  const observer = new ResizeObserver(updateFade)
  observer.observe(el)
  onCleanup(() => observer.disconnect())
}, { flush: 'post' })

// ── Month breakdown for selected year ─────────────────────────────────────────

const months = computed(() => {
  const groups = new Map<string, Event[]>()
  const yearEvents = filteredEvents.value
    .filter((e) => yearOf(e) === selectedYear.value)
    .sort((a, b) => a.event_date.localeCompare(b.event_date))
  for (const e of yearEvents) {
    const name = formatDate(e.event_date, { month: 'long' })
    groups.set(name, [...(groups.get(name) ?? []), e])
  }
  return [...groups].map(([name, monthEvents]) => ({ name, events: monthEvents }))
})
const yearTotal = computed(() => months.value.reduce((sum, m) => sum + m.events.length, 0))
</script>

<template>
  <div class="space-y-6">
    <div class="flex min-h-11 items-center">
      <h1 class="text-2xl font-semibold tracking-tight">Stats</h1>
    </div>

    <div v-if="loading" class="flex justify-center py-16">
      <ProgressSpinner class="size-10!" aria-label="Chargement" />
    </div>

    <LoadError v-else-if="loadError" :message="loadError" @retry="load" />

    <p v-else-if="!events.length" class="py-20 text-center font-medium">Aucun concert pour le moment</p>

    <template v-else>
      <SelectButton
        v-if="hasPlayedEvents"
        v-model="playedFilter"
        :options="playedOptions"
        option-label="label"
        option-value="value"
        :allow-empty="false"
        aria-label="Filtrer les concerts"
        class="played-filter"
      />

      <section class="rounded-xl bg-white dark:bg-gray-900 py-4">
        <div class="flex items-baseline justify-between gap-3 px-4">
          <h2 class="font-semibold">Concerts par année</h2>
          <span class="text-sm text-gray-500 dark:text-gray-400">{{ plural(filteredEvents.length, 'concert') }}</span>
        </div>

        <div
          ref="chartRef"
          class="chart relative mt-2 px-2 flex overflow-x-auto"
          :class="{ 'fade-left': fade.left, 'fade-right': fade.right }"
          @scroll.passive="updateFade"
        >
          <button
            v-for="stat in yearStats"
            :key="stat.year"
            type="button"
            :aria-pressed="selectedYear === stat.year"
            :aria-label="`${stat.year} : ${plural(stat.count, 'concert')}`"
            :title="`${stat.year} : ${plural(stat.count, 'concert')}`"
            class="group flex-1 min-w-0 touch:min-w-11 h-44 px-0.5 touch:px-1 pb-1 flex flex-col items-center justify-end gap-1.5 rounded-lg cursor-pointer -outline-offset-2! tabular-nums"
            @click="selectedYear = stat.year"
          >
            <template v-if="stat.count">
              <span
                class="text-xs"
                :class="selectedYear === stat.year ? 'font-semibold' : 'text-gray-500 dark:text-gray-400'"
              >{{ stat.count }}</span>
              <span
                class="w-full max-w-8 flex flex-col gap-0.5 rounded overflow-hidden transition-opacity"
                :class="selectedYear === stat.year ? '' : 'opacity-50 group-hover:opacity-80'"
                :style="{ height: `${Math.max((stat.count / maxYearCount) * 112, 4)}px` }"
              >
                <template v-for="(count, i) in stat.perBand" :key="i">
                  <span v-if="count" :class="`band-${i}`" :style="{ flex: count }" />
                </template>
                <span
                  v-if="stat.count > sum(stat.perBand)"
                  class="bg-gray-400 dark:bg-gray-500"
                  :style="{ flex: stat.count - sum(stat.perBand) }"
                />
              </span>
            </template>
            <span
              class="text-xs"
              :class="selectedYear === stat.year ? 'font-semibold text-primary' : 'text-gray-500 dark:text-gray-400'"
            >
              <template v-if="shortYears">
                <span class="touch:hidden">’{{ String(stat.year).slice(2) }}</span>
                <span class="hidden touch:inline">{{ stat.year }}</span>
              </template>
              <template v-else>{{ stat.year }}</template>
            </span>
          </button>
        </div>

        <div v-if="hasPlayedEvents" class="flex flex-wrap gap-x-4 gap-y-1.5 px-4 mt-3 text-xs text-gray-500 dark:text-gray-400">
          <span v-for="(band, i) in bands" :key="band" class="flex items-center gap-1.5">
            <span class="size-2.5 rounded-sm" :class="`band-${i}`" />{{ band === OTHERS ? band : `Sur scène avec ${band}` }}
          </span>
          <span class="flex items-center gap-1.5"><span class="size-2.5 rounded-sm bg-gray-400 dark:bg-gray-500" />Dans le public</span>
        </div>
      </section>

      <section v-if="Number.isFinite(selectedYear)" aria-live="polite">
        <div class="flex items-baseline justify-between mb-3">
          <h2 class="text-lg font-semibold tabular-nums">{{ selectedYear }}</h2>
          <span class="text-sm text-gray-500 dark:text-gray-400">{{ plural(yearTotal, 'concert') }}</span>
        </div>

        <p v-if="!months.length" class="py-8 text-center text-sm text-gray-500 dark:text-gray-400">
          {{ playedFilter === 'all' ? `Aucun concert en ${selectedYear}.` : `Aucun concert en ${selectedYear} avec ce filtre.` }}
        </p>

        <div v-else class="grid sm:grid-cols-2 gap-4 items-start">
          <div v-for="month in months" :key="month.name" class="rounded-xl bg-white dark:bg-gray-900 overflow-hidden">
            <h3 class="px-4 pt-3 pb-1 text-sm font-medium text-gray-500 dark:text-gray-400 first-letter:uppercase">{{ month.name }}</h3>
            <RouterLink
              v-for="event in month.events"
              :key="event.id"
              :to="`/event/${event.id}`"
              class="flex items-start gap-3 px-4 py-2.5 hover:bg-gray-50 dark:hover:bg-gray-800/50 -outline-offset-2! transition-colors"
            >
              <span class="w-6 shrink-0 font-semibold tabular-nums">{{ formatDate(event.event_date, { day: 'numeric' }) }}</span>
              <span class="flex-1 min-w-0">
                <span class="block font-medium truncate">{{ artistNames(event) }}</span>
                <span class="block text-sm text-gray-500 dark:text-gray-400 truncate">
                  {{ [event.venue?.name, event.venue?.city?.name].filter(Boolean).join(', ') }}
                </span>
                <span v-if="event.festival" class="block text-xs text-gray-500 dark:text-gray-400 truncate">
                  {{ festivalName(event.festival) }}
                </span>
                <span v-if="isPlayed(event)" class="block text-xs font-medium text-primary truncate">
                  <i class="pi pi-microphone text-xs!" aria-hidden="true" /> Sur scène avec {{ playedBand(event) }}
                </span>
              </span>
            </RouterLink>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
/* Shades of the accent, most played band first */
.band-0 { background: var(--p-primary-600); }
.band-1 { background: var(--p-primary-400); }
.band-2 { background: var(--p-primary-800); }
:where(.dark) .band-0 { background: var(--p-primary-400); }
:where(.dark) .band-1 { background: var(--p-primary-600); }
:where(.dark) .band-2 { background: var(--p-primary-100); }

.chart {
  --left: 0px;
  --right: 0px;
  mask-image: linear-gradient(to right, transparent, black var(--left), black calc(100% - var(--right)), transparent);
}
.chart.fade-left { --left: 2.5rem; }
.chart.fade-right { --right: 2.5rem; }
</style>
