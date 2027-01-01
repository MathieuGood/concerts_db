<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import LoadError from '@/components/LoadError.vue'
import EntityForm from '@/components/library/EntityForm.vue'
import FormField from '@/components/library/FormField.vue'
import SuggestInput from '@/components/library/SuggestInput.vue'
import { groupEvents, joinParts, resolveCountry, statsOf, venueAndCity, type Suggestion } from '@/components/library/helpers'
import { useAuth } from '@/composables/useAuth'
import { useRowEditing } from '@/composables/useRowEditing'
import type { Artist } from '@/models/Artist'
import type { Country } from '@/models/Country'
import type { Event } from '@/models/Event'
import { artistService } from '@/services/artistService'
import { countryService } from '@/services/countryService'
import { eventService } from '@/services/eventService'
import { festivalName, formatDate, plural } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const { user } = useAuth()

const artist = shallowRef<Artist | null>(null)
const countries = shallowRef<Country[]>([])
const events = shallowRef<Event[]>([])
const status = ref<'loading' | 'error' | 'ready'>('loading')
const error = ref('')

async function load() {
  const id = Number(route.params.id)
  status.value = 'loading'
  try {
    const [artists, all, allCountries] = await Promise.all([artistService.getAll(), eventService.getAll(), countryService.getAll()])
    if (id !== Number(route.params.id)) return
    artist.value = artists.find((a) => a.id === id) ?? null
    events.value = all
    countries.value = allCountries
    status.value = 'ready'
  } catch (e) {
    error.value = e instanceof Error ? e.message : 'Réessayez dans un instant.'
    status.value = 'error'
  }
}
onMounted(load)
watch(() => route.params.id, (id) => { if (id) load() })

const stats = computed(() => statsOf(groupEvents(events.value, (e) => e.concerts.map((c) => c.artist_id)), artist.value?.id ?? 0))

const yearOf = (iso: string) => Number(iso.slice(0, 4))
const summary = computed(() => {
  const { count, first, last, cities, countries: seenIn } = stats.value
  if (!first || !last) return 'Aucun concert enregistré'
  const span = yearOf(last) - yearOf(first)
  const places = [plural(cities.size, 'ville'), seenIn.size > 1 ? plural(seenIn.size, 'pays', 'pays') : ''].filter(Boolean).join(' et ')
  return `${plural(count, 'concert')} ${span ? `en ${plural(span, 'an')}` : `en ${yearOf(first)}`}, dans ${places}`
})

/** Every year from the first concert to the last. One dot per concert, or bars when there would be too many. */
const years = computed(() => {
  const { first, last, events } = stats.value
  if (!first || !last || yearOf(first) === yearOf(last)) return []
  const list = Array.from({ length: yearOf(last) - yearOf(first) + 1 }, (_, i) => ({ year: yearOf(first) + i, count: 0 }))
  for (const e of events) list[yearOf(e.event_date) - yearOf(first)]!.count++
  return list
})
const most = computed(() => Math.max(...years.value.map((y) => y.count)))
const hasDots = computed(() => most.value <= 5 && years.value.length <= 16)
/** Not every year has room for its label. */
const isLabelled = (i: number) => (years.value.length - 1 - i) % Math.ceil(years.value.length / 14) === 0

function context(event: Event) {
  const others = event.concerts.filter((c) => c.artist_id !== artist.value?.id).map((c) => c.artist?.name).filter(Boolean)
  return joinParts(event.festival && festivalName(event.festival), others.length ? `avec ${others.join(', ')}` : '')
}

// ── Editing ───────────────────────────────────────────────────────────────────
interface Draft { name: string; country: Suggestion<Country> }
const editing = useRowEditing<Artist, Draft>({
  emptyDraft: () => ({ name: '', country: null }),
  toDraft: (a) => ({ name: a.name, country: a.country ?? null }),
  isValid: (draft) => draft.name.trim() !== '',
  async save(draft, id) {
    const country = await resolveCountry(draft.country)
    artist.value = await artistService.update(id!, draft.name.trim(), country?.id ?? null)
  },
  async remove(a) {
    await artistService.delete(a.id)
    removed = true
    await router.replace('/artists')
  },
  label: (a) => a.name,
})
let removed = false
const { editingId, draft, saving } = editing
onBeforeRouteLeave(() => removed || editing.confirmDiscard())

