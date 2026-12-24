<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import LibraryPage, { type LibraryConfig } from '@/components/library/LibraryPage.vue'
import {
  formatPeriod, groupEvents, joinParts, statsOf, upsert, venueAndCity, type StatsById,
} from '@/components/library/helpers'
import { attendeeService } from '@/services/attendeeService'
import { eventService } from '@/services/eventService'
import type { Attendee } from '@/models/Attendee'
import { artistNames, personName, plural } from '@/utils/format'

const attendees = shallowRef<Attendee[]>([])
const stats = shallowRef<StatsById>(new Map())

const rows = computed(() => attendees.value.map((attendee) => {
  const s = statsOf(stats.value, attendee.id)
  const { firstname, lastname } = attendee
  return {
    id: attendee.id, name: personName(attendee), firstname, lastname: lastname ?? '',
    concerts: s.count, first: s.first, last: s.last, stats: s,
  }
}))
type Row = (typeof rows.value)[number]
interface Draft { firstname: string; lastname: string }

const config: LibraryConfig<Row, Draft> = {
  title: 'Personnes',
  searchLabel: 'Rechercher une personne',
  emptyLabel: 'Aucune personne pour le moment',
  nameHeader: 'Personne',
  columns: [
    { field: 'lastname', header: 'Nom', width: '9rem', wide: true },
    { field: 'concerts', header: 'Concerts', kind: 'number', width: '5.5rem' },
    { field: 'first', header: 'Premier', kind: 'date', width: '6.5rem' },
    { field: 'last', header: 'Dernier', kind: 'date', width: '6.5rem' },
  ],
  sort: { field: 'concerts', order: -1 },
  searchText: (row) => row.name,
  context: (row) => formatPeriod(row.first, row.last) || 'Aucun concert ensemble',
  figure: (row) => plural(row.concerts, 'concert'),
  items: (row) => [row],
  panel: (row) => ({
    summary: joinParts(plural(row.stats.artists.size, 'artiste'), formatPeriod(row.first, row.last)),
    events: row.stats.events,
  }),
  eventTitle: artistNames,
  eventSubtitle: venueAndCity,

  async load() {
    const [allAttendees, events] = await Promise.all([attendeeService.getAll(), eventService.getAll()])
    attendees.value = allAttendees
    stats.value = groupEvents(events, (event) => (event.attendees ?? []).map((a) => a.id))
  },
  emptyDraft: () => ({ firstname: '', lastname: '' }),
  toDraft: (row) => ({ firstname: row.firstname, lastname: row.lastname }),
  isValid: (draft) => draft.firstname.trim() !== '',
  async save(draft, id) {
    const firstname = draft.firstname.trim()
    const lastname = draft.lastname.trim()
    const saved = id === null
      ? await attendeeService.create(firstname, lastname)
      : await attendeeService.update(id, firstname, lastname)
    attendees.value = upsert(attendees.value, saved)
  },
  async remove(row) {
    await attendeeService.delete(row.id)
    attendees.value = attendees.value.filter((a) => a.id !== row.id)
  },
  label: (row) => row.name,
}
</script>

<template>
  <LibraryPage :config="config" :rows="rows">
    <template #form="{ draft }">
      <FormField label="Prénom"><InputText v-model="draft.firstname" class="w-full" /></FormField>
      <FormField label="Nom" optional><InputText v-model="draft.lastname" class="w-full" /></FormField>
    </template>
  </LibraryPage>
</template>
