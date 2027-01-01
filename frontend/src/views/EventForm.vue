<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import DatePicker from 'primevue/datepicker'
import InputText from 'primevue/inputtext'
import Textarea from 'primevue/textarea'
import Button from 'primevue/button'
import ProgressSpinner from 'primevue/progressspinner'
import AttendeeMultiSelect from '@/components/AttendeeMultiSelect.vue'
import ConcertRow from '@/components/ConcertRow.vue'
import EventDetails from '@/components/EventDetails.vue'
import FieldError from '@/components/FieldError.vue'
import FestivalSelectOrCreate from '@/components/FestivalSelectOrCreate.vue'
import LoadError from '@/components/LoadError.vue'
import VenueSelectOrCreate from '@/components/VenueSelectOrCreate.vue'
import { upsert } from '@/components/library/helpers'
import { ApiError } from '@/services/api'
import { eventService, buildPayload, toIsoDate } from '@/services/eventService'
import { venueService } from '@/services/venueService'
import { festivalService } from '@/services/festivalService'
import { artistService } from '@/services/artistService'
import { attendeeService } from '@/services/attendeeService'
import { DISCARD, useAsk } from '@/composables/useAsk'
import { useAuth } from '@/composables/useAuth'
import { provideNestedForms } from '@/composables/useNestedForms'
import { useGoBack } from '@/composables/useGoBack'
import { useNotify } from '@/composables/useNotify'
import type { Venue } from '@/models/Venue'
import type { Festival } from '@/models/Festival'
import type { Artist } from '@/models/Artist'
import type { Attendee } from '@/models/Attendee'
import type { ConcertFormData, Event } from '@/models/Event'
import type { MediaPending } from '@/models/Media'

/** Content of the event dialog. `eventId` is null for a new event. */
const props = defineProps<{
  eventId: number | null
  /** Updates the list behind the dialog, when a change ends after the dialog was closed. */
  refreshList: () => Promise<void>
}>()

const route = useRoute()
const router = useRouter()
const notify = useNotify()
const ask = useAsk()
const goBack = useGoBack()
const { user, isAdmin } = useAuth()
const nestedForms = provideNestedForms()

const eventData = shallowRef<Event | null>(null)

const isOwner = computed(() => !!user.value && eventData.value?.user_id === user.value.id)
/** People are private: an admin can only keep or remove those of another owner. Old events have no owner. */
const canAddPeople = computed(() => props.eventId === null || isOwner.value || eventData.value?.user_id === null)
const canEdit = computed(() => !!user.value && (props.eventId === null || isAdmin.value || isOwner.value))
// The URL is the only source of the edit mode: a reload or a shared link opens the same thing.
const isEditMode = computed(() => props.eventId === null || (route.query.edit === 'true' && canEdit.value))

// ── Form state ────────────────────────────────────────────────────────────────
const form = reactive({
  name: '',
  event_date: null as Date | null,
  comments: '',
  venue_id: null as number | null,
  festival_id: null as number | null,
  attendees_ids: [] as number[],
  concerts: [] as ConcertFormData[],
})

let nextKey = 0
function newConcert(): ConcertFormData {
  return { key: nextKey++, id: null, artist_id: null, comments: '', setlist: '', i_played: false }
}

/** Puts the form back to the loaded event, or to an empty one. */
function resetForm() {
  const event = eventData.value
  Object.assign(form, {
    name: event?.name ?? '',
    event_date: event ? new Date(`${event.event_date}T00:00:00`) : null,
    comments: event?.comments ?? '',
    venue_id: event?.venue_id ?? null,
    festival_id: event?.festival_id ?? null,
    attendees_ids: event?.attendees?.map((a) => a.id) ?? [],
    concerts: event
      ? event.concerts.map((c) => ({
          key: nextKey++,
          id: c.id,
          artist_id: c.artist_id,
          comments: c.comments ?? '',
          setlist: c.setlist ?? '',
          i_played: c.i_played ?? false,
        }))
      : [newConcert()],
  })
  pristine = serialize()
}

function serialize(): string {
  return JSON.stringify({ ...form, attendees_ids: [...form.attendees_ids].sort((a, b) => a - b) })
}
let pristine = serialize()
let finished = false // created or deleted: nothing left to lose
const mediaPending = ref<MediaPending>(null)
const hasChanges = () =>
  isEditMode.value && !finished && (nestedForms.open.value.size > 0 || serialize() !== pristine)

