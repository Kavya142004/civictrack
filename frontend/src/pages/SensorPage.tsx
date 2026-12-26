import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { LineChart } from '../components/charts'
import { SensorKey, type NewKey } from '../components/SensorKey'
import { SensorMeter } from '../components/SensorMeter'
import { useToast } from '../components/toast'
import { Badge, Button, Card, EmptyState, PageHeader, QueryState, Select } from '../components/ui'
import { api } from '../lib/api'
import { useUser } from '../lib/auth'
import { statusTone } from '../lib/complaints'
import { formatDateTime, label } from '../lib/format'
import { showHours, states, type SensorDetails } from '../lib/sensors'

export function SensorPage() {
  const { id } = useParams()
  const [hours, setHours] = useState('24')
  const sensor = useQuery({
    queryKey: ['sensors', id, hours],
    queryFn: () => api.get<SensorDetails>(`/sensors/${id}?hours=${hours}`),
    refetchInterval: 5000,
  })
  return (
    <QueryState query={sensor}>
      {(data) => (
        <>
          <PageHeader title={data.name} subtitle={`${data.kind_name}, ${data.address}`}>
            <Badge tone={states[data.state].tone}>{states[data.state].text}</Badge>
          </PageHeader>
          <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
            <Card
              title="Readings"
              action={
                <Select
                  label="Period"
                  hideLabel
                  value={hours}
                  onChange={(e) => setHours(e.target.value)}
                  options={[
                    { value: '1', label: 'Last hour' },
                    { value: '24', label: 'Last 24 hours' },
                    { value: '168', label: 'Last 7 days' },
                  ]}
                />
              }
            >
              <Readings sensor={data} longPeriod={hours === '168'} />
            </Card>
            <div className="space-y-6">
              <Card>
                <SensorMeter sensor={data} />
                {data.hours_until_limit !== null && (
                  <p className="mt-4 border-t border-line pt-4">
                    Reaches the limit <strong>{showHours(data.hours_until_limit)}</strong> if it
                    goes on like this.
                  </p>
                )}
              </Card>
              <Facts sensor={data} />
              <Administration sensor={data} />
            </div>
          </div>
        </>
      )}
    </QueryState>
  )
}

function Readings({ sensor, longPeriod }: { sensor: SensorDetails; longPeriod: boolean }) {
  if (sensor.readings.length < 2)
    return (
      <EmptyState title="Not enough readings">Wait for the next messages of the device.</EmptyState>
    )
  const show = (time: string) =>
    new Date(time).toLocaleString(
      'en-IN',
      longPeriod ? { weekday: 'short', hour: 'numeric' } : { hour: '2-digit', minute: '2-digit' },
    )
  return (
    <LineChart
      summary={`${sensor.kind_name}: readings and limit in ${sensor.unit}`}
      labels={sensor.readings.map((reading) => show(reading.time))}
      series={[
        {
          name: `Measured (${sensor.unit})`,
          color: 'var(--series-1)',
          values: sensor.readings.map((r) => r.value),
        },
        {
          name: 'Limit',
          color: 'var(--status-critical)',
          values: sensor.readings.map(() => sensor.limit),
        },
      ]}
    />
  )
}

function Facts({ sensor }: { sensor: SensorDetails }) {
  return (
    <Card title="Details">
      <dl className="grid grid-cols-[auto_1fr] items-center gap-x-5 gap-y-3">
        <dt className="text-muted">Device</dt>
        <dd>{sensor.is_simulated ? 'Simulated for the demo' : 'Real device'}</dd>
        <dt className="text-muted">Last message</dt>
        <dd>{formatDateTime(sensor.last_seen_at)}</dd>
        <dt className="text-muted">Battery</dt>
        <dd>{sensor.battery === null ? '-' : `${sensor.battery}%`}</dd>
        <dt className="text-muted">Borough</dt>
        <dd>{sensor.borough}</dd>
        {sensor.complaint && (
          <>
            <dt className="text-muted">Complaint</dt>
            <dd>
              <Link
                to={`/app/complaints/${sensor.complaint.id}`}
                className="font-semibold underline"
              >
                CT-{String(sensor.complaint.id).padStart(5, '0')}
              </Link>{' '}
              <Badge tone={statusTone[sensor.complaint.status]}>
                {label(sensor.complaint.status)}
              </Badge>
            </dd>
          </>
        )}
      </dl>
    </Card>
  )
}

function Administration({ sensor }: { sensor: SensorDetails }) {
  const user = useUser()
  const toast = useToast()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [key, setKey] = useState<NewKey | null>(null)
  const makeKey = useMutation({
    mutationFn: () => api.post<NewKey>(`/sensors/${sensor.id}/new-key`),
    onSuccess: (created) => setKey({ ...created, kind: sensor.kind }),
    onError: toast.error,
  })
  const remove = useMutation({
    mutationFn: () => api.delete(`/sensors/${sensor.id}`),
    onSuccess: () => {
      toast.success('Sensor removed. Its complaints stay.')
      queryClient.removeQueries({ queryKey: ['sensors'] })
      navigate('/app/sensors')
    },
    onError: toast.error,
  })
  if (user.role !== 'admin') return null
  return (
    <Card title="Administration">
      <p className="mb-4 text-sm text-muted">
        Make a new key when the device was lost or stolen. Messages with the old key are refused.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" loading={makeKey.isPending} onClick={() => makeKey.mutate()}>
          New key
        </Button>
        <Button
          variant="danger"
          loading={remove.isPending}
          onClick={() =>
            window.confirm(`Remove ${sensor.name} and its readings?`) && remove.mutate()
          }
        >
          Remove
        </Button>
      </div>
      {key && <SensorKey sensor={key} onClose={() => setKey(null)} />}
    </Card>
  )
}
