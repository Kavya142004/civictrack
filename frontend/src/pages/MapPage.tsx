import { keepPreviousData, useQuery } from '@tanstack/react-query'
import L from 'leaflet'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CityMap } from '../components/CityMap'
import { Card, EmptyState, ErrorState, PageHeader, Select } from '../components/ui'
import { api, query } from '../lib/api'
import { useCategories } from '../lib/complaints'
import { label } from '../lib/format'
import type { Sensor } from '../lib/sensors'

type MapData = {
  points: {
    id: number
    title: string
    category: string
    status: string
    priority: string
    latitude: number
    longitude: number
  }[]
  hotspots: { latitude: number; longitude: number; count: number; main_category: string }[]
}

// Canvas drawing needs real color values, so CSS variables cannot be used here.
const colors: Record<string, string> = {
  critical: '#c22f31',
  high: '#e8702a',
  medium: '#e0a100',
  low: '#8a97a6',
}

export default function MapPage() {
  const navigate = useNavigate()
  const categories = useCategories()
  const [map, setMap] = useState<L.Map | null>(null)
  const [category, setCategory] = useState('')
  const [days, setDays] = useState('14')
  const data = useQuery({
    queryKey: ['map', category, days],
    queryFn: () => api.get<MapData>(`/map${query({ category, days })}`),
    placeholderData: keepPreviousData,
  })
  const sensors = useQuery({ queryKey: ['sensors'], queryFn: () => api.get<Sensor[]>('/sensors') })

  useEffect(() => {
    if (!map || !data.data) return
    const layer = L.layerGroup().addTo(map)
    for (const spot of data.data.hotspots) {
      L.circle([spot.latitude, spot.longitude], {
        radius: 350,
        color: '#c22f31',
        weight: 2,
        fillOpacity: 0.12,
        interactive: false,
      }).addTo(layer)
    }
    for (const point of data.data.points) {
      // Build the popup from elements, never from an HTML string: titles come from users.
      const popup = document.createElement('div')
      const link = document.createElement('a')
      link.href = `/app/complaints/${point.id}`
      link.textContent = point.title
      const text = document.createElement('p')
      text.textContent = `${point.category}, ${label(point.status).toLowerCase()}`
      popup.append(link, text)
      L.circleMarker([point.latitude, point.longitude], {
        radius: 5,
        color: '#ffffff',
        weight: 1,
        fillColor: colors[point.priority],
        fillOpacity: 0.9,
      })
        .bindPopup(popup)
        .addTo(layer)
    }
    return () => {
      layer.remove()
    }
  }, [map, data.data])

  // Sensors are squares, so they look different from complaints
  useEffect(() => {
    if (!map || !sensors.data) return
    const layer = L.layerGroup().addTo(map)
    for (const sensor of sensors.data) {
      const icon = L.divIcon({
        className: `rounded-sm border-2 border-white shadow ${sensor.state === 'problem' ? 'bg-danger' : 'bg-accent'}`,
        iconSize: [16, 16],
      })
      L.marker([sensor.latitude, sensor.longitude], { icon, title: sensor.name })
        .on('click', () => navigate(`/app/sensors/${sensor.id}`))
        .addTo(layer)
    }
    return () => {
      layer.remove()
    }
  }, [map, sensors.data, navigate])

  return (
    <>
      <PageHeader
        title="Map"
        subtitle="Each dot is a complaint. Red circles are hotspots: at least 6 complaints close together."
      >
        <Select
          label="Category"
          hideLabel
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          options={[
            { value: '', label: 'All categories' },
            ...(categories.data ?? []).map((c) => ({ value: c.key, label: c.name })),
          ]}
        />
        <Select
          label="Period"
          hideLabel
          value={days}
          onChange={(e) => setDays(e.target.value)}
          options={['7', '14', '30', '90'].map((d) => ({ value: d, label: `Last ${d} days` }))}
        />
      </PageHeader>
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="overflow-hidden rounded-card border border-line">
          <CityMap className="h-[70vh] min-h-96" onReady={setMap} />
          <ul className="flex flex-wrap gap-5 bg-surface px-4 py-3 text-sm">
            {Object.entries(colors).map(([name, color]) => (
              <li key={name} className="flex items-center gap-2">
                <span className="size-3 rounded-full" style={{ background: color }} /> {label(name)}
              </li>
            ))}
            <li className="flex items-center gap-2">
              <span className="size-3 rounded-sm bg-accent" /> City sensor
            </li>
          </ul>
        </div>
        <Card title="Hotspots">
          {data.error ? (
            <ErrorState error={data.error} onRetry={() => data.refetch()} />
          ) : data.data?.hotspots.length === 0 ? (
            <EmptyState title="No hotspots">Try a longer period or another category.</EmptyState>
          ) : (
            <ol className="-m-2">
              {data.data?.hotspots.map((spot) => (
                <li key={`${spot.latitude},${spot.longitude}`}>
                  <button
                    type="button"
                    onClick={() => map?.setView([spot.latitude, spot.longitude], 16)}
                    className="w-full cursor-pointer rounded-control px-2 py-2.5 text-left hover:bg-hover"
                  >
                    <span className="font-semibold">{spot.count} complaints</span>
                    <span className="block text-sm text-muted">
                      Mostly {spot.main_category.toLowerCase()}
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </>
  )
}
