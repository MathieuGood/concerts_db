<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import InputText from 'primevue/inputtext'
import Button from 'primevue/button'
import PasswordField from '@/components/PasswordField.vue'
import { login, saveSession } from '@/services/authService'
import { ApiError } from '@/services/api'
import { useAuth } from '@/composables/useAuth'

const route = useRoute()
const router = useRouter()
const { setUser } = useAuth()

const email = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)

/** Page asked for before signing in; only paths of this app are accepted. */
function redirectTarget(): string {
  const target = route.query.redirect
  return typeof target === 'string' && /^\/(?![/\\])/.test(target) ? target : '/'
}

async function submit() {
  error.value = ''
  loading.value = true
  try {
    const data = await login(email.value, password.value)
    saveSession(data)
    setUser(data.user)
    router.replace(redirectTarget())
  } catch (e: unknown) {
    if (e instanceof ApiError && e.status === 401) error.value = 'E-mail ou mot de passe incorrect.'
    else error.value = e instanceof Error ? e.message : 'Connexion impossible.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="max-w-sm mx-auto pt-8 sm:pt-20">
    <h1 class="text-2xl font-semibold tracking-tight">Connexion</h1>
    <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">
      {{ route.query.expired ? 'Votre session a expiré, reconnectez-vous.' : 'Pour ajouter et modifier vos concerts.' }}
    </p>

    <form class="mt-8 flex flex-col gap-5" @submit.prevent="submit">
      <div class="flex flex-col gap-1.5">
        <label for="login-email" class="text-sm font-medium">E-mail</label>
        <InputText id="login-email" v-model="email" type="email" fluid autocomplete="email" required />
      </div>

      <PasswordField v-model="password" label="Mot de passe" autocomplete="current-password" />

      <p v-if="error" role="alert" class="text-sm text-red-600 dark:text-red-400">{{ error }}</p>

      <Button type="submit" label="Se connecter" :loading="loading" fluid />
    </form>
  </div>
</template>
