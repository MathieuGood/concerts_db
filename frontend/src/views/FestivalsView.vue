<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import FormField from '@/components/library/FormField.vue'
import LibraryPage, { type LibraryConfig } from '@/components/library/LibraryPage.vue'
import {
  formatPeriod, groupEvents, joinParts, statsOf, upsert, venueAndCity, type StatsById,
} from '@/components/library/helpers'
import { eventService } from '@/services/eventService'
import { festivalService } from '@/services/festivalService'
import type { Festival } from '@/models/Festival'
import { artistNames, festivalName, plural } from '@/utils/format'

const festivals = shallowRef<Festival[]>([])
const stats = shallowRef<StatsById>(new Map())

// One row per festival name, holding its editions. Derived from `festivals`,
// so moving or deleting an edition updates the totals of both rows.
const rows = computed(() => {
  const byName = new Map<string, Festival[]>()
  for (const festival of festivals.value) {
    const editions = byName.get(festival.name)
    if (editions) editions.push(festival)
    else byName.set(festival.name, [festival])
  }
  return [...byName].map(([name, editions]) => {
    editions.sort((a, b) => (b.year ?? 0) - (a.year ?? 0))
    const editionStats = editions.map((e) => statsOf(stats.value, e.id))
    const years = editions.flatMap((e) => e.year ?? [])
    const firstYear = years.length ? Math.min(...years) : null
    const lastYear = years.length ? Math.max(...years) : null
    return {
      id: editions[0]!.id, name, editions,
      editionCount: editions.length,
      days: editionStats.reduce((sum, s) => sum + s.count, 0),
      artists: new Set(editionStats.flatMap((s) => [...s.artists])).size,
      years: firstYear === lastYear ? String(firstYear ?? '') : `${firstYear} – ${lastYear}`,
    }
  })
})
type Row = (typeof rows.value)[number]
interface Draft { name: string; year: number | null }

const config: LibraryConfig<Row, Draft, Festival> = {
  title: 'Festivals',
  searchLabel: 'Rechercher un festival',
  emptyLabel: 'Aucun festival pour le moment',
  nameHeader: 'Festival',
  columns: [
    { field: 'years', header: 'Années', width: '7rem' },
    { field: 'editionCount', header: 'Éditions', kind: 'number', width: '5rem' },
    { field: 'artists', header: 'Artistes', kind: 'number', width: '5rem' },
    { field: 'days', header: 'Jours', kind: 'number', width: '4rem' },
  ],
  sort: { field: 'days', order: -1 },
  searchText: (row) => row.name,
  context: (row) => joinParts(row.years, plural(row.editionCount, 'édition'), plural(row.artists, 'artiste')),
  figure: (row) => plural(row.days, 'jour'),
  items: (row) => row.editions,
  panel: (edition) => {
    const s = statsOf(stats.value, edition.id)
    return {
      heading: edition.year ? `Édition ${edition.year}` : 'Année non renseignée',
      summary: joinParts(plural(s.count, 'jour'), plural(s.artists.size, 'artiste'), formatPeriod(s.first, s.last)),
      events: s.events,
    }
  },
  eventTitle: artistNames,
  eventSubtitle: venueAndCity,

  async load() {
    const [allFestivals, events] = await Promise.all([festivalService.getAll(), eventService.getAll()])
    festivals.value = allFestivals
    stats.value = groupEvents(events, (event) => [event.festival_id])
  },
  emptyDraft: () => ({ name: '', year: null }),
  toDraft: (edition) => ({ name: edition.name, year: edition.year ?? null }),
  isValid: (draft) => draft.name.trim() !== '',
  async save(draft, id) {
    const name = draft.name.trim()
    const saved = id === null
      ? await festivalService.create(name, draft.year)
      : await festivalService.update(id, name, draft.year)
    festivals.value = upsert(festivals.value, saved)
  },
  async remove(edition) {
    await festivalService.delete(edition.id)
    festivals.value = festivals.value.filter((f) => f.id !== edition.id)
  },
  label: festivalName,
}
</script>

<template>
  <LibraryPage :config="config" :rows="rows">
    <template #form="{ draft }">
      <FormField label="Nom"><InputText v-model="draft.name" class="w-full" /></FormField>
      <FormField label="Année" optional>
        <InputNumber v-model="draft.year" :use-grouping="false" :min="1900" :max="2100" class="w-full"
          input-class="!w-full" />
      </FormField>
    </template>
  </LibraryPage>
</template>
