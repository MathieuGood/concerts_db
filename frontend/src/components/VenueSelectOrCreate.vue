<script setup lang="ts">
import { shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import EntityPicker from './EntityPicker.vue'
import FormField from '@/components/library/FormField.vue'
import SuggestInput from '@/components/library/SuggestInput.vue'
import PlaceField from './PlaceField.vue'
import { isFilled, nameTyped, resolveCity, resolveCountry, type Suggestion } from '@/components/library/helpers'
import { cityService } from '@/services/cityService'
import { countryService } from '@/services/countryService'
import { venueService } from '@/services/venueService'
import { normalize } from '@/utils/search'
import type { City } from '@/models/City'
import type { Country } from '@/models/Country'
import { NO_PLACE, placeOf, type Place } from '@/models/Position'
import type { Venue } from '@/models/Venue'

defineProps<{ venues: Venue[]; invalid?: boolean }>()
const model = defineModel<number | null>({ required: true })
defineEmits<{ saved: [venue: Venue] }>()

interface Draft { name: string; country: Suggestion<Country>; city: Suggestion<City>; place: Place }

const countries = shallowRef<Country[]>([])
const cities = shallowRef<City[]>([])

async function loadPlaces() {
  ;[countries.value, cities.value] = await Promise.all([countryService.getAll(), cityService.getAll()])
}

function venueLabel(v: Venue): string {
  return v.city ? `${v.name}, ${v.city.name}` : v.name
}

// The country may be typed rather than picked: it is compared by name.
function isInCountry(city: City, country: Suggestion<Country>) {
  const name = typeof country === 'string' ? country : country?.name ?? ''
  return normalize(city.country.name) === normalize(name.trim())
}

function citiesOf(country: Suggestion<Country>) {
  return isFilled(country) ? cities.value.filter((city) => isInCountry(city, country)) : cities.value
}

function onCountryChosen(draft: Draft) {
  if (!isFilled(draft.country) || !draft.city || typeof draft.city === 'string') return
  if (!isInCountry(draft.city, draft.country)) draft.city = null
}

function onCityChosen(draft: Draft) {
  if (draft.city && typeof draft.city !== 'string' && !isFilled(draft.country)) draft.country = draft.city.country
}

function isValid({ name, country, city }: Draft) {
  return name.trim() !== '' && isFilled(country) && isFilled(city)
    && (typeof city === 'string' || isInCountry(city!, country))
}

async function toDraft({ id }: Venue): Promise<Draft> {
  const v = await venueService.getFresh(id)
  return { name: v.name, country: v.city?.country ?? null, city: v.city ?? null, place: placeOf(v) }
}

async function save(draft: Draft, id: number | null) {
  const country = await resolveCountry(draft.country)
  if (!country || !draft.city) throw new Error('Indiquez le pays et la ville.')
  const city = await resolveCity(draft.city, country)
  const name = draft.name.trim()
  return id === null ? venueService.create(name, city.id, draft.place) : venueService.update(id, name, city.id, draft.place)
}
</script>

<template>
  <EntityPicker
    v-model="model"
    :items="venues"
    :item-label="venueLabel"
    label="Salle"
    placeholder="Choisir une salle"
    create-label="Nouvelle salle"
    edit-label="Modifier la salle"
    :invalid="invalid"
    :prepare="loadPlaces"
    :empty-draft="(name: string): Draft => ({ name, country: null, city: null, place: { ...NO_PLACE } })"
    :to-draft="toDraft"
    :is-valid="isValid"
    :save="save"
    @saved="$emit('saved', $event)"
  >
    <template #form="{ draft }">
      <FormField label="Nom" class="sm:col-span-2">
        <InputText v-model="draft.name" fluid />
      </FormField>
      <FormField label="Pays">
        <SuggestInput v-model="draft.country" :options="countries" @commit="onCountryChosen(draft)" />
      </FormField>
      <FormField label="Ville">
        <SuggestInput v-model="draft.city" :options="citiesOf(draft.country)" @commit="onCityChosen(draft)" />
      </FormField>
      <PlaceField v-model="draft.place" class="sm:col-span-2" :parts="[draft.name, nameTyped(draft.city), nameTyped(draft.country)]" />
    </template>
  </EntityPicker>
</template>
