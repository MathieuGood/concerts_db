import type { Event } from '@/models/Event'
import { normalize } from './search'

/** plural(1, 'concert') → "1 concert", plural(2, 'concert') → "2 concerts" */
export function plural(count: number, singular: string, pluralForm = `${singular}s`): string {
  return `${count.toLocaleString('fr-FR')} ${count < 2 ? singular : pluralForm}`
}

/** ordinal(1) → "1re", ordinal(2) → "2e" (feminine: "la 1re fois") */
export const ordinal = (n: number) => (n === 1 ? '1re' : `${n}e`)

/** Formats an API date ("2006-05-18") without any timezone shift. */
export function formatDate(iso: string, options: Intl.DateTimeFormatOptions = { dateStyle: 'medium' }): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', options)
}

export function artistNames(event: Event): string {
  return event.concerts.map((c) => c.artist?.name).filter(Boolean).join(', ') || event.name || 'Sans artiste'
}

/** "La Laiterie, Strasbourg", or just "Dour" when the venue has the name of its city. */
export function placeName({ venue }: Event): string {
  const city = venue?.city?.name
  return [venue?.name, city && normalize(city) !== normalize(venue!.name) ? city : null].filter(Boolean).join(', ')
}

export function personName(p: { firstname: string; lastname?: string | null }): string {
  return [p.firstname, p.lastname].filter(Boolean).join(' ')
}

export function festivalName(f: { name: string; year?: number | null }): string {
  return f.year ? `${f.name} ${f.year}` : f.name
}

/** 75.4 → "1:15" */
export function formatDuration(seconds: number): string {
  const total = Math.round(seconds)
  const [h, m, s] = [Math.floor(total / 3600), Math.floor(total / 60) % 60, total % 60]
  const pad = (n: number) => String(n).padStart(2, '0')
  return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`
}

export function formatSize(bytes: number): string {
  const units = ['o', 'Ko', 'Mo', 'Go']
  let i = 0
  while (bytes >= 1000 && i < units.length - 1) {
    bytes /= 1000
    i++
  }
  return `${bytes.toLocaleString('fr-FR', { maximumFractionDigits: i > 1 && bytes < 10 ? 1 : 0 })} ${units[i]}`
}
