import { createRouter, createWebHistory } from 'vue-router'
import EventList from '@/views/EventList.vue'
import { isLoggedIn, getStoredUser } from '@/services/authService'

/** Resolves once the page is tall enough to scroll to `top`: views load their data after
 *  mounting, and paged lists only grow when their end is on screen. */
function pageReaches(top: number): Promise<void> {
  const deadline = performance.now() + 1000
  return new Promise((resolve) => {
    const check = () => {
      const height = document.documentElement.scrollHeight
      if (height >= top + window.innerHeight || performance.now() > deadline) return resolve()
      window.scrollTo(0, height)
      requestAnimationFrame(check)
    }
    check()
  })
}

// EventList est chargé eagerly (page d'accueil).
// Toutes les autres vues sont lazy-loaded : Vite les split en chunks séparés
// téléchargés uniquement quand l'utilisateur navigue vers elles.
const router = createRouter({
  history: createWebHistory(),
  async scrollBehavior(to, from, savedPosition) {
    // The list and the event dialog above it are the same view: the list must not move.
    if (to.path === from.path || (to.meta.eventList && from.meta.eventList)) return false
    if (!savedPosition) return { top: 0 }
    await pageReaches(savedPosition.top)
    return savedPosition
  },
  routes: [
    { path: '/login',    component: () => import('@/views/LoginView.vue'),    meta: { public: true } },
    { path: '/',         component: EventList,                                 meta: { public: true, eventList: true } },
    { path: '/event/new',component: EventList,                                 meta: { requiresAuth: true, eventList: true } },
    { path: '/event/:id(\\d+)', component: EventList,                           meta: { public: true, eventList: true } },
    { path: '/library',  component: () => import('@/views/LibraryView.vue'),  meta: { public: true } },
    { path: '/artists',  component: () => import('@/views/ArtistsView.vue'),  meta: { public: true } },
    { path: '/artists/:id(\\d+)', component: () => import('@/views/ArtistView.vue'), meta: { public: true } },
    { path: '/venues',   component: () => import('@/views/VenuesView.vue'),   meta: { public: true } },
    { path: '/cities',   component: () => import('@/views/CitiesView.vue'),   meta: { public: true } },
    { path: '/countries',component: () => import('@/views/CountriesView.vue'),meta: { public: true } },
    { path: '/attendees',component: () => import('@/views/AttendeesView.vue'),meta: { requiresAuth: true } },
    { path: '/festivals',component: () => import('@/views/FestivalsView.vue'),meta: { public: true } },
    { path: '/map',      component: () => import('@/views/MapView.vue'),      meta: { public: true } },
    { path: '/stats',    component: () => import('@/views/StatsView.vue'),    meta: { public: true } },
    { path: '/profile',  component: () => import('@/views/ProfileView.vue'),  meta: { requiresAuth: true } },
    { path: '/admin',    component: () => import('@/views/AdminView.vue'),    meta: { requiresAuth: true, adminOnly: true } },
    { path: '/import',   component: () => import('@/views/ImportView.vue'),   meta: { requiresAuth: true, adminOnly: true } },
    { path: '/:unknown(.*)*', redirect: '/' },
  ],
})

router.beforeEach((to) => {
  if (to.path === '/login' && isLoggedIn()) return '/'
  if (to.meta.public) return true
  if (!isLoggedIn()) return { path: '/login', query: { redirect: to.fullPath } }
  if (to.meta.adminOnly && !getStoredUser()?.is_admin) return '/'
  return true
})

export default router
