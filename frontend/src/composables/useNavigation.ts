import { useRoute } from 'vue-router'

const LIBRARY_PATHS = ['/library', '/artists', '/venues', '/cities', '/countries', '/festivals', '/attendees']

/** What the header (desktop) and the tab bar (mobile) have in common. */
export function useNavigation() {
  const route = useRoute()

  const links = [
    { to: '/', label: 'Concerts', icon: 'pi pi-calendar', isActive: () => route.meta.eventList === true },
    { to: '/map', label: 'Carte', icon: 'pi pi-map', isActive: () => route.path === '/map' },
    { to: '/library', label: 'Bibliothèque', icon: 'pi pi-book', isActive: () => LIBRARY_PATHS.some((p) => route.path === p || route.path.startsWith(`${p}/`)) },
    { to: '/stats', label: 'Stats', icon: 'pi pi-chart-bar', isActive: () => route.path === '/stats' },
  ] as const

  /** A tap on the current section goes back to its top. */
  function scrollToTop(to: string) {
    if (route.path !== to) return
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    window.scrollTo({ top: 0, behavior: reduced ? 'auto' : 'smooth' })
  }

  return { links, scrollToTop }
}
