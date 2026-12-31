/** Where something is on the map. Both are null when it is not known. */
export interface Position {
  latitude: number | null
  longitude: number | null
}

export interface Place extends Position {
  address: string | null
}

export const NO_PLACE: Place = { address: null, latitude: null, longitude: null }

export const placeOf = (item: Position & { address?: string | null }): Place => ({
  address: item.address ?? null, latitude: item.latitude, longitude: item.longitude,
})

export const hasPosition = (p?: Position | null): p is { latitude: number; longitude: number } =>
  p != null && p.latitude !== null && p.longitude !== null
