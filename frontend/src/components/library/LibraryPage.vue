<script lang="ts">
import type { EditingConfig } from '@/composables/useRowEditing'
import type { Sort } from '@/composables/useSortedSearch'
import type { Event } from '@/models/Event'

export interface LibraryRow { id: number; name: string }

export interface LibraryColumn {
  field: string
  header: string
  kind?: 'text' | 'number' | 'date'
  width: string
  /** Only shown on large screens. */
  wide?: boolean
}

/** What an expanded row shows for one editable entity. */
export interface LibraryPanel {
  heading?: string
  summary: string
  events: Event[]
}

export interface LibraryConfig<Row extends LibraryRow, Draft, Item extends { id: number } = Row>
  extends EditingConfig<Item, Draft> {
  title: string
  searchLabel: string
  emptyLabel: string
  nameHeader: string
  /** Columns after the name (desktop). */
  columns: LibraryColumn[]
  sort: Sort
  load: () => Promise<void>
  searchText: (row: Row) => string
  /** Muted line under the name (mobile). */
  context: (row: Row) => string
  /** Key figure on the right (mobile). */
  figure: (row: Row) => string
  /** Editable entities of the row: itself, or the ones it groups. */
  items: (row: Row) => Item[]
  panel: (item: Item) => LibraryPanel
  /** Page of the row, opened instead of expanding it. */
  link?: (row: Row) => string
  eventTitle: (event: Event) => string
  eventSubtitle?: (event: Event) => string
}
</script>

<script setup lang="ts" generic="Row extends LibraryRow, Draft, Item extends { id: number }">
import { computed, onMounted, onUnmounted, ref, useId, watch } from 'vue'
import { onBeforeRouteLeave, RouterLink } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Menu from 'primevue/menu'
import { useAuth } from '@/composables/useAuth'
import { useInfiniteScroll } from '@/composables/useInfiniteScroll'
import { useListState } from '@/composables/useListState'
import { useRowEditing } from '@/composables/useRowEditing'
import { useSortedSearch } from '@/composables/useSortedSearch'
import LoadError from '@/components/LoadError.vue'
import { useNotify } from '@/composables/useNotify'
import { formatDate } from '@/utils/format'
import EntityForm from './EntityForm.vue'
import EventLinks from './EventLinks.vue'

const props = defineProps<{ config: LibraryConfig<Row, Draft, Item>; rows: Row[] }>()

defineSlots<{
  /** Fields of the add and edit forms. */
  form(props: { draft: Draft }): unknown
}>()

const config = props.config
const pageId = useId()
const notify = useNotify()
const { user } = useAuth()
const canEdit = computed(() => user.value !== null)

const { initialSearch, initialExpandedIds, syncToUrl } = useListState()
const { search, sort, results, toggleSort } = useSortedSearch(
  computed(() => props.rows), config.searchText, { search: initialSearch, sort: config.sort },
)
const { displayed, sentinelRef, displayCount } = useInfiniteScroll(results)
watch([search, sort], () => { displayCount.value = 30 })

// ── Editing ──────────────────────────────────────────────────────────────────
const { editingId, draft, saving, startAdd, startEdit, cancel, save, remove, hasChanges, confirmDiscard } = useRowEditing(config)
const isValid = computed(() => config.isValid(draft.value))

onBeforeRouteLeave(confirmDiscard)
function onBeforeUnload(e: BeforeUnloadEvent) {
  if (hasChanges()) e.preventDefault()
}
onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
onUnmounted(() => window.removeEventListener('beforeunload', onBeforeUnload))

// ── Expansion ────────────────────────────────────────────────────────────────
// Expanding covers every entity of the row, so it stays open when its first one goes away.
const idsOf = (row: Row) => config.items(row).map((item) => item.id)
const expandedIds = ref(new Set(initialExpandedIds))
const isExpanded = (row: Row) => idsOf(row).some((id) => expandedIds.value.has(id))

const panels = (row: Row) => config.items(row).map((item) => ({ item, ...config.panel(item) }))

function toggle(row: Row) {
  const action = isExpanded(row) ? 'delete' : 'add'
  for (const id of idsOf(row)) expandedIds.value[action](id)
}

const expandedRowIds = computed(() => props.rows.filter(isExpanded).map((row) => row.id))
watch([search, expandedRowIds], () => {
  // Until the rows are loaded, the ids of the URL cannot be checked.
  if (status.value === 'ready') syncToUrl(search.value, expandedRowIds.value)
})

