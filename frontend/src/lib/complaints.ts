import { useQuery } from '@tanstack/react-query'
import type { Tone } from '../components/ui'
import { api } from './api'

export type Category = {
  key: string
  name: string
  severity: number
  sla_hours: number
  department: { id: number; name: string }
}

export type ComplaintRow = {
  id: number
  title: string
  category: { key: string; name: string }
  status: string
  priority: string
  priority_score: number
  address: string
  borough: string
  supporters: number
  created_at: string
  due_at: string
  resolved_at: string | null
  assignee: { id: string; full_name: string } | null
}

export type Complaint = ComplaintRow & {
  description: string
  latitude: number
  longitude: number
  department: string
  solved_in_7_days_probability: number | null
  rating: number | null
  updates: {
    id: number
    status: string | null
    message: string
    created_at: string
    author: { full_name: string } | null
  }[]
  reporter_name: string | null
  sensor: { id: number; name: string } | null
  has_photo: boolean
  is_mine: boolean
  can_manage: boolean
  supported_by_me: boolean
  next_statuses: string[]
}

export const statusTone: Record<string, Tone> = {
  submitted: 'warning',
  in_progress: 'accent',
  resolved: 'success',
  closed: 'neutral',
  rejected: 'neutral',
}
export const priorityTone: Record<string, Tone> = {
  critical: 'danger',
  high: 'serious',
  medium: 'warning',
  low: 'neutral',
}
export const priorityColor: Record<string, string> = {
  critical: 'var(--status-critical)',
  high: 'var(--status-high)',
  medium: 'var(--status-medium)',
  low: 'var(--status-low)',
}
export const boroughs = ['Bronx', 'Brooklyn', 'Manhattan', 'Queens', 'Staten Island']

export const reference = (id: number) => `CT-${String(id).padStart(5, '0')}`

export function isOverdue(complaint: ComplaintRow) {
  const open = complaint.status === 'submitted' || complaint.status === 'in_progress'
  return open && new Date(complaint.due_at) < new Date()
}

export function useCategories() {
  return useQuery({
    queryKey: ['categories'],
    queryFn: () => api.get<Category[]>('/categories'),
    staleTime: 300_000,
  })
}
