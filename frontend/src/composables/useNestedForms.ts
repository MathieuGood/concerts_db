import { inject, onScopeDispose, provide, readonly, ref, watch, type InjectionKey, type Ref } from 'vue'

interface NestedForms {
  open: Ref<Set<symbol>>
  /** True once the user tried to save the main form while a nested one was open. */
  blocking: Ref<boolean>
}

const KEY: InjectionKey<NestedForms> = Symbol('nested-forms')

/** For a form whose fields can open a small form of their own (new artist, new venue…). */
export function provideNestedForms() {
  const forms: NestedForms = { open: ref(new Set()), blocking: ref(false) }
  provide(KEY, forms)
  return forms
}

/** Tells the main form when this nested form is open. Returns whether it is what prevents saving. */
export function useNestedForm(isOpen: () => boolean) {
  const forms = inject(KEY, null)
  if (!forms) return readonly(ref(false))

  const id = Symbol()
  watch(isOpen, (open) => {
    if (open) forms.open.value.add(id)
    else forms.open.value.delete(id)
    if (!forms.open.value.size) forms.blocking.value = false
  }, { immediate: true, flush: 'sync' })
  onScopeDispose(() => forms.open.value.delete(id))
  return readonly(forms.blocking)
}
