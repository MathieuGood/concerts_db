import { ref, computed } from 'vue'
import { getStoredUser, clearSession, type User } from '@/services/authService'
import { useAsk } from '@/composables/useAsk'

const user = ref<User | null>(getStoredUser())

export function useAuth() {
  const ask = useAsk()
  const isAdmin = computed(() => user.value?.is_admin ?? false)

  function setUser(u: User | null) {
    user.value = u
  }

  // Full page load: nothing private stays in memory.
  function logout() {
    clearSession()
    user.value = null
    window.location.href = '/login'
  }

  async function confirmLogout() {
    const accepted = await ask({
      header: 'Se déconnecter',
      message: 'Voulez-vous vraiment vous déconnecter ?',
      acceptLabel: 'Se déconnecter',
    })
    if (accepted) logout()
  }

  return { user, isAdmin, setUser, logout, confirmLogout }
}
