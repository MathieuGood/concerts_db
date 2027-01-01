import { api } from './api'
import type { City } from '@/models/City'
import type { Position } from '@/models/Position'

export const cityService = {
  getAll: (country_id?: number) =>
    api.get<City[]>(country_id ? `/city/?country_id=${country_id}` : '/city/'),
  /** Without the cache: what an edit must start from */
  getFresh: (id: number) => api.fresh<City>(`/city/${id}`),
  create: (name: string, country_id: number, position?: Position) =>
    api.post<City>('/city/', { name, country_id, ...position }),
  update: (id: number, name: string, country_id: number, position: Position) =>
    api.put<City>(`/city/${id}`, { name, country_id, ...position }),
  delete: (id: number) => api.delete(`/city/${id}`),
  async findOrCreate(name: string, country_id: number): Promise<City> {
    const all = await cityService.getAll(country_id)
    const found = all.find((c) => c.name.toLowerCase() === name.toLowerCase())
    return found ?? (await cityService.create(name, country_id))
  },
}
