import { computed, ref, type Ref } from 'vue'
import { normalize } from '@/utils/search'

export interface Sort { field: string; order: 1 | -1 }

const collator = new Intl.Collator('fr', { sensitivity: 'base', numeric: true })

function compare(a: unknown, b: unknown, order: 1 | -1) {
  // Missing values stay last in both directions.
  const aEmpty = a == null || a === ''
  const bEmpty = b == null || b === ''
  if (aEmpty || bEmpty) return Number(aEmpty) - Number(bEmpty)
  const result = typeof a === 'number' && typeof b === 'number' ? a - b : collator.compare(String(a), String(b))
  return result * order
}

/** Filters then sorts the whole array, so that paging happens on the final order. */
export function useSortedSearch<Row extends { name: string }>(
  rows: Ref<Row[]>,
  searchText: (row: Row) => string,
  initial: { search: string; sort: Sort },
) {
  const search = ref(initial.search)
  const sort = ref<Sort>({ ...initial.sort })

  const indexed = computed(() => rows.value.map((row) => ({ row, text: normalize(searchText(row)) })))

  const filtered = computed(() => {
    const query = normalize(search.value.trim())
    return indexed.value.filter(({ text }) => text.includes(query)).map(({ row }) => row)
  })

  const results = computed(() => {
    const { field, order } = sort.value
    const value = (row: Row) => (row as Record<string, unknown>)[field]
    return [...filtered.value].sort(
      (a, b) => compare(value(a), value(b), order) || collator.compare(a.name, b.name),
    )
  })

  function toggleSort(field: string, firstOrder: 1 | -1) {
    const order = sort.value.field === field ? (sort.value.order === 1 ? -1 : 1) : firstOrder
    sort.value = { field, order }
  }

  return { search, sort, results, toggleSort }
}
