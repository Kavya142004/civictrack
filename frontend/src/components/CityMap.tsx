import L from 'leaflet'
import { useEffect, useRef } from 'react'

const CITY_CENTER: L.LatLngTuple = [40.7128, -73.95]

/** Creates a Leaflet map and gives it to `onReady` once. */
export function CityMap({
  className,
  center = CITY_CENTER,
  zoom = 11,
  onReady,
}: {
  className: string
  center?: L.LatLngTuple
  zoom?: number
  onReady: (map: L.Map) => void
}) {
  const element = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const map = L.map(element.current!, { preferCanvas: true }).setView(center, zoom)
    let removed = false
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map)
    // The borough borders are our own file, so the city is visible even without tiles.
    fetch('/boroughs.json')
      .then((response) => response.json())
      .then((data) => {
        if (removed) return
        L.geoJSON(data, {
          interactive: false,
          style: { color: '#00694b', weight: 1.5, fillOpacity: 0.05 },
        }).addTo(map)
      })
      .catch(() => undefined)
    onReady(map)
    return () => {
      removed = true
      map.remove()
    }
    // The map is created one time. Later changes go through the map object itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return <div ref={element} className={className} />
}
