import { showValue, type Sensor } from '../lib/sensors'

/** The last value as a bar. The dark line is the limit. */
export function SensorMeter({ sensor }: { sensor: Sensor }) {
  const max = sensor.kind === 'bin' ? 100 : sensor.kind === 'light' ? 60 : sensor.limit * 1.4
  const part = (value: number) => `${Math.min(100, (value / max) * 100)}%`
  const color = sensor.state === 'problem' ? 'var(--status-critical)' : 'var(--series-1)'
  return (
    <div>
      <p className="text-2xl font-bold tabular-nums">{showValue(sensor)}</p>
      <div className="relative mt-2 h-2.5 rounded bg-hover">
        <div
          className="h-2.5 rounded transition-[width] duration-700"
          style={{ width: part(sensor.last_value ?? 0), background: color }}
        />
        <span className="absolute -inset-y-1 w-0.5 bg-ink" style={{ left: part(sensor.limit) }} />
      </div>
      <p className="mt-1.5 text-sm text-muted">
        Problem {sensor.high_is_bad ? 'from' : 'at'} {sensor.limit} {sensor.unit}
        {!sensor.high_is_bad && ' or less'}
      </p>
    </div>
  )
}
