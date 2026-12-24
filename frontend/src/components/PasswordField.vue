<script setup lang="ts">
import { useId } from 'vue'
import Password from 'primevue/password'

defineProps<{ label: string; autocomplete: 'current-password' | 'new-password' }>()
const model = defineModel<string>({ required: true })
const id = useId()
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <label :for="id" class="text-sm font-medium">{{ label }}</label>
    <Password v-model="model" :input-id="id" :feedback="false" toggle-mask fluid :input-props="{ autocomplete, required: true }" />
  </div>
</template>
