<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import ToggleSwitch from 'primevue/toggleswitch'
import ApiKeys from '@/components/ApiKeys.vue'
import PasswordField from '@/components/PasswordField.vue'
import { changePassword, clearSession, login, saveSession } from '@/services/authService'
import { useAuth } from '@/composables/useAuth'
import { useNotify } from '@/composables/useNotify'
import { useTheme } from '@/composables/useTheme'

const router = useRouter()
const notify = useNotify()
const { user, isAdmin, setUser, confirmLogout } = useAuth()
const { isDark, toggleTheme } = useTheme()

const adminLinks = [
  { to: '/admin', label: 'Utilisateurs', icon: 'pi pi-users' },
  { to: '/import', label: 'Import et export', icon: 'pi pi-database' },
]

const emptyForm = () => ({ current: '', next: '', confirm: '' })
const form = ref(emptyForm())
const formError = ref('')
const saving = ref(false)
const changing = ref(false)

async function submitPassword() {
  if (!user.value) return
  formError.value = ''
  if (form.value.next !== form.value.confirm) {
    formError.value = 'Les deux nouveaux mots de passe sont différents.'
    return
  }
  saving.value = true
  try {
    await changePassword(form.value.current, form.value.next)
    await renewSession(user.value.email, form.value.next)
    form.value = emptyForm()
    changing.value = false
  } catch (e: unknown) {
    formError.value = e instanceof Error ? e.message : 'Modification impossible.'
  } finally {
    saving.value = false
  }
}

/** The server revokes every token when the password changes, this one included. */
async function renewSession(email: string, password: string) {
  try {
    const data = await login(email, password)
    saveSession(data)
    setUser(data.user)
    notify.success('Mot de passe modifié')
  } catch {
    clearSession()
    setUser(null)
    notify.success('Mot de passe modifié', 'Reconnectez-vous avec le nouveau.')
    router.replace('/login')
  }
}
</script>

<template>
  <div v-if="user" class="max-w-lg mx-auto space-y-8">
    <div>
      <h1 class="text-2xl font-semibold tracking-tight break-words">{{ user.name || 'Profil' }}</h1>
      <p class="mt-1 text-sm text-gray-500 dark:text-gray-400 break-words">{{ user.email }}</p>
    </div>

    <div class="bg-white dark:bg-gray-900 rounded-xl divide-y divide-gray-100 dark:divide-gray-800 overflow-hidden">
      <label class="flex items-center gap-3 px-4 min-h-14 cursor-pointer">
        <i class="pi pi-moon text-gray-400" aria-hidden="true" />
        <span class="flex-1">Thème sombre</span>
        <ToggleSwitch :model-value="isDark" @update:model-value="toggleTheme" />
      </label>
      <template v-if="isAdmin">
        <RouterLink
          v-for="link in adminLinks"
          :key="link.to"
          :to="link.to"
          class="flex items-center gap-3 px-4 min-h-14 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors"
        >
          <i :class="link.icon" class="text-gray-400" aria-hidden="true" />
          <span class="flex-1">{{ link.label }}</span>
          <i class="pi pi-chevron-right text-xs! text-gray-400" aria-hidden="true" />
        </RouterLink>
      </template>
      <button
        type="button"
        :aria-expanded="changing"
        class="flex w-full items-center gap-3 px-4 min-h-14 text-left cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800/50 -outline-offset-2! transition-colors"
        @click="changing = !changing"
      >
        <i class="pi pi-lock text-gray-400" aria-hidden="true" />
        <span class="flex-1">Mot de passe</span>
        <i class="pi pi-chevron-down text-xs! text-gray-400 transition-transform" :class="{ 'rotate-180': changing }" aria-hidden="true" />
      </button>
      <form v-if="changing" class="p-4 flex flex-col gap-4" @submit.prevent="submitPassword">
      <!-- Lets password managers know which account is being updated -->
      <input type="email" :value="user.email" autocomplete="username" hidden />
      <PasswordField v-model="form.current" label="Mot de passe actuel" autocomplete="current-password" />
      <PasswordField v-model="form.next" label="Nouveau mot de passe" autocomplete="new-password" />
      <PasswordField v-model="form.confirm" label="Confirmer le nouveau mot de passe" autocomplete="new-password" />
      <p v-if="formError" role="alert" class="text-sm text-red-600 dark:text-red-400">{{ formError }}</p>
      <Button type="submit" label="Changer le mot de passe" :loading="saving" class="sm:self-start" />
      </form>
    </div>

    <ApiKeys />

    <Button label="Se déconnecter" icon="pi pi-sign-out" severity="secondary" outlined fluid @click="confirmLogout" />
  </div>
</template>
