<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Marker } from 'maplibre-gl'
import { useTheme } from '@/composables/useTheme'
import { createMap, mapStyle, type LngLat } from '@/utils/map'

/** Still picture of a place. */
const props = defineProps<{ position: { latitude: number; longitude: number }; zoom: number }>()

const { isDark } = useTheme()
const container = ref<HTMLElement | null>(null)
let map: ReturnType<typeof createMap> | undefined

onMounted(() => {
  const center: LngLat = [props.position.longitude, props.position.latitude]
  map = createMap(container.value!, isDark.value, { center, zoom: props.zoom, interactive: false }, false)
  new Marker({ color: isDark.value ? '#ff79c6' : '#d4308e', scale: 0.8 }).setLngLat(center).addTo(map)
})
watch(isDark, (dark) => map?.setStyle(mapStyle(dark), { diff: false }))
onBeforeUnmount(() => map?.remove())
</script>

<template>
  <div class="relative">
    <div ref="container" class="absolute! inset-0" aria-hidden="true" />
    <span class="absolute right-0 bottom-0 rounded-tl bg-white/80 px-1 text-[10px] text-gray-600 dark:bg-gray-900/80 dark:text-gray-300">
      © OpenMapTiles © OpenStreetMap
    </span>
  </div>
</template>
