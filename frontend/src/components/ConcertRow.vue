<script setup lang="ts">
import { ref } from 'vue'
import Button from 'primevue/button'
import Textarea from 'primevue/textarea'
import FieldError from './FieldError.vue'
import ArtistSelectOrCreate from './ArtistSelectOrCreate.vue'
import type { ConcertFormData } from '@/models/Event'
import type { Artist } from '@/models/Artist'

defineProps<{ artists: Artist[]; removable: boolean; error?: string | null }>()
const concert = defineModel<ConcertFormData>({ required: true })
const emit = defineEmits<{ remove: []; 'artist-saved': [artist: Artist] }>()

const showComments = ref(!!concert.value.comments)
const showSetlist = ref(!!concert.value.setlist)

function update<K extends keyof ConcertFormData>(field: K, value: ConcertFormData[K]) {
  concert.value = { ...concert.value, [field]: value }
}

const toggleClass = (active: boolean) => [
  'min-h-8 touch:min-h-11 px-3 rounded-full inline-flex items-center gap-1.5 text-sm cursor-pointer transition-colors',
  active
    ? 'bg-primary/10 text-primary font-medium'
    : 'text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800',
]
</script>

<template>
  <div class="py-3 space-y-1">
    <div class="flex items-start gap-1">
      <ArtistSelectOrCreate
        class="flex-1 min-w-0"
        :model-value="concert.artist_id"
        :artists="artists"
        :invalid="!!error"
        @update:model-value="update('artist_id', $event)"
        @saved="emit('artist-saved', $event)"
      />
      <Button
        v-if="removable"
        icon="pi pi-times"
        text
        rounded
        severity="secondary"
        aria-label="Retirer cet artiste"
        @click="emit('remove')"
      />
    </div>
    <FieldError :message="error" />

    <div class="flex flex-wrap items-center gap-1 -ml-3">
      <button type="button" :aria-pressed="concert.i_played" :class="toggleClass(concert.i_played)"
        @click="update('i_played', !concert.i_played)">
        <i class="pi pi-microphone text-xs!" aria-hidden="true" />J'ai joué
      </button>
      <button type="button" :aria-expanded="showComments" :class="toggleClass(!!concert.comments)"
        @click="showComments = !showComments">
        <i class="pi pi-comment text-xs!" aria-hidden="true" />Commentaire
      </button>
      <button type="button" :aria-expanded="showSetlist" :class="toggleClass(!!concert.setlist)"
        @click="showSetlist = !showSetlist">
        <i class="pi pi-list text-xs!" aria-hidden="true" />Setlist
      </button>
    </div>

    <Textarea
      v-if="showComments"
      :model-value="concert.comments"
      aria-label="Commentaire sur ce concert"
      placeholder="Commentaire"
      rows="2"
      auto-resize
      fluid
      @update:model-value="update('comments', $event ?? '')"
    />
    <Textarea
      v-if="showSetlist"
      :model-value="concert.setlist"
      aria-label="Setlist"
      placeholder="Un morceau par ligne"
      rows="5"
      auto-resize
      fluid
      @update:model-value="update('setlist', $event ?? '')"
    />
  </div>
</template>