function goBack() {
  if (window.history.state?.back) router.back()
  else router.replace('/artists')
}
</script>

<template>
  <div class="space-y-5">
    <div class="-mx-2 flex min-h-11 items-center justify-between">
      <Button icon="pi pi-arrow-left" text rounded severity="secondary" aria-label="Retour" @click="goBack" />
      <Button v-if="user && artist && editingId === null" label="Modifier" icon="pi pi-pencil" text size="small" @click="editing.startEdit(artist)" />
    </div>

    <div v-if="status === 'loading'" role="status" aria-label="Chargement" class="animate-pulse space-y-4">
      <div class="h-10 w-2/3 rounded-xl bg-gray-200/60 dark:bg-gray-900" />
      <div v-for="n in 5" :key="n" class="h-16 rounded-xl bg-gray-200/60 dark:bg-gray-900" />
    </div>
    <LoadError v-else-if="status === 'error'" :message="error" @retry="load" />
    <div v-else-if="!artist" class="space-y-4 py-16 text-center">
      <p class="font-medium">Cet artiste est introuvable</p>
      <Button label="Voir les artistes" size="small" @click="router.replace('/artists')" />
    </div>

    <template v-else>
      <EntityForm
        v-if="editingId !== null" class="rounded-xl bg-white p-4 dark:bg-gray-900" removable
        :valid="draft.name.trim() !== ''" :saving="saving"
        @save="editing.save" @cancel="editing.cancel" @remove="editing.remove(artist)"
      >
        <FormField label="Nom"><InputText v-model="draft.name" class="w-full" /></FormField>
        <FormField label="Pays" optional><SuggestInput v-model="draft.country" :options="countries" /></FormField>
      </EntityForm>
      <header v-else>
        <h1 class="text-3xl font-bold tracking-tight leading-tight break-words sm:text-4xl">{{ artist.name }}</h1>
        <p class="mt-1.5 text-gray-500 dark:text-gray-400">{{ summary }}</p>
        <p v-if="artist.country" class="text-sm text-gray-500 dark:text-gray-400">{{ artist.country.name }}</p>
      </header>

      <div v-if="years.length" class="flex rounded-xl bg-white px-3 pt-4 pb-2.5 dark:bg-gray-900" role="img" :aria-label="years.filter((y) => y.count).map((y) => `${y.year} : ${y.count}`).join(', ')">
        <div v-for="({ year, count }, i) in years" :key="year" class="flex min-w-0 flex-1 flex-col items-center justify-end">
          <div v-if="hasDots" class="flex h-20 flex-col justify-end gap-1 pb-1.5">
            <span v-for="n in count" :key="n" class="size-3 rounded-full bg-primary" />
          </div>
          <div v-else class="flex h-20 w-full max-w-8 flex-col justify-end px-px sm:px-0.5">
            <span v-if="count" class="rounded-t-sm bg-primary" :style="{ height: `${(count / most) * 100}%` }" />
          </div>
          <span class="font-logo h-5 w-full border-t-2 border-gray-200 pt-1 text-center text-[11px] leading-4 text-gray-500 dark:border-gray-700 dark:text-gray-400">
            <template v-if="isLabelled(i)">{{ String(year).slice(2) }}</template>
          </span>
        </div>
      </div>

      <ul v-if="stats.events.length" class="divide-y divide-gray-100 overflow-hidden rounded-xl bg-white dark:divide-gray-800 dark:bg-gray-900">
        <li v-for="event in stats.events" :key="event.id">
          <RouterLink :to="`/event/${event.id}`" class="flex items-center gap-4 px-4 py-3 hover:bg-gray-50 dark:hover:bg-gray-800/50 -outline-offset-2! transition-colors">
            <span class="min-w-0 flex-1">
              <span class="block font-medium break-words">{{ venueAndCity(event) || 'Salle non renseignée' }}</span>
              <span v-if="context(event)" class="block truncate text-sm text-gray-500 dark:text-gray-400">{{ context(event) }}</span>
            </span>
            <time :datetime="event.event_date" class="font-logo shrink-0 text-sm">{{ formatDate(event.event_date) }}</time>
          </RouterLink>
        </li>
      </ul>
    </template>
  </div>
</template>
