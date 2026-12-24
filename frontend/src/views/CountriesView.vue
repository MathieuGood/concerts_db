<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import LibraryPage, { type LibraryConfig } from '@/components/library/LibraryPage.vue'
import {
  formatPeriod, groupEvents, joinParts, statsOf, upsert, venueAndCity, type StatsById,
} from '@/components/library/helpers'
import { countryService } from '@/services/countryService'
import { eventService } from '@/services/eventService'
import type { Country } from '@/models/Country'
import { artistNames, plural } from '@/utils/format'

const countries = shallowRef<Country[]>([])
const stats = shallowRef<StatsById>(new Map())

const rows = computed(() => countries.value.map((country) => {
  const s = statsOf(stats.value, country.id)
  return {
    id: country.id, name: country.name,
    concerts: s.count, cities: s.cities.size, first: s.first, last: s.last, stats: s,
  }
}))
type Row = (typeof rows.value)[number]
interface Draft { name: string }

const config: LibraryConfig<Row, Draft> = {
  title: 'Pays',
  searchLabel: 'Rechercher un pays',
  emptyLabel: 'Aucun pays pour le moment',
  nameHeader: 'Pays',
  columns: [
    { field: 'cities', header: 'Villes', kind: 'number', width: '5rem' },
    { field: 'concerts', header: 'Concerts', kind: 'number', width: '5.5rem' },
    { field: 'first', header: 'Premier', kind: 'date', width: '6.5rem', wide: true },
    { field: 'last', header: 'Dernier', kind: 'date', width: '6.5rem' },
  ],
  sort: { field: 'concerts', order: -1 },
  searchText: (row) => row.name,
  context: (row) => joinParts(plural(row.cities, 'ville'), plural(row.stats.venues.size, 'salle')),
  figure: (row) => plural(row.concerts, 'concert'),
  items: (row) => [row],
  panel: (row) => ({
    summary: joinParts(
      plural(row.cities, 'ville'), plural(row.stats.venues.size, 'salle'), plural(row.stats.artists.size, 'artiste'),
      formatPeriod(row.first, row.last),
    ),
    events: row.stats.events,
  }),
  eventTitle: artistNames,
  eventSubtitle: venueAndCity,

  async load() {
    const [allCountries, events] = await Promise.all([countryService.getAll(), eventService.getAll()])
    countries.value = allCountries
    stats.value = groupEvents(events, (event) => [event.venue?.city?.country_id])
  },
  emptyDraft: () => ({ name: '' }),
  toDraft: (row) => ({ name: row.name }),
  isValid: (draft) => draft.name.trim() !== '',
  async save(draft, id) {
    const name = draft.name.trim()
    const saved = id === null ? await countryService.create(name) : await countryService.update(id, name)
    countries.value = upsert(countries.value, saved)
  },
  async remove(row) {
    await countryService.delete(row.id)
    countries.value = countries.value.filter((c) => c.id !== row.id)
  },
  label: (row) => row.name,
}
</script>

<template>
  <LibraryPage :config="config" :rows="rows">
    <template #form="{ draft }">
      <FormField label="Nom"><InputText v-model="draft.name" class="w-full" /></FormField>
    </template>
  </LibraryPage>
</template>
