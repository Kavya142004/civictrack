import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import L from 'leaflet'
import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { CityMap } from '../components/CityMap'
import { SensorKey, type NewKey } from '../components/SensorKey'
import { SensorMeter } from '../components/SensorMeter'
import {
  Badge,
  Button,
  EmptyState,
  FormError,
  Input,
  Modal,
  PageHeader,
  QueryState,
  Select,
} from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useUser } from '../lib/auth'
import { timeAgo } from '../lib/format'
import { kinds, states, type Sensor } from '../lib/sensors'

export default function SensorsPage() {
  const user = useUser()
  const [adding, setAdding] = useState(false)
  const [newKey, setNewKey] = useState<NewKey | null>(null)
  const sensors = useQuery({
    queryKey: ['sensors'],
    queryFn: () => api.get<Sensor[]>('/sensors'),
    refetchInterval: 5000,
  })
  return (
    <>
      <PageHeader
        title="City sensors"
        subtitle="Devices in bins, drains, street lights and at busy roads. Three bad values in a row open a complaint."
      >
        {user.role === 'admin' && <Button onClick={() => setAdding(true)}>Add a sensor</Button>}
      </PageHeader>
      <QueryState query={sensors}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState title="No sensors yet">An admin can add the first one.</EmptyState>
          ) : (
            <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {list.map((sensor) => (
                <SensorCard key={sensor.id} sensor={sensor} />
              ))}
            </ul>
          )
        }
      </QueryState>
      {adding && (
        <AddSensor
          onClose={() => setAdding(false)}
          onAdded={(key) => {
            setAdding(false)
            setNewKey(key)
          }}
        />
      )}
      {newKey && <SensorKey sensor={newKey} onClose={() => setNewKey(null)} />}
    </>
  )
}

function SensorCard({ sensor }: { sensor: Sensor }) {
  const { text, tone } = states[sensor.state]
  return (
    <li className="relative min-w-0 rounded-card border border-line bg-surface p-5 hover:border-line-strong">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-bold">
            <Link to={`/app/sensors/${sensor.id}`} className="after:absolute after:inset-0">
              {sensor.name}
            </Link>
          </h2>
          <p className="truncate text-sm text-muted">{sensor.address}</p>
        </div>
        <Badge tone={tone}>{text}</Badge>
      </div>
      <SensorMeter sensor={sensor} />
      <p className="mt-3 text-sm text-muted">
        {sensor.last_seen_at ? `Last message ${timeAgo(sensor.last_seen_at)}` : 'No message yet'}
        {sensor.is_simulated && ', simulated device'}
      </p>
    </li>
  )
}

function AddSensor({ onClose, onAdded }: { onClose: () => void; onAdded: (key: NewKey) => void }) {
  const queryClient = useQueryClient()
  const map = useRef<L.Map | null>(null)
  const pin = useRef<L.CircleMarker | null>(null)
  const [name, setName] = useState('')
  const [kind, setKind] = useState('bin')
  const [address, setAddress] = useState('')
  const [position, setPosition] = useState<{ latitude: number; longitude: number } | null>(null)
  const save = useMutation({
    mutationFn: () => api.post<NewKey>('/sensors', { name, kind, address, ...position }),
    onSuccess: (key) => {
      queryClient.invalidateQueries({ queryKey: ['sensors'] })
      onAdded({ ...key, kind })
    },
  })
  const error = save.error as ApiError | null

  function prepareMap(ready: L.Map) {
    map.current = ready
    ready.on('click', ({ latlng }) => {
      pin.current?.remove()
      const style = { radius: 8, color: '#fff', weight: 3, fillColor: '#00694b', fillOpacity: 1 }
      pin.current = L.circleMarker(latlng, style).addTo(ready)
      setPosition({ latitude: latlng.lat, longitude: latlng.lng })
    })
  }

  return (
    <Modal title="Add a sensor" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          save.mutate()
        }}
      >
        <FormError>{error?.message}</FormError>
        <Input
          label="Name"
          required
          minLength={3}
          maxLength={60}
          value={name}
          onChange={(e) => setName(e.target.value)}
          error={error?.fields.name}
        />
        <Select
          label="What does it measure?"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
          options={kinds}
        />
        <Input
          label="Address"
          required
          minLength={3}
          maxLength={200}
          value={address}
          onChange={(e) => setAddress(e.target.value)}
          error={error?.fields.address}
        />
        <div>
          <p className="mb-1.5 text-sm font-semibold">Click on the map to mark the place</p>
          <CityMap className="h-56 rounded-control border border-line" onReady={prepareMap} />
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={save.isPending} disabled={!position}>
            Add sensor
          </Button>
        </div>
      </form>
    </Modal>
  )
}
