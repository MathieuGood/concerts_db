import { useRoute, useRouter } from 'vue-router'

export function useListState() {
  const route = useRoute()
  const router = useRouter()

  const { search, expanded } = route.query
  const initialSearch = typeof search === 'string' ? search : ''
  const initialExpandedIds = (typeof expanded === 'string' ? expanded : '')
    .split(',').map(Number).filter((id) => Number.isInteger(id) && id > 0)

  /** Writes the search and the expanded rows to the URL, keeping every other parameter. */
  function syncToUrl(search: string, expandedIds: number[]) {
    const expanded = expandedIds.join(',')
    if ((route.query.search ?? '') === search && (route.query.expanded ?? '') === expanded) return
    router.replace({
      query: { ...route.query, search: search || undefined, expanded: expanded || undefined },
    })
  }

  return { initialSearch, initialExpandedIds, syncToUrl }
}
