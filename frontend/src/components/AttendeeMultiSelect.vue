<script setup lang="ts">
import { computed, ref } from 'vue'
import MultiSelect from 'primevue/multiselect'
import InputText from 'primevue/inputtext'
import Button from 'primevue/button'
import EntityForm from '@/components/library/EntityForm.vue'
import FieldError from './FieldError.vue'
import FormField from '@/components/library/FormField.vue'
import { attendeeService } from '@/services/attendeeService'
import { useNestedForm } from '@/composables/useNestedForms'
import { useNotify } from '@/composables/useNotify'
import { personName } from '@/utils/format'
import type { Attendee } from '@/models/Attendee'

const props = defineProps<{ attendees: Attendee[]; canCreate: boolean }>()
const model = defineModel<number[]>({ required: true })
const emit = defineEmits<{ created: [attendee: Attendee] }>()

const notify = useNotify()

const sortedAttendees = computed(() =>
  [...props.attendees].sort((a, b) => personName(a).localeCompare(personName(b), 'fr')),
)

const selectRef = ref<{ hide: () => void } | null>(null)
const filterText = ref('')

const creating = ref(false)
const isBlocking = useNestedForm(() => creating.value)
const saving = ref(false)
const firstname = ref('')
const lastname = ref('')

function startCreate() {
  const [first = '', ...rest] = filterText.value.trim().split(/\s+/)
  firstname.value = first
  lastname.value = rest.join(' ')
  creating.value = true
  selectRef.value?.hide()
}

async function create() {
  if (saving.value) return
  saving.value = true
  try {
    const attendee = await attendeeService.create(firstname.value.trim(), lastname.value.trim())
    emit('created', attendee)
    model.value = [...model.value, attendee.id]
    creating.value = false
  } catch (e) {
    notify.error('Enregistrement impossible', e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div>
    <MultiSelect
      ref="selectRef"
      v-model="model"
      :options="sortedAttendees"
      :option-label="personName"
      option-value="id"
      aria-label="Accompagnants"
      placeholder="Choisir des personnes"
      display="chip"
      :show-toggle-all="false"
      filter
      auto-filter-focus
      reset-filter-on-hide
      filter-placeholder="Rechercher"
      fluid
      @filter="filterText = $event.value"
      @before-show="filterText = ''"
    >
      <template v-if="canCreate" #footer>
        <div class="p-1 border-t border-gray-100 dark:border-gray-800">
          <Button
            icon="pi pi-plus"
            :label="filterText.trim() ? `Nouvelle personne « ${filterText.trim()} »` : 'Nouvelle personne'"
            text
            size="small"
            fluid
            class="justify-start!"
            @click="startCreate"
          />
        </div>
      </template>
    </MultiSelect>

    <div v-if="creating" class="mt-2 p-4 rounded-xl bg-gray-50 dark:bg-gray-950/60">
      <p class="mb-3 text-sm font-medium">Nouvelle personne</p>
      <FieldError v-if="isBlocking" message="Validez ou annulez cette saisie avant d'enregistrer le concert." class="mb-3 mt-0!" />
      <EntityForm save-label="Ajouter" :valid="firstname.trim() !== ''" :saving="saving" @save="create" @cancel="creating = false">
        <FormField label="Prénom">
          <InputText v-model="firstname" fluid />
        </FormField>
        <FormField label="Nom" optional>
          <InputText v-model="lastname" fluid />
        </FormField>
      </EntityForm>
    </div>
  </div>
</template>

<style scoped>
:deep(.p-multiselect-label) {
  flex-wrap: wrap;
}
</style>
