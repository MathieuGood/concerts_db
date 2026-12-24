<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from 'primevue/button'
import ProgressSpinner from 'primevue/progressspinner'
import { downloadExport, runImport, type ImportReport, type ImportRow } from '@/services/transferService'
import { useGoBack } from '@/composables/useGoBack'
import { useNotify } from '@/composables/useNotify'
import { plural } from '@/utils/format'

const router = useRouter()
const notify = useNotify()
const goBack = useGoBack()

// ── Export ────────────────────────────────────────────────────────────────────

const exporting = ref(false)

async function doExport() {
  exporting.value = true
  try {
    await downloadExport()
  } catch (e) {
    notify.error('Export impossible', e)
  } finally {
    exporting.value = false
  }
}

// ── Import ────────────────────────────────────────────────────────────────────

const fileInput = ref<HTMLInputElement | null>(null)
const selectedFile = ref<File | null>(null)
const isDragging = ref(false)
const dryRunning = ref(false)
const importing = ref(false)
const report = ref<ImportReport | null>(null)
const importDone = ref(false)

function onDrop(e: DragEvent) {
  isDragging.value = false
  const file = e.dataTransfer?.files[0]
  if (file) processFile(file)
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // so that the same file can be chosen again once corrected
  if (file) processFile(file)
}

async function processFile(file: File) {
  if (dryRunning.value || importing.value) return
  selectedFile.value = file
  report.value = null
  importDone.value = false
  dryRunning.value = true
  try {
    report.value = await runImport(file, true)
  } catch (e) {
    notify.error('Fichier illisible', e)
    selectedFile.value = null
  } finally {
    dryRunning.value = false
  }
}

async function confirmImport() {
  if (!selectedFile.value || importing.value) return
  importing.value = true
  try {
    report.value = await runImport(selectedFile.value, false)
    importDone.value = true
    notify.success('Import terminé', plural(report.value.imported, 'concert importé', 'concerts importés'))
  } catch (e) {
    notify.error('Import impossible', e)
  } finally {
    importing.value = false
  }
}

function reset() {
  selectedFile.value = null
  report.value = null
  importDone.value = false
}

function statusLabel(row: ImportRow): string {
  if (row.status === 'import') return importDone.value ? 'Importé' : 'Nouveau'
  return row.status === 'skip' ? 'Doublon' : 'Erreur'
}
</script>

<template>
  <div class="max-w-2xl mx-auto space-y-6">
    <div class="flex items-center gap-2 -ml-2">
      <Button icon="pi pi-arrow-left" text rounded severity="secondary" aria-label="Retour" @click="goBack" />
      <h1 class="text-2xl font-semibold tracking-tight">Import et export</h1>
    </div>

    <section class="bg-white dark:bg-gray-900 rounded-xl p-4 sm:p-6 flex flex-col sm:flex-row sm:items-center gap-4">
      <div class="flex-1">
        <h2 class="font-semibold">Exporter</h2>
        <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">Tous vos concerts dans un fichier CSV.</p>
      </div>
      <Button icon="pi pi-download" label="Télécharger le CSV" :loading="exporting" @click="doExport" />
    </section>

    <section class="bg-white dark:bg-gray-900 rounded-xl p-4 sm:p-6 space-y-4">
      <h2 class="font-semibold">Importer</h2>

      <button
        type="button"
        class="w-full rounded-xl border-2 border-dashed px-4 py-8 text-center cursor-pointer transition-colors"
        :class="isDragging ? 'border-primary bg-primary/5' : 'border-gray-200 dark:border-gray-700 hover:border-primary'"
        @click="fileInput?.click()"
        @dragover.prevent="isDragging = true"
        @dragleave.prevent="isDragging = false"
        @drop.prevent="onDrop"
      >
        <i class="pi pi-file-import text-2xl! text-gray-400" aria-hidden="true" />
        <span class="mt-3 block text-sm font-medium break-words">
          {{ selectedFile ? selectedFile.name : 'Choisir un fichier CSV ou le déposer ici' }}
        </span>
        <span class="mt-1 block text-xs text-gray-500 dark:text-gray-400">
          {{ selectedFile ? 'Choisir un autre fichier' : "Un aperçu s'affiche avant l'import." }}
        </span>
      </button>
      <input ref="fileInput" type="file" accept=".csv" class="hidden" @change="onFileChange" />

      <div v-if="dryRunning" class="flex items-center justify-center gap-3 py-4">
        <ProgressSpinner class="size-7!" aria-hidden="true" />
        <span class="text-sm text-gray-500 dark:text-gray-400">Analyse en cours…</span>
      </div>

      <template v-if="report">
        <p class="text-sm">
          <span class="font-semibold">
            {{ plural(report.imported, importDone ? 'concert importé' : 'concert à importer',
              importDone ? 'concerts importés' : 'concerts à importer') }}</span>
          <span class="text-gray-500 dark:text-gray-400"> · {{ plural(report.skipped, 'doublon') }}</span>
          <span v-if="report.errors" class="text-red-600 dark:text-red-400"> · {{ plural(report.errors, 'erreur') }}</span>
        </p>

        <ul class="divide-y divide-gray-100 dark:divide-gray-800 max-h-[60dvh] overflow-y-auto">
          <li v-for="r in report.rows" :key="r.row" class="py-2.5 flex items-start gap-3 text-sm">
            <span class="w-8 shrink-0 text-xs leading-5 text-gray-400 tabular-nums">{{ r.row }}</span>
            <div class="flex-1 min-w-0">
              <p class="truncate">{{ r.artists || 'Sans artiste' }}</p>
              <p class="text-xs text-gray-500 dark:text-gray-400 truncate">{{ r.event_date }} · {{ r.venue }}</p>
              <p v-if="r.reason && r.status === 'error'" class="text-xs text-red-600 dark:text-red-400 break-words">{{ r.reason }}</p>
            </div>
            <span
              class="shrink-0 text-xs leading-5"
              :class="{
                'text-primary font-medium': r.status === 'import',
                'text-gray-500 dark:text-gray-400': r.status === 'skip',
                'text-red-600 dark:text-red-400 font-medium': r.status === 'error',
              }"
            >
              {{ statusLabel(r) }}
            </span>
          </li>
        </ul>

        <div class="flex justify-end gap-2">
          <template v-if="!importDone">
            <Button label="Annuler" text severity="secondary" :disabled="importing" @click="reset" />
            <Button
              :label="`Importer ${plural(report.imported, 'concert')}`"
              :disabled="report.imported === 0"
              :loading="importing"
              @click="confirmImport"
            />
          </template>
          <template v-else>
            <Button label="Importer un autre fichier" text severity="secondary" @click="reset" />
            <Button label="Voir les concerts" @click="router.push('/')" />
          </template>
        </div>
      </template>
    </section>
  </div>
</template>
