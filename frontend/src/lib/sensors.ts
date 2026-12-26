import type { Tone } from '../components/ui'

export type Sensor = {
  id: number
  name: string
  kind: 'bin' | 'drain' | 'light' | 'air'
  address: string
  borough: string
  latitude: number
  longitude: number
  is_simulated: boolean
  last_value: number | null
  battery: number | null
  last_seen_at: string | null
  kind_name: string
  unit: string
  limit: number
  high_is_bad: boolean
  state: 'waiting' | 'offline' | 'problem' | 'ok'
}

export type SensorDetails = Sensor & {
  readings: { time: string; value: number }[]
  hours_until_limit: number | null
  complaint: { id: number; title: string; status: string } | null
}

export const states: Record<Sensor['state'], { text: string; tone: Tone }> = {
  ok: { text: 'Normal', tone: 'success' },
  problem: { text: 'Problem', tone: 'danger' },
  offline: { text: 'Offline', tone: 'warning' },
  waiting: { text: 'No message yet', tone: 'neutral' },
}

export const kinds = [
  { value: 'bin', label: 'Garbage bin (how full)' },
  { value: 'drain', label: 'Drain (water level)' },
  { value: 'light', label: 'Street light (power)' },
  { value: 'air', label: 'Air quality (PM2.5)' },
]

export const showValue = (sensor: Sensor, value = sensor.last_value) =>
  value === null ? 'No value' : `${value.toLocaleString('en-IN')} ${sensor.unit}`

/** "3.5" -> "in about 4 hours" */
export function showHours(hours: number) {
  if (hours < 1) return 'in less than an hour'
  if (hours < 36) return `in about ${Math.round(hours)} hours`
  return `in about ${Math.round(hours / 24)} days`
}
