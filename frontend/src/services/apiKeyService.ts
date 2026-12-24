import { api } from './api'

export type ApiKeyScope = 'read' | 'write' | 'delete'

export interface ApiKey {
  id: number
  name: string
  scope: ApiKeyScope
  created_at: string
  last_used_at: string | null
}

export const getApiKeys = () => api.get<ApiKey[]>('/auth/keys')

/** The answer is the only time the key itself is sent. */
export const createApiKey = (name: string, scope: ApiKeyScope) =>
  api.post<ApiKey & { key: string }>('/auth/keys', { name, scope })

export const deleteApiKey = (id: number) => api.delete(`/auth/keys/${id}`)
