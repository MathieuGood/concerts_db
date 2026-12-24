<script setup lang="ts">
import InputText from 'primevue/inputtext'
import InputNumber from 'primevue/inputnumber'
import EntityPicker from './EntityPicker.vue'
import FormField from '@/components/library/FormField.vue'
import { festivalService } from '@/services/festivalService'
import { festivalName } from '@/utils/format'
import type { Festival } from '@/models/Festival'

defineProps<{ festivals: Festival[] }>()
const model = defineModel<number | null>({ required: true })
defineEmits<{ saved: [festival: Festival] }>()

interface Draft { name: string; year: number | null }

function save(draft: Draft, id: number | null) {
  const name = draft.name.trim()
  return id === null ? festivalService.create(name, draft.year) : festivalService.update(id, name, draft.year)
}
</script>

<template>
  <EntityPicker
    v-model="model"
    :items="festivals"
    :item-label="festivalName"
    label="Festival"
    placeholder="Aucun festival"
    create-label="Nouveau festival"
    edit-label="Modifier le festival"
    clearable
    :empty-draft="(name: string): Draft => ({ name, year: null })"
    :to-draft="(f: Festival): Draft => ({ name: f.name, year: f.year ?? null })"
    :is-valid="(d: Draft) => d.name.trim() !== ''"
    :save="save"
    @saved="$emit('saved', $event)"
  >
    <template #form="{ draft }">
      <FormField label="Nom">
        <InputText v-model="draft.name" fluid />
      </FormField>
      <FormField label="Année" optional>
        <InputNumber v-model="draft.year" :use-grouping="false" :min="1900" :max="2100" fluid />
      </FormField>
    </template>
  </EntityPicker>
</template>
