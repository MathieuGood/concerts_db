import { useToast } from 'primevue/usetoast'

export function useNotify() {
  const toast = useToast()
  return {
    success: (summary: string, detail?: string) => toast.add({ severity: 'success', summary, detail, life: 3000 }),
    /** Shows what failed, with the message of the error (the server's when there is one). */
    error: (summary: string, e: unknown) =>
      toast.add({ severity: 'error', summary, detail: e instanceof Error ? e.message : undefined, life: 6000 }),
  }
}
