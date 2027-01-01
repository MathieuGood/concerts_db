<script lang="ts">
import type { LngLatBoundsLike } from 'maplibre-gl'

// Kept while the app is open: coming back from a concert finds the map as it was.
let lastCamera: { center: [number, number]; zoom: number } | null = null
</script>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { LngLatBounds, type GeoJSONSource, type Map as MapLibre } from 'maplibre-gl'
import type { FeatureCollection, Point } from 'geojson'
import Button from 'primevue/button'
import SelectButton from 'primevue/selectbutton'
import LoadError from '@/components/LoadError.vue'
import { useTheme } from '@/composables/useTheme'
import { hasPosition } from '@/models/Position'
import type { Event } from '@/models/Event'
import type { Venue } from '@/models/Venue'
import { eventService } from '@/services/eventService'
import { artistNames, formatDate, plural } from '@/utils/format'
import { createMap, mapStyle, type LngLat } from '@/utils/map'

const route = useRoute()
const router = useRouter()
const { isDark } = useTheme()

// ── Data ──────────────────────────────────────────────────────────────────────
const events = shallowRef<Event[]>([])
const error = ref('')
const status = ref<'loading' | 'ready' | 'error'>('loading')

const yearOf = (event: Event) => Number(event.event_date.slice(0, 4))
const years = computed(() => {
  const counts = new Map<number, number>()
  for (const e of events.value) counts.set(yearOf(e), (counts.get(yearOf(e)) ?? 0) + 1)
  const known = [...counts.keys()]
  if (!known.length) return []
  const first = Math.min(...known)
  return Array.from({ length: Math.max(...known) - first + 1 }, (_, i) => ({ year: first + i, count: counts.get(first + i) ?? 0 }))
})
const busiest = computed(() => Math.max(1, ...years.value.map((y) => y.count)))

/** Exact position of the venue, or else that of its city. */
function pointOf(venue?: Venue): LngLat | null {
  for (const place of [venue, venue?.city]) if (hasPosition(place)) return [place.longitude, place.latitude]
  return null
}

// ── State, in the URL ─────────────────────────────────────────────────────────
const VIEWS = [{ value: 'bulles', label: 'Bulles' }, { value: 'chaleur', label: 'Chaleur' }]
const view = computed({
  get: () => (route.query.vue === 'chaleur' ? 'chaleur' : 'bulles'),
  set: (value) => setQuery({ vue: value === 'chaleur' ? value : undefined }),
})
const chosenYear = computed(() => {
  const year = Number(route.query.annee)
  return years.value.some((y) => y.year === year) ? year : null
})
function setQuery(change: Record<string, string | undefined>) {
  router.replace({ query: { ...route.query, ...change } })
}

// ── Replaying the years ───────────────────────────────────────────────────────
const playedYear = ref<number | null>(null)
let timer: ReturnType<typeof setInterval> | undefined
function stop() {
  clearInterval(timer)
  playedYear.value = null
}
function togglePlay() {
  if (playedYear.value !== null) return stop()
  selection.value = null
  setQuery({ annee: undefined, salle: undefined })
  playedYear.value = years.value[0]!.year
  timer = setInterval(() => {
    if (playedYear.value! >= years.value[years.value.length - 1]!.year) stop()
    else playedYear.value!++
  }, 600)
}
function toggleYear(year: number) {
  stop()
  // One change of the URL: a second one right after would bring back what the first removed.
  selection.value = null
  setQuery({ annee: chosenYear.value === year ? undefined : String(year), salle: undefined })
}

const isShown = (year: number) =>
  playedYear.value !== null ? year <= playedYear.value : chosenYear.value === null || year === chosenYear.value
const shown = computed(() => events.value.filter((e) => isShown(yearOf(e))))
const missing = computed(() => shown.value.filter((e) => !pointOf(e.venue)))
const summary = computed(() => {
  const cities = new Set(shown.value.map((e) => e.venue?.city_id)).size
  const when = playedYear.value ? `Jusqu’en ${playedYear.value} : ` : chosenYear.value ? `${chosenYear.value} : ` : ''
  return `${when}${plural(shown.value.length, 'concert')}, ${plural(cities, 'ville')}`
})