// ── Loading ──────────────────────────────────────────────────────────────────
const status = ref<'loading' | 'error' | 'ready'>('loading')
const errorMessage = ref('')

async function load() {
  status.value = 'loading'
  try {
    await config.load()
    status.value = 'ready'
  } catch (error) {
    status.value = 'error'
    errorMessage.value = error instanceof Error ? error.message : 'Réessayez dans un instant.'
    notify.error('Chargement impossible', error)
  }
}
onMounted(load)

// ── Columns ──────────────────────────────────────────────────────────────────
const nameColumn: LibraryColumn = { field: 'name', header: config.nameHeader, width: 'minmax(0,1fr)' }
const allColumns = [nameColumn, ...config.columns]
const template = (columns: LibraryColumn[]) => [...columns.map((c) => c.width), '1rem'].join(' ')
const gridStyle = {
  '--cols': template(allColumns.filter((c) => !c.wide)),
  '--cols-wide': template(allColumns),
}
const gridClass = 'gap-x-4 px-4 sm:grid-cols-(--cols) lg:grid-cols-(--cols-wide)'

function columnClass(column: LibraryColumn) {
  return [column.wide ? 'hidden lg:block' : 'hidden sm:block', column.kind === 'number' ? 'text-right' : 'text-left']
}

function cell(row: Row, column: LibraryColumn) {
  const value = (row as Record<string, unknown>)[column.field]
  if (!value) return '—'
  return column.kind === 'date' ? formatDate(value as string) : value
}

const sortState = (column: LibraryColumn) =>
  sort.value.field !== column.field ? '' : sort.value.order === 1 ? ', tri croissant' : ', tri décroissant'

function sortBy(column: LibraryColumn) {
  toggleSort(column.field, column.kind === 'number' || column.kind === 'date' ? -1 : 1)
}

// On mobile there are no column headers: the same choices are in a menu.
const sortMenu = ref<InstanceType<typeof Menu> | null>(null)
const sortMenuItems = computed(() => allColumns.map((column) => ({
  label: column.header,
  icon: sort.value.field !== column.field ? 'pi' : sort.value.order === 1 ? 'pi pi-arrow-up' : 'pi pi-arrow-down',
  class: sort.value.field === column.field ? 'font-medium' : '',
  command: () => sortBy(column),
})))
const sortMenuLabel = computed(() => {
  const column = allColumns.find((c) => c.field === sort.value.field)!
  return `Trier la liste : ${column.header.toLowerCase()}${sortState(column)}`
})
</script>

