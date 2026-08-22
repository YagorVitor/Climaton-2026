import mapboxgl from 'mapbox-gl'
import { useEffect } from 'react'

export default function UserMarker({ map, coordinates }) {
  useEffect(() => {
    if (!map || !coordinates) return undefined
    const element = document.createElement('div')
    element.className = 'user-location-marker'
    element.setAttribute('aria-label', 'Sua localização aproximada')
    const marker = new mapboxgl.Marker({ element })
      .setLngLat([coordinates.longitude, coordinates.latitude])
      .setPopup(new mapboxgl.Popup({ offset: 18 }).setText('Sua localização aproximada'))
      .addTo(map)
    return () => marker.remove()
  }, [coordinates, map])
  return null
}
