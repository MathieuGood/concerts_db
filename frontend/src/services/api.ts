import { getToken, removeSession } from './session'

const BASE_URL = '/api'
const CACHE_TTL = 5 * 60 * 1000

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

// ── GET cache ─────────────────────────────────────────────────────────────────
// Promises are stored when the request starts, so parallel GETs share one call.
// A GET started before a mutation cannot come back into the cache afterwards:
// clearing drops its promise and nothing puts it back.
const cache = new Map<string, { at: number; promise: Promise<unknown> }>()

export function clearCache() {
  cache.clear()
}

function cachedGet<T>(path: string): Promise<T> {
  const hit = cache.get(path)
  if (hit && Date.now() - hit.at < CACHE_TTL) return hit.promise as Promise<T>

  const promise = request<T>(path)
  const entry = { at: Date.now(), promise }
  cache.set(path, entry)
  promise.catch(() => {
    if (cache.get(path) === entry) cache.delete(path)
  })
  return promise
}

// ── HTTP ──────────────────────────────────────────────────────────────────────
interface Envelope {
  success?: boolean
  data?: unknown
  message?: string
  detail?: string | { msg: string }[]
}

async function readJson(response: Response): Promise<Envelope | null> {
  try {
    return (await response.json()) as Envelope
  } catch {
    return null
  }
}

function errorMessage(status: number, body: Envelope | null): string {
  if (body?.message) return body.message
  if (typeof body?.detail === 'string') return body.detail
  if (Array.isArray(body?.detail)) return `Données invalides : ${body.detail.map((d) => d.msg).join(', ')}`
  if (status >= 502 && status <= 504) return 'Le serveur est momentanément indisponible. Réessayez dans un instant.'
  return `Le serveur a renvoyé une réponse inattendue (${status}).`
}

/** Sends a request with the session token; throws an ApiError on any failure. */
async function send(path: string, options: RequestInit = {}): Promise<Response> {
  const token = getToken()
  const headers: Record<string, string> = {}
  if (token) headers['Authorization'] = `Bearer ${token}`
  // FormData: the browser sets the multipart boundary itself
  if (typeof options.body === 'string') headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, { ...options, headers })
  } catch {
    throw new ApiError('Connexion impossible. Vérifiez votre réseau.', 0)
  }

  if (response.status === 401 && path !== '/auth/login') {
    removeSession()
    clearCache()
    const { pathname, search } = window.location
    if (pathname !== '/login') {
      window.location.assign(`/login?expired=1&redirect=${encodeURIComponent(pathname + search)}`)
    }
    throw new ApiError('Votre session a expiré. Reconnectez-vous.', 401)
  }
  if (!response.ok) throw new ApiError(errorMessage(response.status, await readJson(response)), response.status)
  return response
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await send(path, options)
  const body = await readJson(response)
  if (!body?.success) throw new ApiError(errorMessage(response.status, body), response.status)
  return body.data as T
}

async function mutate<T>(path: string, options: RequestInit): Promise<T> {
  try {
    return await request<T>(path, options)
  } finally {
    // Also after a failure: the server may have applied the change before the connection dropped.
    clearCache()
  }
}

export const api = {
  get: <T>(path: string) => cachedGet<T>(path),
  /** GET that skips the cache */
  fresh: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body: unknown, signal?: AbortSignal) =>
    mutate<T>(path, { method: 'POST', body: JSON.stringify(body), signal }),
  put: <T>(path: string, body: unknown) => mutate<T>(path, { method: 'PUT', body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) => mutate<T>(path, { method: 'PATCH', body: JSON.stringify(body) }),
  /** Raw content. Leaves the cache alone: a chunk of a file changes nothing that is shown. */
  putBytes: <T>(path: string, body: Blob, signal: AbortSignal) => request<T>(path, { method: 'PUT', body, signal }),
  delete: (path: string) => mutate<unknown>(path, { method: 'DELETE' }),
  upload: <T>(path: string, body: FormData) => mutate<T>(path, { method: 'POST', body }),
  download: async (path: string): Promise<Blob> => (await send(path)).blob(),
}