// ── Map ───────────────────────────────────────────────────────────────────────
const container = ref<HTMLElement | null>(null)
let map: MapLibre | undefined
let isReady = false
const noBackground = ref(false)
function reloadBackground() {
  noBackground.value = false
  map?.setStyle(mapStyle(isDark.value), { diff: false })
}

/** One point per venue, with its number of concerts. */
const points = computed<FeatureCollection<Point>>(() => {
  const venues = new Map<number, { name: string; at: LngLat; n: number }>()
  for (const e of shown.value) {
    const at = pointOf(e.venue)
    if (!at) continue
    const venue = venues.get(e.venue_id)
    if (venue) venue.n++
    else venues.set(e.venue_id, { name: e.venue!.name, at, n: 1 })
  }
  return {
    type: 'FeatureCollection',
    features: [...venues].map(([id, { name, at, n }]) => ({
      type: 'Feature', geometry: { type: 'Point', coordinates: at }, properties: { id, name, n },
    })),
  }
})

function addLayers() {
  const m = map!
  if (m.getSource('venues')) return
  const pink = isDark.value ? '#ff79c6' : '#d4308e'
  const onPink = isDark.value ? '#2b0a1d' : '#ffffff'
  const font = ['Noto Sans Regular']
  // Points at the same place must stay grouped however close we look.
  m.addSource('venues', {
    type: 'geojson', data: points.value, cluster: true, clusterRadius: 44, clusterMaxZoom: 17, maxzoom: 18,
    clusterProperties: { n: ['+', ['get', 'n']] },
  })
  m.addSource('heat', { type: 'geojson', data: points.value })
  m.addLayer({
    id: 'heat', type: 'heatmap', source: 'heat',
    paint: {
      'heatmap-weight': ['get', 'n'],
      'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 3, 0.12, 8, 0.3, 13, 0.4],
      'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 2, 14, 6, 34, 10, 56, 14, 80],
      'heatmap-opacity': 0.85,
      'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'],
        0, 'rgba(160,30,140,0)', 0.1, 'rgba(160,30,140,0.45)', 0.35, '#d42a8c', 0.6, '#ff6a6a', 0.82, '#ffb03d', 1, '#fff0b3'],
    },
  })
  m.addLayer({
    id: 'dots', type: 'circle', source: 'heat',
    paint: { 'circle-radius': 3, 'circle-color': isDark.value ? '#ffffff' : '#6e1549', 'circle-opacity': 0.8 },
  })
  m.addLayer({
    id: 'bubbles', type: 'circle', source: 'venues',
    paint: {
      'circle-radius': ['interpolate', ['linear'], ['sqrt', ['get', 'n']], 1, 9, 6, 24, 16, 44],
      'circle-color': pink, 'circle-opacity': 0.88, 'circle-stroke-width': 1.5, 'circle-stroke-color': isDark.value ? '#ffdcf2' : '#ffffff',
    },
  })
  m.addLayer({
    id: 'counts', type: 'symbol', source: 'venues',
    layout: {
      'text-field': ['to-string', ['get', 'n']], 'text-font': font, 'text-allow-overlap': true, 'text-ignore-placement': true,
      'text-size': ['interpolate', ['linear'], ['sqrt', ['get', 'n']], 1, 12, 6, 16, 16, 24],
    },
    paint: { 'text-color': onPink, 'text-halo-color': onPink, 'text-halo-width': 0.4 },
  })
  m.addLayer({
    id: 'names', type: 'symbol', source: 'venues', filter: ['!', ['has', 'point_count']], minzoom: 8,
    layout: {
      'text-field': ['get', 'name'], 'text-font': font, 'text-size': 13, 'text-anchor': 'top', 'text-max-width': 9,
      'text-offset': ['interpolate', ['linear'], ['sqrt', ['get', 'n']], 1, ['literal', [0, 0.9]], 6, ['literal', [0, 2]]],
    },
    paint: {
      'text-color': isDark.value ? '#ffffff' : '#22212c', 'text-halo-width': 1.5, 'text-halo-color': isDark.value ? '#1a1923' : '#ffffff',
    },
  })
  isReady = true
  showView()
}

