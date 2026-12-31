import type { Event } from '@/models/Event'
import type { City } from '@/models/City'
import type { Country } from '@/models/Country'
import { cityService } from '@/services/cityService'
import { countryService } from '@/services/countryService'
import { formatDate } from '@/utils/format'

// ── Formatting ───────────────────────────────────────────────────────────────

export function formatPeriod(first: string | null, last: string | null) {
  if (!first || !last) return ''
  return first === last ? formatDate(first) : `${formatDate(first)} – ${formatDate(last)}`
}

export function joinParts(...parts: (string | null | undefined)[]) {
  return parts.filter(Boolean).join(' · ')
}

export function venueAndCity(event: Event) {
  return [event.venue?.name, event.venue?.city?.name].filter(Boolean).join(', ')
}

// ── Stats ────────────────────────────────────────────────────────────────────

export interface EventStats {
  /** Number of different events. */
  count: number
  /** Most recent first, without duplicates. */
  events: Event[]
  artists: Set<number>
  venues: Set<number>
  cities: Set<number>
  countries: Set<number>
  first: string | null
  last: string | null
}

export type StatsById = Map<number, EventStats>

function emptyStats(): EventStats {
  return {
    count: 0, events: [], artists: new Set(), venues: new Set(), cities: new Set(), countries: new Set(),
    first: null, last: null,
  }
}

/** Groups events by the ids `idsOf` returns. An id returned twice for an event counts once. */
export function groupEvents(events: Event[], idsOf: (event: Event) => (number | null | undefined)[]): StatsById {
  const map: StatsById = new Map()
  for (const event of [...events].sort((a, b) => b.event_date.localeCompare(a.event_date))) {
    for (const id of idsOf(event)) {
      if (!id) continue
      let stats = map.get(id)
      if (!stats) map.set(id, (stats = emptyStats()))
      if (stats.events[stats.events.length - 1] === event) continue
      stats.count++
      stats.events.push(event)
      stats.last ??= event.event_date
      stats.first = event.event_date
      for (const concert of event.concerts) stats.artists.add(concert.artist_id)
      stats.venues.add(event.venue_id)
      const city = event.venue?.city
      if (city) {
        stats.cities.add(city.id)
        stats.countries.add(city.country_id)
      }
    }
  }
  return map
}

export function statsOf(map: StatsById, id: number) {
  return map.get(id) ?? emptyStats()
}

// ── Entities ─────────────────────────────────────────────────────────────────

/** Replaces the item with the same id, or appends it. */
export function upsert<T extends { id: number }>(items: T[], item: T): T[] {
  return items.some((i) => i.id === item.id)
    ? items.map((i) => (i.id === item.id ? item : i))
    : [...items, item]
}

/** Value of a SuggestInput: an existing entity, or the text typed for a new one. */
export type Suggestion<T> = T | string | null

export function isFilled(value: Suggestion<unknown>) {
  return typeof value === 'string' ? value.trim() !== '' : value !== null
}

export function nameTyped(value: Suggestion<{ name: string }>) {
  return (typeof value === 'string' ? value : value?.name ?? '').trim()
}

export async function resolveCountry(input: Suggestion<Country>): Promise<Country | null> {
  if (typeof input !== 'string') return input
  return input.trim() ? countryService.findOrCreate(input.trim()) : null
}

export async function resolveCity(input: City | string, country: Country): Promise<City> {
  return typeof input === 'string' ? cityService.findOrCreate(input.trim(), country.id) : input
}
