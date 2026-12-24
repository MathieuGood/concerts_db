<script setup lang="ts">
import Button from 'primevue/button'

defineProps<{ message: string }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div role="alert" class="text-center py-16 px-4 space-y-4">
    <div>
      <p class="font-medium">Chargement impossible</p>
      <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">{{ message }}</p>
    </div>
    <Button label="Réessayer" icon="pi pi-refresh" size="small" severity="secondary" outlined @click="$emit('retry')" />
  </div>
</template>
