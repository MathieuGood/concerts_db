<script setup lang="ts" generic="T extends { id: number }, Draft">
import { computed, ref, type Ref } from 'vue'
import Select from 'primevue/select'
import Button from 'primevue/button'
import EntityForm from '@/components/library/EntityForm.vue'
import FieldError from './FieldError.vue'
import { useNestedForm } from '@/composables/useNestedForms'
import { useNotify } from '@/composables/useNotify'

/** Select of an existing entity, with a form below it to create one or edit the selected one. */
const props = defineProps<{
  items: T[]
  itemLabel: (item: T) => string
  /** Accessible name and texts, e.g. "Salle", "Choisir une salle", "Nouvelle salle", "Modifier la salle". */
  label: string
  placeholder: string
  createLabel: string
  editLabel: string
  clearable?: boolean
  invalid?: boolean
  /** Loads what the form needs, before it opens. */
  prepare?: () => Promise<void>
  /** Draft for a new entity, with the text typed in the filter. */
  emptyDraft: (name: string) => Draft
  toDraft: (item: T) => Draft | Promise<Draft>
  isValid: (draft: Draft) => boolean
  /** Creates the entity when `id` is null, updates it otherwise. */
  save: (draft: Draft, id: number | null) => Promise<T>
}>()
const model = defineModel<number | null>({ required: true })
const emit = defineEmits<{ saved: [item: T] }>()
defineSlots<{ form(props: { draft: Draft }): unknown }>()

const notify = useNotify()

const sortedItems = computed(() =>
  [...props.items].sort((a, b) => props.itemLabel(a).localeCompare(props.itemLabel(b), 'fr')),
)
const selected = computed(() => props.items.find((item) => item.id === model.value) ?? null)

const selectRef = ref<{ hide: () => void } | null>(null)
const filterText = ref('')

// ── Form ──────────────────────────────────────────────────────────────────────
const editingId = ref<number | 'new' | null>(null)
const draft = ref(null) as Ref<Draft | null>
const saving = ref(false)
const isBlocking = useNestedForm(() => editingId.value !== null)

async function open(id: number | 'new', value: Draft | Promise<Draft>) {
  try {
    ;[draft.value] = await Promise.all([value, props.prepare?.()])
    editingId.value = id
  } catch (e) {
    notify.error('Chargement impossible', e)
  }
}

function startCreate() {
  const name = filterText.value.trim()
  selectRef.value?.hide()
  open('new', props.emptyDraft(name))
}

function select(id: number | null) {
  editingId.value = null
  model.value = id
}

/** On failure the form stays open with what was typed. */
async function submit() {
  if (!draft.value || saving.value || !props.isValid(draft.value)) return
  saving.value = true
  try {
    const item = await props.save(draft.value, editingId.value === 'new' ? null : editingId.value)
    emit('saved', item)
    model.value = item.id
    editingId.value = null
  } catch (e) {
    notify.error('Enregistrement impossible', e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <div class="flex items-center gap-1">
      <Select
        ref="selectRef"
        :model-value="model"
        :options="sortedItems"
        :option-label="itemLabel"
        option-value="id"
        :aria-label="label"
        :placeholder="placeholder"
        :show-clear="clearable"
        :invalid="invalid"
        filter
        auto-filter-focus
        reset-filter-on-hide
        filter-placeholder="Rechercher"
        class="flex-1 min-w-0"
        @filter="filterText = $event.value"
        @before-show="filterText = ''"
        @update:model-value="select"
      >
        <template #footer>
          <div class="p-1 border-t border-gray-100 dark:border-gray-800">
            <Button
              icon="pi pi-plus"
              :label="filterText.trim() ? `${createLabel} « ${filterText.trim()} »` : createLabel"
              text
              size="small"
              fluid
              class="justify-start!"
              @click="startCreate"
            />
          </div>
        </template>
      </Select>
      <Button
        v-if="selected && editingId === null"
        icon="pi pi-pencil"
        text
        rounded
        severity="secondary"
        :aria-label="editLabel"
        @click="open(selected.id, toDraft(selected))"
      />
    </div>

    <div v-if="editingId !== null && draft" class="mt-2 p-4 rounded-xl bg-gray-50 dark:bg-gray-950/60">
      <p class="mb-3 text-sm font-medium">{{ editingId === 'new' ? createLabel : editLabel }}</p>
      <FieldError v-if="isBlocking" message="Validez ou annulez cette saisie avant d'enregistrer le concert." class="mb-3 mt-0!" />
      <EntityForm :save-label="editingId === 'new' ? 'Ajouter' : 'Valider'" :valid="isValid(draft)" :saving="saving" @save="submit" @cancel="editingId = null">
        <slot name="form" :draft="draft" />
      </EntityForm>
    </div>
  </div>
</template>
