<script setup lang="ts">
defineProps<{ message?: string | null }>()
</script>

<template>
  <p v-if="message" role="alert" data-field-error class="mt-1.5 text-sm text-red-600 dark:text-red-400">{{ message }}</p>
</template>
