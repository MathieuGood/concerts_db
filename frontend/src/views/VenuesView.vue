<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import LibraryPage, { type LibraryConfig } from '@/components/library/LibraryPage.vue'
import PlaceField from '@/components/PlaceField.vue'
import SuggestInput from '@/components/library/SuggestInput.vue'
import {
  formatPeriod, groupEvents, isFilled, joinParts, nameTyped, resolveCity, resolveCountry, statsOf, upsert, type StatsById, type Suggestion,
} from '@/components/library/helpers'
import { cityService } from '@/services/cityService'
import { countryService } from '@/services/countryService'
import { eventService } from '@/services/eventService'
import { venueService } from '@/services/venueService'
import type { City } from '@/models/City'
import type { Country } from '@/models/Country'
import { NO_PLACE, placeOf, type Place } from '@/models/Position'
import type { Venue } from '@/models/Venue'
import { normalize } from '@/utils/search'
import { artistNames, plural } from '@/utils/format'

const venues = shallowRef<Venue[]>([])
const cities = shallowRef<City[]>([])
const countries = shallowRef<Country[]>([])
const stats = shallowRef<StatsById>(new Map())

const rows = computed(() => venues.value.map((venue) => {
  const s = statsOf(stats.value, venue.id)
  return {
    id: venue.id, name: venue.name, city: venue.city ?? null, place: placeOf(venue),
    cityName: venue.city?.name ?? '', countryName: venue.city?.country?.name ?? '',
    concerts: s.count, first: s.first, last: s.last, stats: s,
  }
}))
type Row = (typeof rows.value)[number]
interface Draft { name: string; country: Suggestion<Country>; city: Suggestion<City>; place: Place }

function nameOf(value: Suggestion<Country>) {
  return normalize((typeof value === 'string' ? value : value?.name ?? '').trim())
}
function isInCountry(city: City, country: Suggestion<Country>) {
  return nameOf(city.country) === nameOf(country)
}

function citiesOf(country: Suggestion<Country>) {
  return isFilled(country) ? cities.value.filter((city) => isInCountry(city, country)) : cities.value
}

/** Picking a city fills in its country. */
function onCityChosen(draft: Draft) {
  if (draft.city && typeof draft.city !== 'string' && !isFilled(draft.country)) draft.country = draft.city.country
}

/** An existing city is dropped only once another country has been chosen. */
function onCountryChosen(draft: Draft) {
  if (!isFilled(draft.country) || !draft.city || typeof draft.city === 'string') return
  if (!isInCountry(draft.city, draft.country)) draft.city = null
}

const config: LibraryConfig<Row, Draft> = {
  title: 'Salles',
  searchLabel: 'Rechercher une salle ou une ville',
  emptyLabel: 'Aucune salle pour le moment',
  nameHeader: 'Salle',
  columns: [
    { field: 'cityName', header: 'Ville', width: '8rem' },
    { field: 'countryName', header: 'Pays', width: '7rem', wide: true },
    { field: 'concerts', header: 'Concerts', kind: 'number', width: '5.5rem' },
    { field: 'first', header: 'Premier', kind: 'date', width: '6.5rem', wide: true },
    { field: 'last', header: 'Dernier', kind: 'date', width: '6.5rem' },
  ],
  sort: { field: 'concerts', order: -1 },
  searchText: (row) => `${row.name} ${row.cityName} ${row.countryName}`,
  context: (row) => [row.cityName, row.countryName].filter(Boolean).join(', '),
  figure: (row) => plural(row.concerts, 'concert'),
  items: (row) => [row],
  panel: (row) => ({
    summary: joinParts(row.place.address, plural(row.stats.artists.size, 'artiste'), formatPeriod(row.first, row.last)),
    events: row.stats.events,
  }),
  eventTitle: artistNames,

  async load() {
    const [allVenues, events, allCities, allCountries] = await Promise.all([
      venueService.getAll(), eventService.getAll(), cityService.getAll(), countryService.getAll(),
    ])
    venues.value = allVenues
    cities.value = allCities
    countries.value = allCountries
    stats.value = groupEvents(events, (event) => [event.venue_id])
  },
  emptyDraft: () => ({ name: '', country: null, city: null, place: { ...NO_PLACE } }),
  async toDraft({ id }) {
    const venue = await venueService.getFresh(id)
    return { name: venue.name, country: venue.city?.country ?? null, city: venue.city ?? null, place: placeOf(venue) }
  },
  isValid: ({ name, country, city }) =>
    name.trim() !== '' && isFilled(country) && isFilled(city)
    && (typeof city === 'string' || isInCountry(city!, country)),
  async save(draft, id) {
    const country = await resolveCountry(draft.country)
    if (!country || !draft.city) return
    countries.value = upsert(countries.value, country)
    const city = await resolveCity(draft.city, country)
    cities.value = upsert(cities.value, city)
    const name = draft.name.trim()
    const saved = id === null ? await venueService.create(name, city.id, draft.place) : await venueService.update(id, name, city.id, draft.place)
    venues.value = upsert(venues.value, saved)
  },
  async remove(row) {
    await venueService.delete(row.id)
    venues.value = venues.value.filter((v) => v.id !== row.id)
  },
  label: (row) => row.name,
}
</script>

<template>
  <LibraryPage :config="config" :rows="rows">
    <template #form="{ draft }">
      <FormField label="Nom" class="sm:col-span-2">
        <InputText v-model="draft.name" class="w-full" />
      </FormField>
      <FormField label="Pays">
        <SuggestInput v-model="draft.country" :options="countries" @commit="onCountryChosen(draft)" />
      </FormField>
      <FormField label="Ville">
        <SuggestInput v-model="draft.city" :options="citiesOf(draft.country)" @commit="onCityChosen(draft)" />
      </FormField>
      <PlaceField v-model="draft.place" class="sm:col-span-2" :parts="[draft.name, nameTyped(draft.city), nameTyped(draft.country)]" />
    </template>
  </LibraryPage>
</template>
