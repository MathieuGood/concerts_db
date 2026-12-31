import type { Country } from './Country'
import type { Position } from './Position'

export interface City extends Position {
  id: number
  name: string
  country_id: number
  country: Country
}
