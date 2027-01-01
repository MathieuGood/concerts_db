<script setup lang="ts">
import { computed, onUnmounted, ref, useId, watch, watchEffect } from 'vue'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import { DISCARD, type Ask } from '@/composables/useAsk'
import { useNotify } from '@/composables/useNotify'
import { MEDIA_ICONS, MEDIA_KINDS, mediaLabel, type Media, type MediaKind, type MediaPending } from '@/models/Media'
import { mediaService } from '@/services/mediaService'
import { formatDuration, formatSize } from '@/utils/format'

const props = defineProps<{ eventId: number; media: Media[]; editable: boolean; ask: Ask }>()
/** Changes are saved at once: the parent only has to apply them to what it shows. */
const emit = defineEmits<{ change: [change: (media: Media[]) => Media[]] }>()
const pending = defineModel<MediaPending>('pending', { default: null })

const notify = useNotify()
const uid = useId()

let changes = 0
function change(apply: (media: Media[]) => Media[]) {
  changes++
  emit('change', apply)
}

// ── Adding ────────────────────────────────────────────────────────────────────
const fileInput = ref<HTMLInputElement | null>(null)
const chosen = ref<File[]>([])
const kind = ref<MediaKind>('photo')
const progress = ref(0)
const sending = ref<AbortController | null>(null)

function onFiles(e: Event) {
  const input = e.target as HTMLInputElement
  chosen.value = [...(input.files ?? [])]
  input.value = '' // so that the same file can be chosen again
  const type = chosen.value[0]?.type ?? ''
  kind.value = type.startsWith('image/') ? 'photo' : type.startsWith('video/') ? 'video' : 'other'
}

async function send() {
  const controller = (sending.value = new AbortController())
  try {
    while (chosen.value.length) {
      progress.value = 0
      const added = await mediaService.add(
        props.eventId, chosen.value[0]!, kind.value, (done) => { progress.value = done }, controller.signal,
      )
      chosen.value = chosen.value.slice(1)
      change((media) => [...media.filter((m) => m.id !== added.id), added])
    }
  } catch (e) {
    if (controller.signal.aborted) chosen.value = []
    else notify.error('Envoi impossible', e)
  } finally {
    sending.value = null
  }
}

// The server makes a playable copy of videos and sounds, which can take minutes.
let timer: ReturnType<typeof setTimeout> | undefined
async function follow() {
  const before = changes
  try {
    const media = await mediaService.list(props.eventId)
    // Something was added, corrected or deleted meanwhile: this list may be older.
    if (before === changes) emit('change', () => media)
    else timer = setTimeout(follow, 1000)
  } catch {
    timer = setTimeout(follow, 10_000)
  }
}
watch(() => props.media, (media) => {
  clearTimeout(timer)
  if (props.editable && media.some((m) => m.status === 'processing')) timer = setTimeout(follow, 3000)
}, { immediate: true })

// ── Viewer ────────────────────────────────────────────────────────────────────
const openId = ref<number | null>(null)
defineExpose({ open: (id: number) => { openId.value = id } })
const index = computed(() => props.media.findIndex((m) => m.id === openId.value))
const current = computed(() => props.media[index.value])
const visible = computed({
  get: () => !!current.value,
  set: (open) => { if (!open) close() },
})
async function close() {
  if (question) return
  if (!hasChanges.value || (await askHere(DISCARD))) openId.value = null
}
function move(step: number) {
  const { length } = props.media
  if (length > 1 && !hasChanges.value) openId.value = props.media[(index.value + step + length) % length]!.id
}

// Escape closes one layer at a time. PrimeVue dialogs all listen on the document, so the event dialog
// behind would close too: the key is caught before it gets there.
let question: AbortController | null = null
async function askHere(options: Parameters<Ask>[0]) {
  question = new AbortController()
  const accepted = await props.ask({ ...options, signal: question.signal })
  question = null
  return accepted
}
const isIn = (e: KeyboardEvent, selector: string) => e.target instanceof Element && !!e.target.closest(selector)
function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape' && !isIn(e, '[aria-expanded=true]')) {
    e.stopImmediatePropagation()
    if (question) question.abort()
    else close()
  } else if (!question && !isIn(e, 'input, [role=combobox], video, audio')) {
    if (e.key === 'ArrowLeft') move(-1)
    if (e.key === 'ArrowRight') move(1)
  }
}
watch(visible, (open) => {
  if (open) window.addEventListener('keydown', onKeyDown, true)
  else window.removeEventListener('keydown', onKeyDown, true)
})

onUnmounted(() => {
  clearTimeout(timer)
  sending.value?.abort()
  pending.value = null
  window.removeEventListener('keydown', onKeyDown, true)
})

