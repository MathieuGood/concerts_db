<script setup lang="ts">
defineProps<{ label: string; optional?: boolean }>()
</script>

<template>
  <label class="block min-w-0">
    <span class="mb-1 block text-xs font-medium text-gray-500 dark:text-gray-400">
      {{ label }}<span v-if="optional" class="font-normal"> (facultatif)</span>
    </span>
    <slot />
  </label>
</template>