function showView() {
  if (!isReady) return
  const heat = view.value === 'chaleur'
  for (const [layer, isHeat] of [['heat', true], ['dots', true], ['bubbles', false], ['counts', false], ['names', false]] as const) {
    map!.setLayoutProperty(layer, 'visibility', isHeat === heat ? 'visible' : 'none')
  }
}
watch(view, () => { close(); showView() })
watch(points, (data) => {
  if (isReady) for (const id of ['venues', 'heat']) (map!.getSource(id) as GeoJSONSource).setData(data)
})
watch(isDark, (dark) => {
  isReady = false
  map?.setStyle(mapStyle(dark), { diff: false })
})

/** Room taken by the controls and the open list. */
function padding(withList: boolean) {
  const { clientWidth: width, clientHeight: height } = container.value!
  const isPhone = width < 640
  return {
    top: 110, left: 30,
    right: withList && !isPhone ? 380 : 30,
    bottom: withList && isPhone ? Math.round(height * 0.55) : 120,
  }
}

const boundsOf = (positions: LngLat[]) => positions.reduce((b, p) => b.extend(p), new LngLatBounds())
const AREAS: { label: string; bounds: LngLatBoundsLike }[] = [
  { label: 'Alsace', bounds: [[6.9, 47.45], [8.2, 49]] },
  { label: 'Europe', bounds: [[-2, 43.4], [11, 52.3]] },
  { label: 'États-Unis', bounds: [[-88.5, 39], [-70, 44]] },
]
function goTo(bounds: LngLatBoundsLike, withList = false) {
  map?.fitBounds(bounds, { padding: padding(withList), maxZoom: 15 })
}

onMounted(load)
async function load() {
  status.value = 'loading'
  try {
    events.value = await eventService.getAll()
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Réessayez plus tard.'
    status.value = 'error'
    return
  }
  status.value = 'ready'
  await nextTick()
  if (!container.value) return
  map = createMap(container.value, isDark.value, lastCamera ?? { bounds: AREAS[0]!.bounds, fitBoundsOptions: { padding: padding(false) } })
  // Also after a change of theme, which starts from an empty style.
  map.on('style.load', () => { noBackground.value = false; addLayers() })
  // Tiles can fail one by one without harm; without the style nothing is drawn.
  map.on('error', () => { if (!isReady) noBackground.value = true })
  map.on('moveend', () => {
    const { lng, lat } = map!.getCenter()
    lastCamera = { center: [lng, lat], zoom: map!.getZoom() }
  })
  map.on('click', onClick)
  for (const layer of ['bubbles', 'dots']) {
    map.on('mouseenter', layer, () => { map!.getCanvas().style.cursor = 'pointer' })
    map.on('mouseleave', layer, () => { map!.getCanvas().style.cursor = '' })
  }
  openFromUrl()
}
onBeforeUnmount(() => {
  clearInterval(timer)
  map?.remove()
})

// ── List of a place ───────────────────────────────────────────────────────────
const selection = shallowRef<{ venueIds: Set<number> } | 'missing' | null>(null)
const listed = computed(() => {
  const chosen = selection.value
  if (!chosen) return []
  const found = chosen === 'missing' ? missing.value : shown.value.filter((e) => chosen.venueIds.has(e.venue_id))
  return [...found].sort((a, b) => b.event_date.localeCompare(a.event_date))
})
const listedVenues = computed(() => [...new Map(listed.value.map((e) => [e.venue_id, e.venue])).values()].filter((v) => v !== undefined))
const listTitle = computed(() => {
  if (selection.value === 'missing') return 'Sans position'
  const [venue] = listedVenues.value
  if (listedVenues.value.length === 1) return venue!.name
  const cities = [...new Set(listed.value.map((e) => e.venue?.city?.name))]
  return cities.length > 2 ? `${cities.length} villes` : cities.join(' et ')
})
const canZoom = computed(() => new Set(listedVenues.value.map((v) => String(pointOf(v)))).size > 1)
const singleVenue = computed(() => (selection.value !== 'missing' && listedVenues.value.length === 1 ? listedVenues.value[0]! : null))