/** Renaming from a picker is saved at once: the event shown after "Annuler" must follow. */
function patchEvent(change: (event: Event) => Partial<Event>) {
  if (eventData.value) eventData.value = { ...eventData.value, ...change(eventData.value) }
}
function onVenueSaved(venue: Venue) {
  venues.value = upsert(venues.value, venue)
  patchEvent((e) => (e.venue_id === venue.id ? { venue } : {}))
}
function onFestivalSaved(festival: Festival) {
  festivals.value = upsert(festivals.value, festival)
  patchEvent((e) => (e.festival_id === festival.id ? { festival } : {}))
}
function onArtistSaved(artist: Artist) {
  artists.value = upsert(artists.value, artist)
  patchEvent((e) => ({ concerts: e.concerts.map((c) => (c.artist_id === artist.id ? { ...c, artist } : c)) }))
}

// ── Loading ───────────────────────────────────────────────────────────────────
const venues = shallowRef<Venue[]>([])
const festivals = shallowRef<Festival[]>([])
const artists = shallowRef<Artist[]>([])
const attendees = shallowRef<Attendee[]>([])

const loading = ref(true)
const loadError = ref('')
const notFound = ref(false)

/** Lists offered by the form; reading an event does not need them. */
async function loadReferences() {
  const [allVenues, allFestivals, allArtists, people] = await Promise.all([
    venueService.getAll(),
    festivalService.getAll(),
    artistService.getAll(),
    canAddPeople.value ? attendeeService.getAll() : [],
  ])
  venues.value = allVenues
  festivals.value = allFestivals
  artists.value = allArtists
  // Those already on the event may not be ours
  attendees.value = (eventData.value?.attendees ?? []).reduce(upsert, people)
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    if (props.eventId !== null) {
      eventData.value = await (route.query.edit ? eventService.getFresh : eventService.getOne)(props.eventId)
      if (route.query.edit && !canEdit.value) leaveEditMode()
    }
    if (isEditMode.value) await loadReferences()
    resetForm()
  } catch (e: unknown) {
    notFound.value = e instanceof ApiError && e.status === 404
    loadError.value = e instanceof Error ? e.message : 'Erreur inconnue.'
    if (!notFound.value) notify.error('Chargement impossible', e)
  } finally {
    loading.value = false
  }
  if (props.eventId === null && !isTouch) {
    await nextTick()
    datePickerRef.value?.$el.querySelector('input')?.focus()
  }
}
onMounted(load)

// ── Edit mode ─────────────────────────────────────────────────────────────────
const rootRef = ref<HTMLElement | null>(null)
const opening = ref(false)

// The dialog can be closed while a request is running: its answer must not navigate any more.
let isOpen = true
onUnmounted(() => { isOpen = false })

async function startEdit() {
  if (props.eventId === null) return
  opening.value = true
  try {
    // Saving replaces everything: start from what is on the server now, not from the copy on screen.
    eventData.value = await eventService.getFresh(props.eventId)
    await loadReferences()
    if (!isOpen) return
    resetForm()
    await router.replace({ query: { edit: 'true' } })
  } catch (e: unknown) {
    notify.error('Chargement impossible', e)
  } finally {
    opening.value = false
  }
}

function leaveEditMode() {
  return router.replace({ query: {} })
}

watch(isEditMode, (editing) => {
  if (!editing) resetForm()
  attempted.value = false
  rootRef.value?.parentElement?.scrollTo(0, 0) // the dialog content is what scrolls
}, { flush: 'post' })

let question: AbortController | null = null
async function askHere(options: Parameters<typeof ask>[0]) {
  const current = (question = new AbortController())
  options.signal?.addEventListener('abort', () => current.abort())
  const accepted = await ask({ ...options, signal: current.signal })
  if (question === current) question = null
  return accepted
}

async function confirmDiscard(): Promise<boolean> {
  if (question) {
    // Browser back while a question is open: it only closes the question, as a phone user expects.
    // The router undoes a refused "back" with history.go(): if the question came from a first one,
    // wait until that is done, or the browser would merge both steps.
    const undone = new Promise((resolve) => {
      window.addEventListener('popstate', resolve, { once: true })
      setTimeout(resolve, 200)
    })
    question.abort()
    await undone
    return false
  }
  if (mediaPending.value === 'upload') {
    return askHere({
      header: 'Interrompre l’envoi ?',
      message: 'Les fichiers déjà envoyés sont gardés, les autres ne seront pas ajoutés.',
      acceptLabel: 'Interrompre',
      rejectLabel: 'Continuer l’envoi',
      danger: true,
    })
  }
  return !(hasChanges() || mediaPending.value) || askHere(DISCARD)
}

// Every way out goes through the router: cancel, close, browser back.
onBeforeRouteLeave(confirmDiscard)
onBeforeRouteUpdate((to, from) => {
  const staysInForm = to.path === from.path && to.query.edit === from.query.edit
  return staysInForm || confirmDiscard()
})

function onBeforeUnload(e: BeforeUnloadEvent) {
  if (hasChanges() || mediaPending.value) e.preventDefault()
}

