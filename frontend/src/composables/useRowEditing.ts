import { ref, type Ref } from 'vue'
import { useAsk } from '@/composables/useAsk'
import { useNotify } from '@/composables/useNotify'

export interface EditingConfig<Item extends { id: number }, Draft> {
  emptyDraft: () => Draft
  toDraft: (item: Item) => Draft
  isValid: (draft: Draft) => boolean
  /** Creates the entity when `id` is null, updates it otherwise. */
  save: (draft: Draft, id: number | null) => Promise<void>
  remove: (item: Item) => Promise<void>
  /** Name shown in the delete confirmation. */
  label: (item: Item) => string
}

/** One draft at a time, shared by the add form and the edit forms. */
export function useRowEditing<Item extends { id: number }, Draft>(config: EditingConfig<Item, Draft>) {
  const ask = useAsk()
  const notify = useNotify()

  const editingId = ref<number | 'new' | null>(null)
  const draft = ref(config.emptyDraft()) as Ref<Draft>
  const saving = ref(false)

  function open(id: number | 'new', value: Draft) {
    if (saving.value) return
    draft.value = value
    editingId.value = id
  }
  const startAdd = () => open('new', config.emptyDraft())
  const startEdit = (item: Item) => open(item.id, config.toDraft(item))
  const cancel = () => { if (!saving.value) editingId.value = null }

  /** On failure the form stays open with what was typed. */
  async function save() {
    const id = editingId.value
    if (id === null || saving.value || !config.isValid(draft.value)) return
    saving.value = true
    try {
      await config.save(draft.value, id === 'new' ? null : id)
      editingId.value = null
      if (id === 'new') notify.success('Ajout enregistré')
    } catch (error) {
      notify.error('Enregistrement impossible', error)
    } finally {
      saving.value = false
    }
  }

  async function remove(item: Item) {
    const accepted = await ask({
      header: 'Confirmer la suppression',
      message: `Supprimer « ${config.label(item)} » ?`,
      acceptLabel: 'Supprimer',
      danger: true,
    })
    if (!accepted) return
    saving.value = true
    try {
      await config.remove(item)
      editingId.value = null
    } catch (error) {
      notify.error('Suppression impossible', error)
    } finally {
      saving.value = false
    }
  }

  return { editingId, draft, saving, startAdd, startEdit, cancel, save, remove }
}
