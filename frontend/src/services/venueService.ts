import { api } from './api'
import type { Place } from '@/models/Position'
import type { Venue } from '@/models/Venue'

export const venueService = {
  getAll: () => api.get<Venue[]>('/venue/'),
  create: (name: string, city_id: number, place: Place) =>
    api.post<Venue>('/venue/', { name, city_id, ...place }),
  update: (id: number, name: string, city_id: number, place: Place) =>
    api.put<Venue>(`/venue/${id}`, { name, city_id, ...place }),
  delete: (id: number) => api.delete(`/venue/${id}`),
}
