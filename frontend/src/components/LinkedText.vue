<script setup lang="ts">
import { computed } from 'vue'

/** Plain text whose http(s) addresses are links; everything is rendered as text, never as HTML. */
const props = defineProps<{ text: string }>()

const parts = computed(() =>
  // split() with one capturing group: the addresses are at the odd indexes
  props.text.split(/(https?:\/\/[^\s<>"]*[^\s<>".,;:!?)\]'»])/gi).map((text, i) => ({ text, isLink: i % 2 === 1 })),
)
</script>

<template>
  <p class="whitespace-pre-line break-words"><template v-for="(part, i) in parts" :key="i"><a
    v-if="part.isLink" :href="part.text" target="_blank" rel="noopener noreferrer"
    class="text-primary underline underline-offset-2 break-all">{{ part.text }}</a><template v-else>{{ part.text }}</template></template></p>
</template>