const draft = ref({ kind: 'photo' as MediaKind, caption: '', is_private: false })
// Not on every new `media`: following a conversion must not erase what is being typed.
watch(openId, () => {
  const m = current.value
  if (m) draft.value = { kind: m.kind, caption: m.caption, is_private: m.is_private }
})
const hasChanges = computed(() => {
  const m = current.value
  const d = draft.value
  return props.editable && !!m && (d.kind !== m.kind || d.caption.trim() !== m.caption || d.is_private !== m.is_private)
})

watchEffect(() => { pending.value = sending.value ? 'upload' : hasChanges.value ? 'edit' : null })
/** As when adding: a ticket is private unless told otherwise. */
function onKindChosen(value: MediaKind) {
  if (value === 'ticket') draft.value.is_private = true
}

const busy = ref(false)
async function save() {
  if (!current.value || !hasChanges.value) return
  busy.value = true
  try {
    const saved = await mediaService.update(current.value.id, draft.value)
    draft.value.caption = saved.caption
    change((media) => media.map((m) => (m.id === saved.id ? saved : m)))
    notify.success('Fichier enregistré')
  } catch (e) {
    notify.error('Enregistrement impossible', e)
  } finally {
    busy.value = false
  }
}

async function remove() {
  const target = current.value
  if (!target) return
  const accepted = await askHere({
    header: 'Supprimer ce fichier ?',
    message: 'L’original sera supprimé aussi. Cette action est définitive.',
    acceptLabel: 'Supprimer',
    danger: true,
  })
  if (!accepted) return
  busy.value = true
  try {
    await mediaService.delete(target.id)
    openId.value = null
    change((media) => media.filter((m) => m.id !== target.id))
    notify.success('Fichier supprimé')
  } catch (e) {
    notify.error('Suppression impossible', e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section v-if="media.length || editable" class="space-y-3">
    <h2 class="font-semibold">Médias</h2>

    <ul v-if="media.length" class="grid grid-cols-3 sm:grid-cols-4 gap-2">
      <li v-for="m in media" :key="m.id">
        <button
          type="button"
          class="relative flex w-full aspect-square flex-col items-center justify-center gap-2 overflow-hidden rounded-lg bg-gray-100 dark:bg-gray-800 cursor-pointer"
          :aria-label="`Ouvrir : ${mediaLabel(m)}`"
          @click="openId = m.id"
        >
          <img v-if="m.thumb_url" :src="m.thumb_url" alt="" loading="lazy" class="size-full object-cover" />
          <template v-else>
            <i
              class="pi text-2xl! text-gray-500 dark:text-gray-400"
              :class="m.status === 'processing' ? 'pi-spin pi-spinner' : MEDIA_ICONS[m.type]"
              aria-hidden="true"
            />
            <span class="w-full truncate px-2 text-xs text-gray-600 dark:text-gray-300">
              {{ m.status === 'processing' ? 'Préparation…' : mediaLabel(m) }}
            </span>
          </template>
          <span v-if="m.type === 'video' && m.thumb_url" class="absolute inset-0 flex items-center justify-center">
            <span class="flex size-10 items-center justify-center rounded-full bg-black/60 text-white">
              <i class="pi pi-play" aria-hidden="true" />
            </span>
          </span>
          <span v-if="m.duration && m.status === 'ready'" class="absolute bottom-1 right-1 rounded bg-black/60 px-1 text-xs text-white tabular-nums">
            {{ formatDuration(m.duration) }}
          </span>
          <span
            v-if="m.is_private"
            class="absolute top-1 right-1 flex size-6 items-center justify-center rounded-full bg-black/60 text-white"
            title="Visible seulement par vous"
          >
            <i class="pi pi-lock text-xs!" aria-hidden="true" />
          </span>
        </button>
      </li>
    </ul>

    <template v-if="editable">
      <input ref="fileInput" type="file" multiple hidden @change="onFiles" />
      <Button
        v-if="!chosen.length"
        icon="pi pi-plus"
        label="Ajouter des fichiers"
        size="small"
        severity="secondary"
        @click="fileInput?.click()"
      />
      <div v-else class="space-y-3 rounded-lg border border-gray-200 dark:border-gray-700 p-3">
        <div v-if="sending" class="space-y-2" role="status">
          <p class="flex justify-between gap-3 text-sm">
            <span class="truncate">{{ chosen[0]!.name }}</span>
            <span class="shrink-0 tabular-nums">{{ Math.floor(progress * 100) }} %</span>
          </p>
          <div class="h-1.5 overflow-hidden rounded-full bg-gray-200 dark:bg-gray-700">
            <div class="h-full bg-primary transition-[width]" :style="{ width: `${progress * 100}%` }" />
          </div>
          <p class="text-sm text-gray-500 dark:text-gray-400">
            Gardez cette page ouverte.<template v-if="chosen.length > 1"> Encore {{ chosen.length }} fichiers.</template>
          </p>
        </div>
        <div v-else>
          <label :for="`${uid}-kind`" class="block mb-1.5 text-sm font-medium">
            {{ chosen.length > 1 ? `Type des ${chosen.length} fichiers` : 'Type du fichier' }}
          </label>
          <Select v-model="kind" :label-id="`${uid}-kind`" aria-label="Type" :options="MEDIA_KINDS" option-label="label" option-value="value" fluid />
          <p class="mt-1.5 text-sm text-gray-500 dark:text-gray-400">
            {{ kind === 'ticket' ? 'Un billet n’est visible que par vous.' : 'Visible par tous. L’original des photos, vidéos et sons reste réservé à vous.' }}
          </p>
        </div>
        <div class="flex justify-end gap-2">
          <Button label="Annuler" size="small" severity="secondary" text @click="sending ? sending.abort() : (chosen = [])" />
          <Button v-if="!sending" label="Envoyer" size="small" @click="send" />
        </div>
      </div>
    </template>

    <Dialog
      v-model:visible="visible"
      modal
      dismissable-mask
      :draggable="false"
      :header="current ? mediaLabel(current) : ''"
      class="w-[min(64rem,calc(100vw-1rem))]"
      @keydown.esc.stop
    >
      <div v-if="current" class="space-y-4">
        <div class="relative">
          <video
            v-if="current.type === 'video' && current.url"
            :key="current.id"
            :src="current.url"
            :poster="current.thumb_url ?? undefined"
            controls
            playsinline
            preload="metadata"
            class="mx-auto w-full max-h-[65dvh] rounded-md bg-black"
          />
          <audio v-else-if="current.type === 'audio' && current.url" :key="current.id" :src="current.url" controls class="w-full" />
          <img
            v-else-if="current.url"
            :key="current.id"
            :src="current.url"
            :width="current.width ?? undefined"
            :height="current.height ?? undefined"
            :alt="mediaLabel(current)"
            class="mx-auto h-auto w-auto max-w-full max-h-[65dvh] rounded-md"
          />
          <div v-else class="flex flex-col items-center gap-3 py-12 text-center text-gray-500 dark:text-gray-400">
            <i class="pi text-4xl!" :class="current.status === 'processing' ? 'pi-spin pi-spinner' : MEDIA_ICONS[current.type]" aria-hidden="true" />
            <p>{{ current.status === 'processing' ? 'Fichier bien reçu. Préparation de la lecture…' : 'Pas d’aperçu pour ce fichier.' }}</p>
          </div>
        </div>

        <div class="flex flex-wrap items-center justify-between gap-2">
          <Button
            v-if="current.original_url"
            as="a"
            :href="current.original_url"
            :target="current.type === 'pdf' ? '_blank' : undefined"
            rel="noopener"
            :icon="current.type === 'pdf' ? 'pi pi-external-link' : 'pi pi-download'"
            :label="`${current.type === 'pdf' ? 'Ouvrir le PDF' : 'Original'} (${formatSize(current.size ?? 0)})`"
            size="small"
            severity="secondary"
          />
          <div v-if="media.length > 1" class="ml-auto flex items-center gap-1">
            <Button icon="pi pi-chevron-left" text rounded severity="secondary" aria-label="Fichier précédent" :disabled="hasChanges" @click="move(-1)" />
            <span class="text-sm tabular-nums">{{ index + 1 }} / {{ media.length }}</span>
            <Button icon="pi pi-chevron-right" text rounded severity="secondary" aria-label="Fichier suivant" :disabled="hasChanges" @click="move(1)" />
          </div>
        </div>

        <form v-if="editable" class="grid gap-3 border-t border-gray-100 dark:border-gray-800 pt-4 sm:grid-cols-[10rem_1fr]" @submit.prevent="save">
          <Select v-model="draft.kind" :options="MEDIA_KINDS" option-label="label" option-value="value" aria-label="Type" fluid @update:model-value="onKindChosen" />
          <InputText v-model="draft.caption" placeholder="Légende" aria-label="Légende" autocomplete="off" fluid />
          <label class="flex items-center gap-2 text-sm sm:col-span-2 touch:min-h-11">
            <Checkbox v-model="draft.is_private" binary /> Visible seulement par moi
          </label>
          <div class="flex justify-between gap-2 sm:col-span-2">
            <Button type="button" icon="pi pi-trash" label="Supprimer" severity="danger" text size="small" class="-ml-2" :disabled="busy" @click="remove" />
            <Button type="submit" label="Enregistrer" size="small" :loading="busy" :disabled="!hasChanges" />
          </div>
        </form>
      </div>
    </Dialog>
  </section>
</template>
