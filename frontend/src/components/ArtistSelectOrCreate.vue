<script setup lang="ts">
import { shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import EntityPicker from './EntityPicker.vue'
import FormField from '@/components/library/FormField.vue'
import SuggestInput from '@/components/library/SuggestInput.vue'
import { resolveCountry, type Suggestion } from '@/components/library/helpers'
import { artistService } from '@/services/artistService'
import { countryService } from '@/services/countryService'
import type { Artist } from '@/models/Artist'
import type { Country } from '@/models/Country'

defineProps<{ artists: Artist[]; invalid?: boolean }>()
const model = defineModel<number | null>({ required: true })
defineEmits<{ saved: [artist: Artist] }>()

interface Draft { name: string; country: Suggestion<Country> }

const countries = shallowRef<Country[]>([])

async function loadCountries() {
  countries.value = await countryService.getAll()
}

async function save(draft: Draft, id: number | null) {
  const name = draft.name.trim()
  const countryId = (await resolveCountry(draft.country))?.id
  return id === null ? artistService.create(name, countryId) : artistService.update(id, name, countryId)
}
</script>

<template>
  <EntityPicker
    v-model="model"
    :items="artists"
    :item-label="(a: Artist) => a.name"
    label="Artiste"
    placeholder="Choisir un artiste"
    create-label="Nouvel artiste"
    edit-label="Modifier l'artiste"
    :invalid="invalid"
    :prepare="loadCountries"
    :empty-draft="(name: string): Draft => ({ name, country: null })"
    :to-draft="(a: Artist): Draft => ({ name: a.name, country: a.country ?? null })"
    :is-valid="(d: Draft) => d.name.trim() !== ''"
    :save="save"
    @saved="$emit('saved', $event)"
  >
    <template #form="{ draft }">
      <FormField label="Nom">
        <InputText v-model="draft.name" fluid />
      </FormField>
      <FormField label="Pays" optional>
        <SuggestInput v-model="draft.country" :options="countries" />
      </FormField>
    </template>
  </EntityPicker>
</template>
