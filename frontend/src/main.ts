import './assets/styles.css'
import { createApp } from 'vue'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'
import ConfirmationService from 'primevue/confirmationservice'
import Tooltip from 'primevue/tooltip'
import Aura from '@primevue/themes/aura'
import { definePreset } from '@primevue/themes'
import App from './App.vue'
import { fr } from './locale/fr'
import router from './router'

// Same warm grays as the Tailwind tokens (assets/styles.css), so that PrimeVue
// surfaces and hand-written ones match.
const surface = {
  0: '#ffffff',
  50: 'var(--color-gray-50)',
  100: 'var(--color-gray-100)',
  200: 'var(--color-gray-200)',
  300: 'var(--color-gray-300)',
  400: 'var(--color-gray-400)',
  500: 'var(--color-gray-500)',
  600: 'var(--color-gray-600)',
  700: 'var(--color-gray-700)',
  800: 'var(--color-gray-800)',
  900: 'var(--color-gray-900)',
  950: 'var(--color-gray-950)',
}

const ConcertsTheme = definePreset(Aura, {
  semantic: {
    primary: {
      50:  '#fff0f8',
      100: '#ffdcf2',
      200: '#ffbce7',
      300: '#ff8fd5',
      400: '#ff79c6',
      500: '#f550ae',
      600: '#d4308e',
      700: '#b02073',
      800: '#8e1b5e',
      900: '#6e1549',
      950: '#420b2c',
    },
    colorScheme: {
      light: {
        surface,
        // One step darker than Aura's default: readable white text on buttons, readable pink text on white
        primary: {
          color: '{primary.600}',
          contrastColor: '#ffffff',
          hoverColor: '{primary.700}',
          activeColor: '{primary.800}',
        },
      },
      dark: { surface },
    },
  },
})

const app = createApp(App)

app.use(PrimeVue, {
  locale: fr,
  theme: {
    preset: ConcertsTheme,
    options: {
      darkModeSelector: '.dark',
    },
  },
})

app.use(ToastService)
app.use(ConfirmationService)
app.directive('tooltip', Tooltip)
app.use(router)

// A deploy renames the chunks: a tab left open cannot load a view it has not shown yet.
// Loading the page again gets the new version; if that does not help either, say so.
let missingChunk: unknown
window.addEventListener('vite:preloadError', (event) => { missingChunk = event.payload })
router.onError((error, to) => {
  if (error !== missingChunk) return console.error(error)
  const lastReload = Number(sessionStorage.getItem('chunk-reload'))
  if (navigator.onLine && Date.now() - lastReload > 10_000) {
    sessionStorage.setItem('chunk-reload', String(Date.now()))
    window.location.assign(to.fullPath)
    return
  }
  app.config.globalProperties.$toast.add({
    severity: 'error', summary: 'Page indisponible', detail: 'Vérifiez votre connexion et réessayez.', life: 6000,
  })
})

app.mount('#app')
