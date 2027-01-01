import { api, ApiError } from './api'
import type { Media, MediaKind } from '@/models/Media'

/** Below the 1 MB limit of a default nginx; small enough to lose little when a phone loses its network. */
const CHUNK = 900 * 1024
const RETRY_DELAYS = [1, 2, 5, 10, 20, 30]

/** Ends early when the user cancels. */
const wait = (seconds: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    setTimeout(resolve, seconds * 1000)
    signal.addEventListener('abort', () => resolve(), { once: true })
  })

/** Uploads cut for too long, by file: trying again goes on where they stopped. */
const unfinished = new WeakMap<File, { eventId: number; kind: MediaKind; id: number }>()

/** Whether trying again can help: no network, or a server that is restarting. */
const isTemporary = (e: unknown) => e instanceof ApiError && (e.status === 0 || (e.status >= 502 && e.status <= 504))

async function retry<T>(action: () => Promise<T>, signal: AbortSignal): Promise<T> {
  for (const delay of RETRY_DELAYS) {
    signal.throwIfAborted()
    try {
      return await action()
    } catch (e) {
      if (!isTemporary(e)) throw e
      await wait(delay, signal)
    }
  }
  signal.throwIfAborted()
  return action()
}

type Upload = Media & { received: number | null }

/** The upload to go on with, or a new one. */
async function begin(eventId: number, file: File, kind: MediaKind, signal: AbortSignal): Promise<{ id: number; offset: number }> {
  const previous = unfinished.get(file)
  unfinished.delete(file)
  if (previous?.eventId === eventId && previous.kind === kind) {
    try {
      const { id, received } = await api.fresh<Upload>(`/media/${previous.id}`)
      return { id, offset: received ?? file.size }
    } catch (e) {
      if (!(e instanceof ApiError) || e.status !== 404) {
        unfinished.set(file, previous)
        throw e
      }
    }
  }
  const { id } = await api.post<Media>(`/event/${eventId}/media`, { filename: file.name, size: file.size, kind }, signal)
  return { id, offset: 0 }
}

export const mediaService = {
  /** Without the cache: used to follow the files being processed. */
  list: (eventId: number) => api.fresh<Media[]>(`/event/${eventId}/media`),

  /** Sends the file as it is, in chunks, resuming after a cut. `onProgress` goes from 0 to 1. */
  async add(eventId: number, file: File, kind: MediaKind, onProgress: (done: number) => void, signal: AbortSignal): Promise<Media> {
    const upload = await begin(eventId, file, kind, signal)
    const { id } = upload
    try {
      let { offset } = upload
      while (offset < file.size) {
        signal.throwIfAborted()
        onProgress(offset / file.size)
        const chunk = file.slice(offset, offset + CHUNK, 'application/octet-stream')
        offset = await retry(async () => {
          try {
            return await api.putBytes<number>(`/media/${id}/content?offset=${offset}`, chunk, signal)
          } catch (e) {
            // The chunk may have arrived even though its answer did not: ask where we are.
            if (!(e instanceof ApiError) || (e.status !== 409 && !isTemporary(e))) throw e
            const received = (await api.fresh<Upload>(`/media/${id}`)).received
            if (received === null || received === offset) throw e
            return received
          }
        }, signal)
      }
      signal.throwIfAborted()
      onProgress(1)
      return await retry(() => api.post<Media>(`/media/${id}/complete`, {}, signal), signal)
    } catch (e) {
      if (!signal.aborted && isTemporary(e)) unfinished.set(file, { eventId, kind, id })
      // Best effort: the server removes abandoned uploads anyway.
      else api.delete(`/media/${id}`).catch(() => {})
      throw e
    }
  },

  update: (id: number, change: Partial<Pick<Media, 'kind' | 'caption' | 'is_private'>>) =>
    api.patch<Media>(`/media/${id}`, change),
  delete: (id: number) => api.delete(`/media/${id}`),
}
