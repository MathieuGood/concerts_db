import { useConfirm } from 'primevue/useconfirm'

interface Question {
  header: string
  message: string
  acceptLabel: string
  rejectLabel?: string
  danger?: boolean
  /** Closes the dialog, as if it had been declined. */
  signal?: AbortSignal
}

/** Promise version of the PrimeVue ConfirmDialog: resolves to true when accepted. */
export function useAsk() {
  const confirm = useConfirm()
  return ({ header, message, acceptLabel, rejectLabel = 'Annuler', danger = false, signal }: Question) =>
    new Promise<boolean>((resolve) => {
      signal?.addEventListener('abort', () => {
        confirm.close()
        resolve(false)
      })
      confirm.require({
        header,
        message,
        rejectProps: { label: rejectLabel, severity: 'secondary', text: true },
        acceptProps: { label: acceptLabel, severity: danger ? 'danger' : undefined },
        accept: () => resolve(true),
        reject: () => resolve(false),
        onHide: () => resolve(false),
      })
    })
}
