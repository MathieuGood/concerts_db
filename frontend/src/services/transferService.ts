import { api } from './api'

export async function downloadExport(): Promise<void> {
  const url = URL.createObjectURL(await api.download('/transfer/export'))
  const a = document.createElement('a')
  a.href = url
  const stamp = new Date().toISOString().slice(0, 19).replace(/[-:T]/g, (c) => c === 'T' ? '_' : '')
  a.download = `concerts_${stamp}.csv`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export interface ImportRow {
  row: number
  event_date: string
  venue: string
  artists: string
  status: 'import' | 'skip' | 'error'
  reason?: string
}

export interface ImportReport {
  dry_run: boolean
  total: number
  imported: number
  skipped: number
  errors: number
  rows: ImportRow[]
}

export function runImport(file: File, dryRun: boolean): Promise<ImportReport> {
  const formData = new FormData()
  formData.append('file', file)
  return api.upload<ImportReport>(`/transfer/import?dry_run=${dryRun}`, formData)
}
