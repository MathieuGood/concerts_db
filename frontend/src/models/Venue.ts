import type { City } from './City'
import type { Place } from './Position'

export interface Venue extends Place {
  id: number
  name: string
  city_id: number
  city?: City
}
