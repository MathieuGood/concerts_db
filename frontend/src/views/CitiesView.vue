<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import LibraryPage, { type LibraryConfig } from '@/components/library/LibraryPage.vue'
import PlaceField from '@/components/PlaceField.vue'
import SuggestInput from '@/components/library/SuggestInput.vue'
import {
  formatPeriod, groupEvents, isFilled, joinParts, nameTyped, resolveCountry, statsOf, upsert, type StatsById, type Suggestion,
} from '@/components/library/helpers'
import { cityService } from '@/services/cityService'
import { countryService } from '@/services/countryService'
import { eventService } from '@/services/eventService'
import type { City } from '@/models/City'
import type { Country } from '@/models/Country'
import { NO_PLACE, placeOf, type Place } from '@/models/Position'
import { artistNames, plural } from '@/utils/format'

const cities = shallowRef<City[]>([])
const countries = shallowRef<Country[]>([])
const stats = shallowRef<StatsById>(new Map())

const rows = computed(() => cities.value.map((city) => {
  const s = statsOf(stats.value, city.id)
  return {
    id: city.id, name: city.name, place: placeOf(city), country: city.country, countryName: city.country?.name ?? '',
    concerts: s.count, first: s.first, last: s.last, stats: s,
  }
}))
type Row = (typeof rows.value)[number]
interface Draft { name: string; country: Suggestion<Country>; place: Place }

const config: LibraryConfig<Row, Draft> = {
  title: 'Villes',
  searchLabel: 'Rechercher une ville ou un pays',
  emptyLabel: 'Aucune ville pour le moment',
  nameHeader: 'Ville',
  columns: [
    { field: 'countryName', header: 'Pays', width: '9rem' },
    { field: 'concerts', header: 'Concerts', kind: 'number', width: '5.5rem' },
    { field: 'first', header: 'Premier', kind: 'date', width: '6.5rem', wide: true },
    { field: 'last', header: 'Dernier', kind: 'date', width: '6.5rem' },
  ],
  sort: { field: 'concerts', order: -1 },
  searchText: (row) => `${row.name} ${row.countryName}`,
  context: (row) => row.countryName,
  figure: (row) => plural(row.concerts, 'concert'),
  items: (row) => [row],
  panel: (row) => ({
    summary: joinParts(
      plural(row.stats.venues.size, 'salle'), plural(row.stats.artists.size, 'artiste'), formatPeriod(row.first, row.last),
    ),
    events: row.stats.events,
  }),
  eventTitle: artistNames,
  eventSubtitle: (event) => event.venue?.name ?? '',

  async load() {
    const [allCities, events, allCountries] = await Promise.all([
      cityService.getAll(), eventService.getAll(), countryService.getAll(),
    ])
    cities.value = allCities
    countries.value = allCountries
    stats.value = groupEvents(events, (event) => [event.venue?.city_id])
  },
  emptyDraft: () => ({ name: '', country: null, place: { ...NO_PLACE } }),
  async toDraft({ id }) {
    const city = await cityService.getFresh(id)
    return { name: city.name, country: city.country, place: placeOf(city) }
  },
  isValid: (draft) => draft.name.trim() !== '' && isFilled(draft.country),
  async save(draft, id) {
    const country = await resolveCountry(draft.country)
    if (!country) return
    countries.value = upsert(countries.value, country)
    const name = draft.name.trim()
    const { latitude, longitude } = draft.place
    const saved = id === null
      ? await cityService.create(name, country.id, { latitude, longitude })
      : await cityService.update(id, name, country.id, { latitude, longitude })
    cities.value = upsert(cities.value, saved)
  },
  async remove(row) {
    await cityService.delete(row.id)
    cities.value = cities.value.filter((c) => c.id !== row.id)
  },
  label: (row) => row.name,
}
</script>

<template>
  <LibraryPage :config="config" :rows="rows">
    <template #form="{ draft }">
      <FormField label="Nom"><InputText v-model="draft.name" class="w-full" /></FormField>
      <FormField label="Pays"><SuggestInput v-model="draft.country" :options="countries" /></FormField>
      <PlaceField v-model="draft.place" class="sm:col-span-2" city :parts="[draft.name, nameTyped(draft.country)]" />
    </template>
  </LibraryPage>
</template>
