import { ref } from 'vue'

// The initial class is set by the inline script of index.html, before the first paint.
const isDark = ref(document.documentElement.classList.contains('dark'))

function apply(dark: boolean) {
  isDark.value = dark
  document.documentElement.classList.toggle('dark', dark)
  document.querySelector<HTMLMetaElement>('meta[name=theme-color]')!.content = dark ? '#1a1923' : '#f5f5f5'
}

window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', (e) => {
  if (!localStorage.getItem('theme')) apply(e.matches)
})

export function useTheme() {
  function toggleTheme() {
    apply(!isDark.value)
    localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
  }
  return { isDark, toggleTheme }
}
