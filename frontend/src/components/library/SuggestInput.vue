<script setup lang="ts" generic="T extends { id: number; name: string }">
import { ref } from 'vue'
import AutoComplete from 'primevue/autocomplete'
import { normalize } from '@/utils/search'
import type { Suggestion } from './helpers'

/** Text field that suggests existing entities and accepts a new name. */
const props = defineProps<{ options: T[] }>()
const model = defineModel<Suggestion<T>>({ required: true })
/** Fired once the user has finished choosing, not on every keystroke. */
const emit = defineEmits<{ commit: [] }>()

const suggestions = ref<T[]>([])
const open = ref(false)

function suggest({ query }: { query: string }) {
  const q = normalize(query.trim())
  suggestions.value = props.options.filter((o) => normalize(o.name).includes(q)) as typeof suggestions.value
}

function onHide() {
  open.value = false
  emit('commit')
}

function onBlur() {
  if (!open.value) emit('commit')
}

// While suggestions are open, Enter picks one instead of submitting the form.
function onEnter(event: KeyboardEvent) {
  if (open.value) event.preventDefault()
}
</script>

<template>
  <AutoComplete v-model="model" :suggestions="suggestions" option-label="name" class="w-full"
    input-class="w-full" empty-search-message="Nouveau nom : créé à l’enregistrement"
    @complete="suggest" @show="open = true" @hide="onHide" @blur="onBlur" @keydown.enter="onEnter" />
</template>