function onKeyDown(e: KeyboardEvent) {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's' && isEditMode.value) {
    e.preventDefault()
    save()
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('beforeunload', onBeforeUnload)
})
onUnmounted(() => {
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('beforeunload', onBeforeUnload)
})

// ── Date field ────────────────────────────────────────────────────────────────
// Phones and tablets have a better date picker than ours.
const isTouch = window.matchMedia('(pointer: coarse)').matches
const datePickerRef = ref<{ $el: HTMLElement } | null>(null)
const nativeDate = computed({
  get: () => (form.event_date ? toIsoDate(form.event_date) : ''),
  set: (iso: string) => { form.event_date = iso ? new Date(`${iso}T00:00:00`) : null },
})

// ── Saving ────────────────────────────────────────────────────────────────────
const saving = ref(false)
const deleting = ref(false)

// Errors show up under their field after a first attempt, and go away as soon as they are corrected.
const attempted = ref(false)
const errors = computed(() => ({
  date: attempted.value && !form.event_date ? 'Indiquez la date.' : null,
  venue: attempted.value && !form.venue_id ? 'Choisissez la salle.' : null,
  concerts: attempted.value && !form.concerts.length ? 'Ajoutez au moins un artiste.' : null,
}))
function artistError(concert: ConcertFormData) {
  if (!attempted.value || concert.artist_id) return null
  return form.concerts.length > 1 ? 'Choisissez un artiste ou retirez la ligne.' : 'Choisissez un artiste.'
}

/** Shows what prevents saving, if anything. */
async function validate(): Promise<boolean> {
  attempted.value = true
  nestedForms.blocking.value = nestedForms.open.value.size > 0
  await nextTick()
  const firstError = rootRef.value?.querySelector('[data-field-error]')
  firstError?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  return !firstError
}

async function save() {
  if (!isEditMode.value || !canEdit.value) return
  if (loading.value || loadError.value || saving.value || deleting.value) return
  if (!(await validate())) return

  saving.value = true
  try {
    const payload = buildPayload({ ...form, event_date: form.event_date!, venue_id: form.venue_id! })
    if (props.eventId === null) {
      await eventService.create(payload)
      finished = true
      notify.success('Concert ajouté')
      if (isOpen) goBack()
      else await props.refreshList()
    } else {
      eventData.value = await eventService.update(props.eventId, { ...payload, version: eventData.value?.version ?? undefined })
      pristine = serialize()
      notify.success('Concert enregistré')
      if (isOpen) await leaveEditMode()
      else await props.refreshList()
    }
  } catch (e: unknown) {
    if (e instanceof ApiError && e.status === 412 && isOpen) await onChangedElsewhere()
    else notify.error('Enregistrement impossible', e)
  } finally {
    saving.value = false
  }
}

async function onChangedElsewhere() {
  const accepted = await askHere({
    header: 'Ce concert a été modifié ailleurs',
    message: 'Rien n’a été enregistré, pour ne pas effacer ces modifications. Charger la dernière version remplacera votre saisie.',
    acceptLabel: 'Charger la dernière version',
    rejectLabel: 'Garder ma saisie',
    danger: true,
  })
  if (accepted && isOpen) await load()
}