<template>
  <div class="space-y-4" :style="gridStyle">
    <div class="flex min-h-11 items-center justify-between gap-3">
      <h1 class="text-2xl font-semibold tracking-tight">
        {{ config.title }}
        <span v-if="status === 'ready'" class="ml-1 text-base font-normal tabular-nums text-gray-500 dark:text-gray-400">{{ results.length }}</span>
      </h1>
      <Button v-if="canEdit && status === 'ready' && editingId !== 'new'" icon="pi pi-plus" label="Ajouter" size="small"
        @click="startAdd" />
    </div>

    <div v-if="status === 'loading'" role="status" aria-label="Chargement" class="animate-pulse space-y-2">
      <div v-for="n in 8" :key="n" class="h-14 rounded-xl bg-gray-200/60 dark:bg-gray-900" />
    </div>

    <LoadError v-else-if="status === 'error'" :message="errorMessage" @retry="load" />

    <template v-else>
      <EntityForm v-if="canEdit && editingId === 'new'" class="rounded-xl bg-white p-4 dark:bg-gray-900"
        :valid="isValid" :saving="saving" @save="save" @cancel="cancel">
        <slot name="form" :draft="draft" />
      </EntityForm>

      <div v-if="rows.length" class="flex gap-2">
        <div class="relative min-w-0 flex-1">
          <i class="pi pi-search pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-sm text-gray-400" />
          <InputText v-model="search" :placeholder="config.searchLabel" :aria-label="config.searchLabel"
            class="w-full !px-10" />
          <button v-if="search" type="button" aria-label="Effacer la recherche"
            class="absolute right-0 top-0 grid h-full w-11 cursor-pointer place-items-center text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
            @click="search = ''">
            <i class="pi pi-times text-sm" />
          </button>
        </div>
        <Button icon="pi pi-sort-alt" severity="secondary" class="shrink-0 sm:hidden!" :aria-label="sortMenuLabel"
          aria-haspopup="menu" @click="sortMenu?.toggle($event)" />
        <Menu ref="sortMenu" :model="sortMenuItems" popup />
      </div>

      <div v-if="!results.length" class="py-16 text-center">
        <p class="font-medium">{{ rows.length ? `Aucun résultat pour « ${search.trim()} »` : config.emptyLabel }}</p>
        <Button v-if="rows.length" label="Effacer la recherche" size="small" text class="mt-2" @click="search = ''" />
      </div>

      <div v-else class="overflow-hidden rounded-xl bg-white dark:bg-gray-900">
        <div class="hidden border-b border-gray-100 py-1 dark:border-gray-800 sm:grid" :class="gridClass">
          <button v-for="column in allColumns" :key="column.field" type="button" :aria-label="`Trier par ${column.header.toLowerCase()}${sortState(column)}`"
            class="cursor-pointer py-2 touch:min-h-11 text-xs font-medium transition-colors"
            :class="[columnClass(column), sort.field === column.field
              ? 'text-primary'
              : 'text-gray-500 hover:text-gray-900 dark:text-gray-400 dark:hover:text-gray-100']"
            @click="sortBy(column)">
            {{ column.header }}<i v-if="sort.field === column.field" class="pi ml-1 !text-[0.6rem]"
              :class="sort.order === 1 ? 'pi-arrow-up' : 'pi-arrow-down'" />
          </button>
        </div>

        <ul class="divide-y divide-gray-100 dark:divide-gray-800">
          <li v-for="row in displayed" :key="row.id">
            <component :is="config.link ? RouterLink : 'button'"
              v-bind="config.link ? { to: config.link(row) } : { type: 'button', 'aria-expanded': isExpanded(row), 'aria-controls': `${pageId}-${row.id}` }"
              class="grid min-h-16 w-full cursor-pointer grid-cols-[minmax(0,1fr)_auto_1rem] items-center py-2.5 text-left text-sm transition-colors hover:bg-gray-50 dark:hover:bg-gray-800/50 sm:min-h-11 sm:py-2"
              :class="gridClass" @click="config.link || toggle(row)">
              <span class="min-w-0">
                <span class="block truncate text-base font-medium sm:text-sm">{{ row.name }}</span>
                <span class="block truncate text-gray-500 dark:text-gray-400 sm:hidden">{{ config.context(row) }}</span>
              </span>
              <span class="whitespace-nowrap font-medium tabular-nums sm:hidden">{{ config.figure(row) }}</span>
              <span v-for="column in config.columns" :key="column.field" class="truncate tabular-nums"
                :class="[columnClass(column), column.field === config.sort.field ? 'font-medium' : 'text-gray-500 dark:text-gray-400']">
                {{ cell(row, column) }}
              </span>
              <i class="pi justify-self-end !text-xs text-gray-400 transition-transform"
                :class="config.link ? 'pi-chevron-right' : ['pi-chevron-down', { 'rotate-180': isExpanded(row) }]" />
            </component>

            <div v-if="!config.link && isExpanded(row)" :id="`${pageId}-${row.id}`" class="space-y-6 px-4 pb-4 pt-1">
              <template v-for="{ item, heading, summary, events } in panels(row)" :key="item.id">
                <EntityForm v-if="canEdit && editingId === item.id" removable :valid="isValid" :saving="saving"
                  @save="save" @cancel="cancel" @remove="remove(item)">
                  <slot name="form" :draft="draft" />
                </EntityForm>
                <section v-else>
                  <div class="mb-1 flex min-h-11 items-center justify-between gap-3">
                    <div class="text-sm">
                      <h2 v-if="heading" class="font-medium">{{ heading }}</h2>
                      <p class="text-gray-500 dark:text-gray-400">{{ summary }}</p>
                    </div>
                    <Button v-if="canEdit" icon="pi pi-pencil" label="Modifier" size="small" severity="secondary"
                      class="shrink-0" @click="startEdit(item)" />
                  </div>
                  <EventLinks :events="events" :title="config.eventTitle" :subtitle="config.eventSubtitle" />
                </section>
              </template>
            </div>
          </li>
        </ul>
      </div>
    </template>

    <div ref="sentinelRef" class="h-px" />
  </div>
</template>