async function onClick(e: { point: { x: number; y: number } }) {
  if (!isReady) return
  const { x, y } = e.point
  const layer = view.value === 'chaleur' ? 'dots' : 'bubbles'
  const near = map!.queryRenderedFeatures([[x - 14, y - 14], [x + 14, y + 14]], { layers: [layer] })
  if (!near.length) return close()
  if (layer === 'dots') return open(near.map((f) => f.properties.id))
  const distance = (f: (typeof near)[number]) => {
    const p = map!.project((f.geometry as Point).coordinates as LngLat)
    return Math.hypot(p.x - x, p.y - y)
  }
  const { properties } = near.reduce((a, b) => (distance(a) < distance(b) ? a : b))
  if (!properties.cluster) return open([properties.id])
  const leaves = await (map!.getSource('venues') as GeoJSONSource).getClusterLeaves(properties.cluster_id, 1000, 0)
  open(leaves.map((leaf) => leaf.properties!.id))
}

/** The place given in the URL is the only one that stays there. */
function forgetUrlPlace() {
  if (route.query.salle) setQuery({ salle: undefined })
}
function open(venueIds: number[]) {
  selection.value = { venueIds: new Set(venueIds) }
  forgetUrlPlace()
}
function openMissing() {
  selection.value = 'missing'
  forgetUrlPlace()
}
function close() {
  selection.value = null
  forgetUrlPlace()
}
function zoomToList() {
  goTo(boundsOf(listedVenues.value.map(pointOf).filter((p) => p !== null)), true)
}

/** ?salle=ID, from the page of a concert. */
function openFromUrl() {
  const id = Number(route.query.salle)
  const venue = events.value.find((e) => e.venue_id === id)?.venue
  const at = pointOf(venue)
  if (!venue || !at) return
  selection.value = { venueIds: new Set([id]) }
  const { top, right, bottom, left } = padding(true)
  map!.easeTo({ center: at, zoom: hasPosition(venue) ? 15 : 11, offset: [(left - right) / 2, (top - bottom) / 2], duration: 0 })
}
</script>

