<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import LibraryPage, { type LibraryConfig } from '@/components/library/LibraryPage.vue'
import SuggestInput from '@/components/library/SuggestInput.vue'
import {
  formatPeriod, groupEvents, joinParts, resolveCountry, statsOf, upsert, type StatsById, type Suggestion,
} from '@/components/library/helpers'
import { artistService } from '@/services/artistService'
import { countryService } from '@/services/countryService'
import { eventService } from '@/services/eventService'
import type { Artist } from '@/models/Artist'
import type { Country } from '@/models/Country'
import { plural } from '@/utils/format'

const artists = shallowRef<Artist[]>([])
const countries = shallowRef<Country[]>([])
const stats = shallowRef<StatsById>(new Map())

// Derived from `artists`, so the count per country follows every edit.
const rows = computed(() => {
  const perCountry = new Map<number, number>()
  for (const { country_id: id } of artists.value) if (id) perCountry.set(id, (perCountry.get(id) ?? 0) + 1)

  return artists.value.map((artist) => {
    const s = statsOf(stats.value, artist.id)
    return {
      id: artist.id, name: artist.name, country: artist.country ?? null, countryName: artist.country?.name ?? '',
      countryArtists: perCountry.get(artist.country_id ?? 0) ?? 0,
      concerts: s.count, first: s.first, last: s.last, stats: s,
    }
  })
})
type Row = (typeof rows.value)[number]
interface Draft { name: string; country: Suggestion<Country> }

const config: LibraryConfig<Row, Draft> = {
  title: 'Artistes',
  searchLabel: 'Rechercher un artiste ou un pays',
  emptyLabel: 'Aucun artiste pour le moment',
  nameHeader: 'Artiste',
  columns: [
    { field: 'countryName', header: 'Pays', width: '8rem' },
    { field: 'countryArtists', header: 'Artistes du pays', kind: 'number', width: '6.5rem', wide: true },
    { field: 'concerts', header: 'Concerts', kind: 'number', width: '5.5rem' },
    { field: 'first', header: 'Premier', kind: 'date', width: '6.5rem', wide: true },
    { field: 'last', header: 'Dernier', kind: 'date', width: '6.5rem' },
  ],
  sort: { field: 'concerts', order: -1 },
  searchText: (row) => `${row.name} ${row.countryName}`,
  context: (row) => joinParts(row.countryName, formatPeriod(row.first, row.last)) || 'Aucun concert',
  figure: (row) => plural(row.concerts, 'concert'),
  link: (row) => `/artists/${row.id}`,
  items: (row) => [row],
  panel: (row) => ({
    summary: joinParts(
      plural(row.stats.venues.size, 'salle'), plural(row.stats.cities.size, 'ville'),
      plural(row.stats.countries.size, 'pays', 'pays'), formatPeriod(row.first, row.last),
    ),
    events: row.stats.events,
  }),
  eventTitle: (event) => event.venue?.name ?? 'Salle non renseignée',
  eventSubtitle: ({ venue }) => [venue?.city?.name, venue?.city?.country?.name].filter(Boolean).join(', '),

  async load() {
    const [allArtists, events, allCountries] = await Promise.all([
      artistService.getAll(), eventService.getAll(), countryService.getAll(),
    ])
    artists.value = allArtists
    countries.value = allCountries
    stats.value = groupEvents(events, (event) => event.concerts.map((c) => c.artist_id))
  },
  emptyDraft: () => ({ name: '', country: null }),
  toDraft: (row) => ({ name: row.name, country: row.country }),
  isValid: (draft) => draft.name.trim() !== '',
  async save(draft, id) {
    const country = await resolveCountry(draft.country)
    if (country) countries.value = upsert(countries.value, country)
    const name = draft.name.trim()
    const countryId = country?.id ?? null
    const saved = id === null ? await artistService.create(name, countryId) : await artistService.update(id, name, countryId)
    artists.value = upsert(artists.value, saved)
  },
  async remove(row) {
    await artistService.delete(row.id)
    artists.value = artists.value.filter((a) => a.id !== row.id)
  },
  label: (row) => row.name,
}
</script>

<template>
  <LibraryPage :config="config" :rows="rows">
    <template #form="{ draft }">
      <FormField label="Nom"><InputText v-model="draft.name" class="w-full" /></FormField>
      <FormField label="Pays" optional><SuggestInput v-model="draft.country" :options="countries" /></FormField>
    </template>
  </LibraryPage>
</template>
