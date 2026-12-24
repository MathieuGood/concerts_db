<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Button from 'primevue/button'

withDefaults(defineProps<{ valid: boolean; saving: boolean; removable?: boolean; saveLabel?: string }>(), {
  saveLabel: 'Enregistrer',
})
const emit = defineEmits<{ save: []; cancel: []; remove: [] }>()

const formRef = ref<HTMLFormElement | null>(null)
onMounted(() => formRef.value?.querySelector('input')?.focus())

function onEscape(event: KeyboardEvent) {
  // Already handled by an open suggestion list.
  if (!event.defaultPrevented) emit('cancel')
}
</script>

<template>
  <form ref="formRef" class="space-y-4" @submit.prevent="emit('save')" @keydown.esc="onEscape">
    <div class="grid gap-3 sm:grid-cols-2"><slot /></div>
    <div class="flex flex-wrap items-center gap-2">
      <Button type="submit" :label="saveLabel" size="small" :disabled="!valid" :loading="saving" />
      <Button label="Annuler" size="small" severity="secondary" text :disabled="saving" @click="emit('cancel')" />
      <Button v-if="removable" label="Supprimer" size="small" severity="danger" text class="ml-auto"
        :disabled="saving" @click="emit('remove')" />
    </div>
  </form>
</template>