async function deleteEvent() {
  if (props.eventId === null || deleting.value || saving.value) return
  const accepted = await askHere({
    header: 'Supprimer ce concert ?',
    message: 'Cette action est définitive.',
    acceptLabel: 'Supprimer',
    danger: true,
  })
  if (!accepted) return
  deleting.value = true
  try {
    await eventService.delete(props.eventId)
    finished = true
    notify.success('Concert supprimé')
    if (isOpen) goBack()
    else await props.refreshList()
  } catch (e: unknown) {
    notify.error('Suppression impossible', e)
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <div ref="rootRef" class="min-h-full flex flex-col" :class="{ 'bg-gray-50 dark:bg-gray-950': !isEditMode }">
    <!-- Top bar: the form has its own way out at the bottom -->
    <div
      v-if="!isEditMode || loading || loadError"
      class="flex items-center justify-between px-2 sm:px-4 pt-[calc(env(safe-area-inset-top)+0.5rem)] sm:pt-4"
    >
      <Button icon="pi pi-times" text rounded severity="secondary" aria-label="Fermer" @click="goBack" />
      <Button
        v-if="canEdit && eventData && !loading && !loadError"
        label="Modifier"
        icon="pi pi-pencil"
        text
        size="small"
        :loading="opening"
        @click="startEdit"
      />
    </div>

    <div v-if="loading" class="flex-1 flex items-center justify-center py-24">
      <ProgressSpinner class="size-10!" aria-label="Chargement" />
    </div>

    <div v-else-if="notFound" class="text-center py-16 px-4 space-y-4">
      <div>
        <p class="font-medium">Ce concert est introuvable</p>
        <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">Il a peut-être été supprimé.</p>
      </div>
      <Button label="Voir les concerts" size="small" @click="router.replace('/')" />
    </div>

    <LoadError v-else-if="loadError" :message="loadError" @retry="load" />

    <EventDetails
      v-else-if="!isEditMode && eventData"
      :event="eventData"
      v-model:media-pending="mediaPending"
      :editable="canEdit"
      :ask="askHere"
      class="px-4 sm:px-8 pt-2 pb-10"
      @media-change="patchEvent((e) => ({ media: $event(e.media ?? []) }))"
    />

    <template v-else>
      <div class="flex-1 px-5 sm:px-8 pt-[calc(env(safe-area-inset-top)+1.5rem)] sm:pt-8 pb-10 space-y-6">
        <h1 class="text-2xl font-semibold tracking-tight">{{ eventId === null ? 'Nouveau concert' : 'Modifier le concert' }}</h1>

        <div>
          <label for="event-date" class="form-label">Date</label>
          <InputText v-if="isTouch" id="event-date" v-model="nativeDate" type="date" fluid :invalid="!!errors.date" class="appearance-none" />
          <DatePicker
            v-else
            ref="datePickerRef"
            v-model="form.event_date"
            input-id="event-date"
            date-format="dd/mm/yy"
            placeholder="jj/mm/aaaa"
            show-icon
            :show-on-focus="false"
            :invalid="!!errors.date"
            fluid
          />
          <FieldError :message="errors.date" />
        </div>

        <div>
          <span class="form-label">Salle</span>
          <VenueSelectOrCreate v-model="form.venue_id" :venues="venues" :invalid="!!errors.venue" @saved="onVenueSaved" />
          <FieldError :message="errors.venue" />
        </div>

        <div>
          <span class="form-label">Artistes</span>
          <div class="divide-y divide-gray-100 dark:divide-gray-800 -mt-3">
            <ConcertRow
              v-for="(concert, i) in form.concerts"
              :key="concert.key"
              v-model="form.concerts[i]!"
              :artists="artists"
              :removable="form.concerts.length > 1"
              :error="artistError(concert)"
              @remove="form.concerts.splice(i, 1)"
              @artist-saved="onArtistSaved"
            />
          </div>
          <Button
            icon="pi pi-plus"
            label="Ajouter un artiste"
            size="small"
            severity="secondary"
            class="mt-1"
            @click="form.concerts.push(newConcert())"
          />
          <FieldError :message="errors.concerts" />
        </div>

        <div>
          <span class="form-label">Avec <span class="form-hint">(facultatif)</span></span>
          <AttendeeMultiSelect
            v-model="form.attendees_ids"
            :attendees="attendees"
            :can-create="canAddPeople"
            @created="attendees = upsert(attendees, $event)"
          />
        </div>

        <div>
          <span class="form-label">Festival <span class="form-hint">(facultatif)</span></span>
          <FestivalSelectOrCreate
            v-model="form.festival_id"
            :festivals="festivals"
            @saved="onFestivalSaved"
          />
        </div>

        <div>
          <label for="event-name" class="form-label">Nom de la soirée <span class="form-hint">(facultatif)</span></label>
          <InputText id="event-name" v-model="form.name" fluid autocomplete="off" />
        </div>

        <div>
          <label for="event-comments" class="form-label">Commentaire <span class="form-hint">(facultatif)</span></label>
          <Textarea id="event-comments" v-model="form.comments" rows="3" auto-resize fluid />
        </div>

        <div v-if="eventId !== null" class="pt-6 border-t border-gray-100 dark:border-gray-800">
          <Button
            icon="pi pi-trash"
            label="Supprimer ce concert"
            severity="danger"
            text
            size="small"
            class="-ml-2"
            :loading="deleting"
            :disabled="saving"
            @click="deleteEvent"
          />
        </div>
      </div>

      <div
        class="sticky bottom-0 z-10 flex sm:justify-end gap-3 px-5 sm:px-8 pt-3 pb-[calc(env(safe-area-inset-bottom)+0.75rem)] bg-white dark:bg-gray-900 border-t border-gray-100 dark:border-gray-800"
      >
        <Button
          label="Annuler"
          severity="secondary"
          text
          class="max-sm:flex-1"
          :disabled="saving"
          @click="eventId === null ? goBack() : leaveEditMode()"
        />
        <Button label="Enregistrer" class="max-sm:flex-1" :loading="saving" :disabled="deleting" @click="save" />
      </div>
    </template>
  </div>
</template>

<style scoped>
@reference "../assets/styles.css";

.form-label {
  @apply block mb-1.5 text-sm font-medium;
}

.form-hint {
  @apply font-normal text-gray-500 dark:text-gray-400;
}
</style>
