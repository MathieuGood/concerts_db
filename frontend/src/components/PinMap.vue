<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Marker, type Map as MapLibre } from 'maplibre-gl'
import { useTheme } from '@/composables/useTheme'
import { createMap, type LngLat } from '@/utils/map'

const props = defineProps<{ position: { latitude: number; longitude: number } | null }>()
const emit = defineEmits<{ move: [latitude: number, longitude: number] }>()

const { isDark } = useTheme()
const container = ref<HTMLElement | null>(null)
let map: MapLibre | undefined
const marker = new Marker({ draggable: true, color: '#d4308e' })

const round = (n: number) => Math.round(n * 1e6) / 1e6
const point = (): LngLat | null => props.position && [props.position.longitude, props.position.latitude]

onMounted(() => {
  const at = point()
  map = createMap(container.value!, isDark.value, { center: at ?? [7.75, 48.58], zoom: at ? 15 : 5, cooperativeGestures: false })
  if (at) marker.setLngLat(at).addTo(map)
  map.on('click', ({ lngLat }) => emit('move', round(lngLat.lat), round(lngLat.lng)))
  marker.on('dragend', () => {
    const { lat, lng } = marker.getLngLat()
    emit('move', round(lat), round(lng))
  })
})
watch(() => props.position, () => {
  const at = point()
  if (!at) return marker.remove()
  marker.setLngLat(at).addTo(map!)
  if (!map!.getBounds().contains(at)) map!.jumpTo({ center: at, zoom: 15 })
})
onBeforeUnmount(() => map?.remove())
</script>

<template>
  <div ref="container" class="h-52 overflow-hidden rounded-lg" />
</template>
