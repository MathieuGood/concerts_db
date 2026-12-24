import type { Event } from '@/models/Event'

/** plural(1, 'concert') → "1 concert", plural(2, 'concert') → "2 concerts" */
export function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  return `${count.toLocaleString('fr-FR')} ${count < 2 ? singular : pluralForm}`
}

/** Formats an API date ("2006-05-18") without any timezone shift. */
export function formatDate(iso: string, options: Intl.DateTimeFormatOptions = { dateStyle: 'medium' }): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', options)
}

export function artistNames(event: Event): string {
  return event.concerts.map((c) => c.artist?.name).filter(Boolean).join(', ') || event.name || 'Sans artiste'
}

export function personName(p: { firstname: string; lastname?: string | null }): string {
  return [p.firstname, p.lastname].filter(Boolean).join(' ')
}

export function festivalName(f: { name: string; year?: number | null }): string {
  return f.year ? `${f.name} ${f.year}` : f.name
}
