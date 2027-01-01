import { ref, type Ref } from 'vue'
import { DISCARD, useAsk } from '@/composables/useAsk'
import { useNotify } from '@/composables/useNotify'

export interface EditingConfig<Item extends { id: number }, Draft> {
  emptyDraft: () => Draft
  /** May read the item again first, so that the edit does not start from an old copy. */
  toDraft: (item: Item) => Draft | Promise<Draft>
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

  let pristine = ''
  const hasChanges = () => editingId.value !== null && JSON.stringify(draft.value) !== pristine
  const confirmDiscard = async () => !hasChanges() || (await ask(DISCARD))

  async function open(id: number | 'new', read: () => Draft | Promise<Draft>) {
    if (saving.value || !(await confirmDiscard())) return
    try {
      const value = await read()
      if (saving.value) return
      draft.value = value
      pristine = JSON.stringify(value)
      editingId.value = id
    } catch (error) {
      notify.error('Chargement impossible', error)
    }
  }
  const startAdd = () => open('new', config.emptyDraft)
  const startEdit = (item: Item) => open(item.id, () => config.toDraft(item))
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

  return { editingId, draft, saving, startAdd, startEdit, cancel, save, remove, hasChanges, confirmDiscard }
}
