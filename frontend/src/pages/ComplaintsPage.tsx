import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Download } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { DataTable, SearchBox } from '../components/DataTable'
import { useToast } from '../components/toast'
import {
  Badge,
  Button,
  buttonClass,
  Card,
  Checkbox,
  EmptyState,
  PageHeader,
  Select,
} from '../components/ui'
import { api, downloadFile, query, type Page } from '../lib/api'
import { useUser } from '../lib/auth'
import {
  boroughs,
  isOverdue,
  priorityTone,
  reference,
  statusTone,
  useCategories,
  type ComplaintRow,
} from '../lib/complaints'
import { formatDate, label } from '../lib/format'
import { useFilters } from '../lib/hooks'

const toOptions = (all: string, values: string[]) => [
  { value: '', label: all },
  ...values.map((value) => ({ value, label: label(value) })),
]

export function ComplaintsPage() {
  const user = useUser()
  const navigate = useNavigate()
  const toast = useToast()
  const categories = useCategories()
  const { get, setFilter } = useFilters()
  const filters = {
    q: get('q'),
    status: get('status'),
    category: get('category'),
    borough: get('borough'),
    priority: get('priority'),
    mine: get('mine'),
    department: get('department'),
    overdue: get('overdue'),
  }
  const params = query({ ...filters, sort: get('sort'), page: get('page') })
  const complaints = useQuery({
    queryKey: ['complaints', params],
    queryFn: () => api.get<Page<ComplaintRow>>(`/complaints${params}`),
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <PageHeader title="Complaints">
        {user.role !== 'citizen' && (
          <Button
            variant="secondary"
            onClick={() =>
              downloadFile(`/complaints/export.csv${query(filters)}`, 'complaints.csv').catch(
                toast.error,
              )
            }
          >
            <Download className="size-4" /> Export CSV
          </Button>
        )}
        <Link to="/app/report" className={buttonClass()}>
          Report a problem
        </Link>
      </PageHeader>
      <Card>
        <div className="mb-4 space-y-3">
          <div className="flex flex-wrap gap-3">
            <SearchBox
              value={filters.q}
              onChange={(value) => setFilter('q', value)}
              placeholder="Search title, address or CT number"
            />
            <Select
              label="Sort by"
              hideLabel
              value={get('sort')}
              onChange={(e) => setFilter('sort', e.target.value)}
              options={[
                { value: '', label: 'Newest first' },
                { value: 'priority', label: 'Highest priority first' },
                { value: 'deadline', label: 'Earliest deadline first' },
              ]}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Select
              label="Status"
              hideLabel
              value={filters.status}
              onChange={(e) => setFilter('status', e.target.value)}
              options={toOptions('All statuses', Object.keys(statusTone))}
            />
            <Select
              label="Priority"
              hideLabel
              value={filters.priority}
              onChange={(e) => setFilter('priority', e.target.value)}
              options={toOptions('All priorities', Object.keys(priorityTone))}
            />
            <Select
              label="Category"
              hideLabel
              value={filters.category}
              onChange={(e) => setFilter('category', e.target.value)}
              options={[
                { value: '', label: 'All categories' },
                ...(categories.data ?? []).map((c) => ({ value: c.key, label: c.name })),
              ]}
            />
            <Select
              label="Borough"
              hideLabel
              value={filters.borough}
              onChange={(e) => setFilter('borough', e.target.value)}
              options={toOptions('All boroughs', boroughs)}
            />
          </div>
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            <Checkbox
              label="Reported by me"
              checked={filters.mine === 'true'}
              onChange={(e) => setFilter('mine', e.target.checked ? 'true' : '')}
            />
            {user.role === 'officer' && (
              <Checkbox
                label="My department"
                checked={filters.department === 'true'}
                onChange={(e) => setFilter('department', e.target.checked ? 'true' : '')}
              />
            )}
            <Checkbox
              label="Overdue"
              checked={filters.overdue === 'true'}
              onChange={(e) => setFilter('overdue', e.target.checked ? 'true' : '')}
            />
          </div>
        </div>
        <div className="-mx-5 -mb-5 border-t border-line">
          <DataTable
            query={complaints}
            rowKey={(row) => row.id}
            onRowClick={(row) => navigate(`/app/complaints/${row.id}`)}
            onPage={(page) => setFilter('page', String(page))}
            empty={
              <EmptyState title="No complaints match">
                Remove a filter, or report a new problem.
              </EmptyState>
            }
            columns={[
              {
                header: 'Complaint',
                className: 'min-w-64',
                cell: (row) => (
                  <>
                    <Link
                      to={`/app/complaints/${row.id}`}
                      onClick={(e) => e.stopPropagation()}
                      className="font-semibold hover:underline"
                    >
                      {row.title}
                    </Link>
                    <p className="text-sm text-muted">
                      {reference(row.id)}, {row.address}
                    </p>
                  </>
                ),
              },
              { header: 'Category', cell: (row) => row.category.name },
              {
                header: 'Priority',
                cell: (row) => <Badge tone={priorityTone[row.priority]}>{label(row.priority)}</Badge>,
              },
              {
                header: 'Status',
                cell: (row) => <Badge tone={statusTone[row.status]}>{label(row.status)}</Badge>,
              },
              {
                header: 'Reported',
                className: 'whitespace-nowrap',
                cell: (row) => formatDate(row.created_at),
              },
              {
                header: 'Deadline',
                className: 'whitespace-nowrap',
                cell: (row) =>
                  isOverdue(row) ? <Badge tone="danger">Overdue</Badge> : formatDate(row.due_at),
              },
            ]}
          />
        </div>
      </Card>
    </>
  )
}
