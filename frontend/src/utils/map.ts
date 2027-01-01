import {
  AttributionControl, Map as MapLibre, NavigationControl, setWorkerUrl, type MapOptions,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

// Only imported by lazy components: MapLibre is as heavy as the rest of the app.
setWorkerUrl(workerUrl)

export type LngLat = [longitude: number, latitude: number]

/** Free tiles made from OpenStreetMap, without a key: https://openfreemap.org */
export const mapStyle = (dark: boolean) => `https://tiles.openfreemap.org/styles/${dark ? 'dark' : 'positron'}`

export function createMap(container: HTMLElement, dark: boolean, options: Partial<MapOptions> = {}, controls = true) {
  const map = new MapLibre({
    container,
    style: mapStyle(dark),
    attributionControl: false,
    dragRotate: false,
    pitchWithRotate: false,
    maxZoom: 18,
    locale: {
      'NavigationControl.ZoomIn': 'Zoomer',
      'NavigationControl.ZoomOut': 'Dézoomer',
      'AttributionControl.ToggleAttribution': 'Sources de la carte',
      'Map.Title': 'Carte',
    },
    ...options,
  })
  map.touchZoomRotate.disableRotation()
  // Place names in French; road numbers and the like do not come from `name`.
  map.on('style.load', () => {
    for (const layer of map.getStyle().layers) {
      if (layer.type === 'symbol' && JSON.stringify(layer.layout?.['text-field'] ?? '').includes('name')) {
        map.setLayoutProperty(layer.id, 'text-field', ['coalesce', ['get', 'name:fr'], ['get', 'name:latin'], ['get', 'name']])
      }
    }
  })
  if (!controls) return map
  map.addControl(new AttributionControl({ compact: true }), 'bottom-left')
  map.addControl(new NavigationControl({ showCompass: false }), 'bottom-right')
  return map
}
