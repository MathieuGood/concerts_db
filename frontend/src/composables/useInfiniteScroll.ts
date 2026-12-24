import { computed, onScopeDispose, ref, watch, type Ref } from 'vue'

/**
 * Renders `items` page by page. Put `sentinelRef` on an element placed after the
 * whole list: pages are added for as long as it stays near the viewport.
 * Set `displayCount` back to the page size to restart from the top (new search, new sort).
 */
export function useInfiniteScroll<T>(items: Ref<T[]>, pageSize = 30) {
  const displayCount = ref(pageSize)
  const sentinelRef = ref<HTMLElement | null>(null)
  const displayed = computed<T[]>(() => items.value.slice(0, displayCount.value))

  const observer = new IntersectionObserver(
    (entries) => {
      const visible = entries[entries.length - 1]?.isIntersecting
      if (visible && displayCount.value < items.value.length) displayCount.value += pageSize
    },
    { rootMargin: '600px' },
  )

  // An observer only fires when visibility changes. Observing the sentinel again after
  // each render gives a fresh callback, so loading goes on while it is still visible.
  watch([sentinelRef, displayed], ([el]) => {
    observer.disconnect()
    if (el) observer.observe(el)
  }, { flush: 'post' })

  onScopeDispose(() => observer.disconnect())

  return { displayed, sentinelRef, displayCount }
}
