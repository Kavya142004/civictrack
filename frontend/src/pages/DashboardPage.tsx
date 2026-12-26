import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { BarList, LineChart, StackedBar } from '../components/charts'
import {
  Badge,
  buttonClass,
  Card,
  EmptyState,
  PageHeader,
  QueryState,
  Select,
  Stat,
} from '../components/ui'
import { api, type Page } from '../lib/api'
import { useUser } from '../lib/auth'
import {
  priorityColor,
  priorityTone,
  reference,
  statusTone,
  type ComplaintRow,
} from '../lib/complaints'
import { formatDate, formatNumber, label } from '../lib/format'

type Stats = {
  total: number
  open: number
  overdue: number
  resolved: number
  on_time_rate: number | null
  median_hours: number | null
  average_rating: number | null
  by_priority: Record<string, number>
  by_borough: Record<string, number>
  by_category: { name: string; total: number; open: number; median_hours: number | null }[]
  per_day: { date: string; created: number; resolved: number }[]
}

function duration(hours: number | null) {
  if (hours === null) return '-'
  return hours < 48 ? `${hours.toFixed(1)} h` : `${(hours / 24).toFixed(1)} days`
}

export function DashboardPage() {
  const user = useUser()
  const [days, setDays] = useState('30')
  const stats = useQuery({
    queryKey: ['stats', days],
    queryFn: () => api.get<Stats>(`/stats?days=${days}`),
  })
  return (
    <>
      <PageHeader
        title={`Hello, ${user.full_name.split(' ')[0]}`}
        subtitle={user.role === 'officer' ? 'Numbers for your department.' : 'Numbers for the whole city.'}
      >
        <Select
          label="Period"
          hideLabel
          value={days}
          onChange={(e) => setDays(e.target.value)}
          options={[
            { value: '7', label: 'Last 7 days' },
            { value: '30', label: 'Last 30 days' },
            { value: '90', label: 'Last 90 days' },
          ]}
        />
        <Link to="/app/report" className={buttonClass()}>
          Report a problem
        </Link>
      </PageHeader>
      <QueryState query={stats}>{(data) => <Charts stats={data} />}</QueryState>
      <div className="mt-6">
        <WorkList />
      </div>
    </>
  )
}

function Charts({ stats }: { stats: Stats }) {
  const ranked = Object.entries(stats.by_borough).sort((a, b) => b[1] - a[1])
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Complaints" value={formatNumber(stats.total)} note={`${stats.open} still open`} />
        <Stat label="Past the deadline" value={formatNumber(stats.overdue)} note="Open and overdue" />
        <Stat label="Typical time to solve" value={duration(stats.median_hours)} note="Median" />
        <Stat
          label="Solved on time"
          value={stats.on_time_rate === null ? '-' : `${Math.round(stats.on_time_rate * 100)}%`}
          note={`${formatNumber(stats.resolved)} solved`}
        />
      </div>
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Reported and solved per day" className="lg:col-span-2">
          <LineChart
            summary="Complaints reported and solved per day"
            labels={stats.per_day.map((d) =>
              new Date(d.date).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }),
            )}
            series={[
              { name: 'Reported', color: 'var(--series-1)', values: stats.per_day.map((d) => d.created) },
              { name: 'Solved', color: 'var(--series-2)', values: stats.per_day.map((d) => d.resolved) },
            ]}
          />
        </Card>
        <Card title="Priority">
          <StackedBar
            parts={['critical', 'high', 'medium', 'low'].map((key) => ({
              label: label(key),
              value: stats.by_priority[key] ?? 0,
              color: priorityColor[key],
            }))}
          />
          <h3 className="mb-3 mt-6 font-bold">Boroughs</h3>
          <BarList data={ranked.map(([name, value]) => ({ label: name, value }))} />
        </Card>
      </div>
      <Card title="Categories">
        {stats.by_category.length === 0 ? (
          <EmptyState title="No complaints in this period" />
        ) : (
          <div className="-m-5 overflow-x-auto">
            <table className="w-full text-left">
              <thead className="border-b border-line text-sm text-muted">
                <tr>
                  <th className="px-5 py-2.5 font-semibold">Category</th>
                  <th className="px-5 py-2.5 text-right font-semibold">Complaints</th>
                  <th className="px-5 py-2.5 text-right font-semibold">Open</th>
                  <th className="px-5 py-2.5 text-right font-semibold">Median time to solve</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {stats.by_category.map((row) => (
                  <tr key={row.name} className="border-b border-line last:border-0">
                    <td className="px-5 py-2.5">{row.name}</td>
                    <td className="px-5 py-2.5 text-right">{row.total}</td>
                    <td className="px-5 py-2.5 text-right">{row.open}</td>
                    <td className="px-5 py-2.5 text-right">{duration(row.median_hours)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}

/** Officers see the most urgent work, citizens see their own reports. */
function WorkList() {
  const user = useUser()
  const isOfficer = user.role === 'officer'
  const params = isOfficer
    ? '?department=true&status=submitted&sort=priority&page_size=5'
    : '?mine=true&page_size=5'
  const list = useQuery({
    queryKey: ['complaints', params],
    queryFn: () => api.get<Page<ComplaintRow>>(`/complaints${params}`),
  })
  return (
    <Card title={isOfficer ? 'Most urgent new complaints' : 'My reports'}>
      <QueryState query={list}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title={isOfficer ? 'No new complaints' : 'You have not reported anything yet'} />
          ) : (
            <ul className="-my-5 divide-y divide-line">
              {data.items.map((item) => (
                <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <Link to={`/app/complaints/${item.id}`} className="min-w-0 hover:underline">
                    <span className="block font-semibold">{item.title}</span>
                    <span className="block text-sm text-muted">
                      {reference(item.id)}, {item.address}, {formatDate(item.created_at)}
                    </span>
                  </Link>
                  <span className="flex gap-2">
                    <Badge tone={priorityTone[item.priority]}>{label(item.priority)}</Badge>
                    <Badge tone={statusTone[item.status]}>{label(item.status)}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          )
        }
      </QueryState>
    </Card>
  )
}
