<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Select from 'primevue/select'
import LoadError from '@/components/LoadError.vue'
import { useAsk } from '@/composables/useAsk'
import { useNotify } from '@/composables/useNotify'
import { createApiKey, deleteApiKey, getApiKeys, type ApiKey, type ApiKeyScope } from '@/services/apiKeyService'

const ask = useAsk()
const notify = useNotify()

const scopes: { value: ApiKeyScope; label: string }[] = [
  { value: 'read', label: 'Lecture' },
  { value: 'write', label: 'Lecture, ajout et correction' },
  { value: 'delete', label: 'Lecture, ajout, correction et suppression' },
]
const scopeLabel = (scope: ApiKeyScope) => scopes.find((s) => s.value === scope)?.label

const keys = ref<ApiKey[]>([])
const loadError = ref('')
const name = ref('')
const scope = ref<ApiKeyScope>('write')
const saving = ref(false)
const newKey = ref('')

async function load() {
  loadError.value = ''
  try {
    keys.value = await getApiKeys()
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : 'Erreur inconnue.'
  }
}

async function create() {
  if (!name.value.trim()) return
  saving.value = true
  try {
    newKey.value = (await createApiKey(name.value, scope.value)).key
    name.value = ''
    await load()
  } catch (e) {
    notify.error('Création impossible', e)
  } finally {
    saving.value = false
  }
}

async function copy() {
  try {
    await navigator.clipboard.writeText(newKey.value)
    notify.success('Clé copiée')
  } catch (e) {
    notify.error('Copie impossible', e)
  }
}

async function revoke(key: ApiKey) {
  const accepted = await ask({
    header: 'Révoquer la clé',
    message: `« ${key.name} » cessera de fonctionner immédiatement.`,
    acceptLabel: 'Révoquer',
    danger: true,
  })
  if (!accepted) return
  try {
    await deleteApiKey(key.id)
    newKey.value = ''
    await load()
  } catch (e) {
    notify.error('Révocation impossible', e)
  }
}

// The server sends UTC without a time zone.
const day = (value: string) => new Date(`${value}Z`).toLocaleDateString('fr-FR')

onMounted(load)
</script>

<template>
  <section class="bg-white dark:bg-gray-900 rounded-xl p-4 sm:p-6 flex flex-col gap-4">
    <div>
      <h2 class="font-semibold">Clés API</h2>
      <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">
        Pour laisser un programme, comme Claude, consulter et compléter vos concerts.
      </p>
    </div>

    <LoadError v-if="loadError" :message="loadError" @retry="load" />
    <ul v-else-if="keys.length" class="divide-y divide-gray-100 dark:divide-gray-800">
      <li v-for="key in keys" :key="key.id" class="flex items-center gap-3 py-2">
        <div class="flex-1 min-w-0">
          <p class="break-words">{{ key.name }}</p>
          <p class="text-sm text-gray-500 dark:text-gray-400">
            {{ scopeLabel(key.scope) }} ·
            {{ key.last_used_at ? `utilisée le ${day(key.last_used_at)}` : 'jamais utilisée' }}
          </p>
        </div>
        <Button label="Révoquer" severity="danger" text :aria-label="`Révoquer ${key.name}`" @click="revoke(key)" />
      </li>
    </ul>

    <div v-if="newKey" role="status" class="rounded-lg bg-gray-100 dark:bg-gray-800 p-3 flex flex-col gap-2">
      <p class="text-sm">Copiez cette clé maintenant : elle ne sera plus jamais affichée.</p>
      <code class="text-sm break-all select-all">{{ newKey }}</code>
      <Button label="Copier" icon="pi pi-copy" severity="secondary" class="self-start" @click="copy" />
    </div>

    <form class="flex flex-col gap-4" @submit.prevent="create">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        Nom de la clé
        <InputText v-model="name" placeholder="Claude" autocomplete="off" fluid />
      </label>
      <div class="flex flex-col gap-1.5 text-sm font-medium">
        <label for="api-key-scope">Droits</label>
        <Select v-model="scope" input-id="api-key-scope" :options="scopes" option-label="label" option-value="value" fluid />
      </div>
      <Button type="submit" label="Créer une clé" :loading="saving" :disabled="!name.trim()" class="sm:self-start" />
    </form>
  </section>
</template>
