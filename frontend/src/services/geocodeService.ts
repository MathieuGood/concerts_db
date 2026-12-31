import { api } from './api'

export interface GeocodeResult {
  label: string
  address: string
  latitude: number
  longitude: number
}

export const geocodeService = {
  search: (q: string) => api.get<GeocodeResult[]>(`/geocode?q=${encodeURIComponent(q)}`),
}
