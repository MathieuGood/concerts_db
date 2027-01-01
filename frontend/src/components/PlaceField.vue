<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import { useNotify } from '@/composables/useNotify'
import { hasPosition, type Place } from '@/models/Position'
import { geocodeService, type GeocodeResult } from '@/services/geocodeService'

/** Address and position of a venue, or position of a city. The position is found from the address, then adjusted on the map. */
const props = defineProps<{
  /** What to search for when there is no address: name, city, country. */
  parts: string[]
  city?: boolean
}>()
const model = defineModel<Place>({ required: true })

const PinMap = defineAsyncComponent(() => import('./PinMap.vue'))
const notify = useNotify()

const results = ref<GeocodeResult[] | null>(null)
const searching = ref(false)
const position = computed(() => (hasPosition(model.value) ? model.value : null))
const address = computed({
  get: () => model.value.address ?? '',
  set: (value) => { model.value = { ...model.value, address: value || null } },
})

async function search() {
  const typed = address.value.trim()
  // A street alone is not enough: add the city, unless the address already has it.
  const [name = '', ...where] = props.parts.filter(Boolean)
  const q = [typed || name, ...where.filter((w) => !typed.toLowerCase().includes(w.toLowerCase()))].join(', ')
  if (searching.value || q.length < 2) return
  searching.value = true
  try {
    results.value = await geocodeService.search(q)
    if (props.city && results.value[0]) choose(results.value[0])
  } catch (e) {
    notify.error('Recherche impossible', e)
  } finally {
    searching.value = false
  }
}

/** What was typed stays: the address found is often less precise. */
function choose({ address, latitude, longitude }: GeocodeResult) {
  model.value = { address: props.city ? null : model.value.address || address, latitude, longitude }
  results.value = null
}
function move(latitude: number | null, longitude: number | null) {
  model.value = { ...model.value, latitude, longitude }
}
</script>

<template>
  <div class="space-y-2">
    <div class="flex items-end gap-2">
      <FormField v-if="!city" label="Adresse" optional class="flex-1">
        <InputText v-model="address" autocomplete="off" fluid @keydown.enter.prevent="search" />
      </FormField>
      <Button
        type="button"
        icon="pi pi-map-marker"
        :label="position && !results ? 'Relocaliser' : 'Localiser'"
        size="small"
        severity="secondary"
        class="shrink-0"
        :loading="searching"
        @click="search"
      />
    </div>

    <div v-if="results" role="status">
      <p v-if="!results.length" class="text-sm text-gray-500 dark:text-gray-400">
        Aucun résultat. Essayez avec la rue et le code postal, ou placez le repère sur la carte.
      </p>
      <ul v-else class="divide-y divide-gray-100 dark:divide-gray-800 rounded-lg border border-gray-200 dark:border-gray-700">
        <li v-for="(r, i) in results" :key="i">
          <button type="button" class="w-full cursor-pointer px-3 py-2 text-left text-sm touch:min-h-11 hover:bg-gray-100 dark:hover:bg-gray-800" @click="choose(r)">
            {{ r.label }}
          </button>
        </li>
      </ul>
    </div>

    <template v-if="position || results?.length === 0">
      <PinMap :position="position" @move="move" />
      <div class="flex items-center justify-between gap-2 text-sm text-gray-500 dark:text-gray-400">
        <p>Touchez la carte ou déplacez le repère pour ajuster.</p>
        <Button v-if="position" type="button" label="Retirer" size="small" severity="secondary" text @click="move(null, null)" />
      </div>
    </template>
  </div>
</template>