<template>
  <LoadError v-if="status === 'error'" :message="error" @retry="load" />
  <div v-else class="concert-map fixed inset-x-0 top-(--header-height) bottom-(--tabbar-height) isolate" @keydown.esc="close">
    <div ref="container" class="absolute! inset-0 bg-gray-100 dark:bg-gray-900" />
    <div v-if="noBackground" role="alert" class="absolute inset-0 flex flex-col items-center justify-center gap-3 px-6 text-center">
      <p class="font-medium">Le fond de carte ne répond pas</p>
      <Button label="Réessayer" size="small" @click="reloadBackground" />
    </div>

    <div class="pointer-events-none absolute inset-x-3 top-3 flex flex-wrap items-start justify-between gap-2 *:pointer-events-auto">
      <div class="rounded-xl bg-white px-3 py-2 shadow-sm dark:bg-gray-900">
        <h1 class="sr-only">Carte des concerts</h1>
        <p class="text-sm font-medium tabular-nums" role="status">{{ status === 'loading' ? 'Chargement…' : summary }}</p>
        <button v-if="missing.length" type="button" class="cursor-pointer text-sm text-primary touch:min-h-11" @click="openMissing">
          {{ plural(missing.length, 'concert') }} sans position
        </button>
      </div>
      <SelectButton v-model="view" :options="VIEWS" option-label="label" option-value="value" :allow-empty="false" aria-label="Type de carte" />
      <div class="flex w-full gap-1.5">
        <Button v-for="area in AREAS" :key="area.label" :label="area.label" size="small" severity="secondary" class="shadow-sm" @click="close(); goTo(area.bounds)" />
      </div>
    </div>

    <div v-if="years.length" class="absolute inset-x-3 bottom-3 flex items-end gap-3 rounded-xl bg-white p-2.5 shadow-sm dark:bg-gray-900">
      <Button
        :icon="playedYear !== null ? 'pi pi-pause' : 'pi pi-play'"
        rounded
        :aria-label="playedYear !== null ? 'Arrêter' : 'Rejouer les années'"
        class="shrink-0 self-center"
        @click="togglePlay"
      />
      <div class="flex min-w-0 flex-1 gap-px sm:gap-0.5" role="group" aria-label="Années">
        <button
          v-for="{ year, count } in years"
          :key="year"
          type="button"
          class="flex h-16 min-w-0 flex-1 cursor-pointer flex-col justify-end"
          :aria-label="`${year} : ${plural(count, 'concert')}`"
          :aria-pressed="chosenYear === year"
          :title="`${year} : ${plural(count, 'concert')}`"
          @click="toggleYear(year)"
        >
          <span
            class="block min-h-0.5 rounded-t-sm transition-colors"
            :class="isShown(year) ? 'bg-primary' : 'bg-gray-200 dark:bg-gray-700'"
            :style="{ height: `${(count / busiest) * 44}px` }"
          />
          <span class="h-4 text-center text-[11px] leading-4 whitespace-nowrap text-gray-500 dark:text-gray-400">
            <span class="max-sm:hidden">{{ String(year).slice(2) }}</span>
            <span v-if="year % 5 === 0" class="-mx-3 block sm:hidden">{{ year }}</span>
          </span>
        </button>
      </div>
    </div>

    <section
      v-if="selection && listed.length"
      :aria-label="listTitle"
      class="absolute inset-x-3 bottom-3 z-10 flex h-[52%] flex-col rounded-xl bg-white shadow-lg sm:left-auto sm:top-16 sm:bottom-28 sm:h-auto sm:w-88 dark:bg-gray-900"
    >
      <header class="flex items-start gap-2 p-4 pb-3">
        <div class="min-w-0 flex-1">
          <h2 class="text-lg font-semibold leading-tight break-words">{{ listTitle }}</h2>
          <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">
            {{ plural(listed.length, 'concert') }}<template v-if="listedVenues.length > 1">, {{ plural(listedVenues.length, 'salle') }}</template>
          </p>
          <p v-if="singleVenue" class="text-sm text-gray-500 dark:text-gray-400">
            {{ singleVenue.address ?? (hasPosition(singleVenue) ? singleVenue.city?.name : `${singleVenue.city?.name}, position exacte inconnue`) }}
          </p>
        </div>
        <Button v-if="canZoom" icon="pi pi-search-plus" text rounded severity="secondary" aria-label="Zoomer sur ces salles" @click="zoomToList" />
        <Button icon="pi pi-times" text rounded severity="secondary" aria-label="Fermer la liste" @click="close" />
      </header>
      <ul class="min-h-0 flex-1 divide-y divide-gray-100 overflow-y-auto overscroll-contain border-t border-gray-100 dark:divide-gray-800 dark:border-gray-800">
        <li v-for="event in listed" :key="event.id">
          <RouterLink :to="`/event/${event.id}`" class="block px-4 py-2.5 hover:bg-gray-50 dark:hover:bg-gray-800/50">
            <span class="line-clamp-2 font-medium">{{ artistNames(event) }}</span>
            <span class="block text-sm text-gray-500 dark:text-gray-400">
              {{ formatDate(event.event_date) }}<template v-if="listedVenues.length > 1">, {{ event.venue?.name }}</template>
            </span>
          </RouterLink>
        </li>
      </ul>
    </section>
  </div>
</template>

<style>
/* Above the years */
.concert-map .maplibregl-ctrl-bottom-left,
.concert-map .maplibregl-ctrl-bottom-right {
  bottom: 6.25rem;
}
/* Beside the zoom buttons, not under them */
.concert-map .maplibregl-ctrl-bottom-left {
  max-width: calc(100% - 4rem);
}
</style>
