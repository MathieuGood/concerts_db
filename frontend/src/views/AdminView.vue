<script setup lang="ts">
import { ref, onMounted } from 'vue'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Checkbox from 'primevue/checkbox'
import ProgressSpinner from 'primevue/progressspinner'
import LoadError from '@/components/LoadError.vue'
import PasswordField from '@/components/PasswordField.vue'
import { adminService, type CreateUserPayload } from '@/services/adminService'
import type { User } from '@/services/authService'
import { useAsk } from '@/composables/useAsk'
import { useAuth } from '@/composables/useAuth'
import { useGoBack } from '@/composables/useGoBack'
import { useNotify } from '@/composables/useNotify'

const ask = useAsk()
const notify = useNotify()
const goBack = useGoBack()
const { user: currentUser } = useAuth()

const users = ref<User[]>([])
const loading = ref(true)
const loadError = ref('')

const emptyForm = (): CreateUserPayload => ({ email: '', password: '', name: '', is_admin: false })
const form = ref(emptyForm())
const creating = ref(false)

// Password reset, open for one user at a time
const resettingId = ref<number | null>(null)
const resetPassword = ref('')
const resetting = ref(false)

async function fetchUsers() {
  loadError.value = ''
  try {
    users.value = await adminService.getUsers()
  } catch (e: unknown) {
    loadError.value = e instanceof Error ? e.message : 'Erreur inconnue.'
    notify.error('Chargement impossible', e)
  } finally {
    loading.value = false
  }
}

async function createUser() {
  creating.value = true
  try {
    await adminService.createUser({ ...form.value, name: form.value.name || undefined })
    form.value = emptyForm()
    notify.success('Compte créé')
    await fetchUsers()
  } catch (e: unknown) {
    notify.error('Création impossible', e)
  } finally {
    creating.value = false
  }
}

async function deleteUser(u: User) {
  const accepted = await ask({
    header: 'Supprimer le compte',
    message: `Supprimer le compte de ${u.name || u.email} ? Cette action est définitive.`,
    acceptLabel: 'Supprimer',
    danger: true,
  })
  if (!accepted) return
  try {
    await adminService.deleteUser(u.id)
    notify.success('Compte supprimé')
    await fetchUsers()
  } catch (e: unknown) {
    notify.error('Suppression impossible', e)
  }
}

function toggleReset(id: number) {
  resettingId.value = resettingId.value === id ? null : id
  resetPassword.value = ''
}

async function submitReset(u: User) {
  resetting.value = true
  try {
    await adminService.resetUserPassword(u.id, resetPassword.value)
    notify.success('Mot de passe modifié', `Nouveau mot de passe enregistré pour ${u.name || u.email}.`)
    toggleReset(u.id)
  } catch (e: unknown) {
    notify.error('Modification impossible', e)
  } finally {
    resetting.value = false
  }
}

onMounted(fetchUsers)
</script>

<template>
  <div class="max-w-2xl mx-auto space-y-6">
    <div class="flex items-center gap-2 -ml-2">
      <Button icon="pi pi-arrow-left" text rounded severity="secondary" aria-label="Retour" @click="goBack" />
      <h1 class="text-2xl font-semibold tracking-tight">Utilisateurs</h1>
    </div>

    <div v-if="loading" class="flex justify-center py-16">
      <ProgressSpinner class="size-10!" aria-label="Chargement" />
    </div>
    <LoadError v-else-if="loadError" :message="loadError" @retry="fetchUsers" />

    <ul v-else class="bg-white dark:bg-gray-900 rounded-xl divide-y divide-gray-100 dark:divide-gray-800">
      <li v-for="u in users" :key="u.id" class="px-4 py-3">
        <div class="flex items-center gap-2">
          <div class="flex-1 min-w-0">
            <p class="font-medium truncate">
              {{ u.name || u.email }}
              <span v-if="u.is_admin" class="ml-1 text-xs font-normal text-gray-500 dark:text-gray-400">Admin</span>
            </p>
            <p class="text-sm text-gray-500 dark:text-gray-400 truncate">
              <template v-if="u.name">{{ u.email }} · </template>depuis le
              {{ new Date(u.created_at).toLocaleDateString('fr-FR', { dateStyle: 'medium' }) }}
            </p>
          </div>
          <!-- Your own password is changed from the profile, which keeps you signed in -->
          <template v-if="u.id !== currentUser?.id">
            <Button
              icon="pi pi-key"
              text
              rounded
              severity="secondary"
              :aria-label="`Réinitialiser le mot de passe de ${u.name || u.email}`"
              :aria-expanded="resettingId === u.id"
              @click="toggleReset(u.id)"
            />
            <Button
              icon="pi pi-trash"
              text
              rounded
              severity="danger"
              :aria-label="`Supprimer le compte de ${u.name || u.email}`"
              @click="deleteUser(u)"
            />
          </template>
        </div>
        <form v-if="resettingId === u.id" class="mt-3 pb-1 space-y-3" @submit.prevent="submitReset(u)">
          <PasswordField v-model="resetPassword" label="Nouveau mot de passe" autocomplete="new-password" />
          <div class="flex justify-end gap-2">
            <Button label="Annuler" size="small" text severity="secondary" @click="toggleReset(u.id)" />
            <Button type="submit" label="Enregistrer" size="small" :loading="resetting" :disabled="!resetPassword" />
          </div>
        </form>
      </li>
    </ul>

    <form class="bg-white dark:bg-gray-900 rounded-xl p-4 sm:p-6 flex flex-col gap-4" @submit.prevent="createUser">
      <h2 class="font-semibold">Ajouter un utilisateur</h2>
      <div class="flex flex-col gap-1.5">
        <label for="new-user-name" class="text-sm font-medium">Nom</label>
        <InputText id="new-user-name" v-model="form.name" fluid autocomplete="off" />
      </div>
      <div class="flex flex-col gap-1.5">
        <label for="new-user-email" class="text-sm font-medium">E-mail</label>
        <InputText id="new-user-email" v-model="form.email" type="email" fluid autocomplete="off" required />
      </div>
      <PasswordField v-model="form.password" label="Mot de passe" autocomplete="new-password" />
      <label class="flex items-center gap-2 touch:min-h-11 text-sm cursor-pointer">
        <Checkbox v-model="form.is_admin" binary />
        Administrateur
      </label>
      <Button type="submit" label="Créer le compte" :loading="creating" class="sm:self-start" />
    </form>
  </div>
</template>
