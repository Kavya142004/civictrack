import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Star, ThumbsUp } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useToast } from '../components/toast'
import {
  Badge,
  Button,
  Card,
  cx,
  PageHeader,
  QueryState,
  Select,
  Textarea,
} from '../components/ui'
import { api } from '../lib/api'
import {
  isOverdue,
  priorityTone,
  reference,
  statusTone,
  useCategories,
  type Complaint,
} from '../lib/complaints'
import { formatDateTime, label } from '../lib/format'

export function ComplaintPage() {
  const { id } = useParams()
  const complaint = useQuery({
    queryKey: ['complaint', id],
    queryFn: () => api.get<Complaint>(`/complaints/${id}`),
  })
  return <QueryState query={complaint}>{(data) => <Details complaint={data} />}</QueryState>
}

/** Sends a change to the API and then loads the complaint again. */
function useAction<T>(send: (body: T) => Promise<unknown>, message: string) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: send,
    onSuccess: () => {
      toast.success(message)
      queryClient.invalidateQueries({ queryKey: ['complaint'] })
      queryClient.invalidateQueries({ queryKey: ['complaints'] })
    },
    onError: toast.error,
  })
}

function Details({ complaint }: { complaint: Complaint }) {
  const path = `/complaints/${complaint.id}`
  const support = useAction(() => api.post(`${path}/support`), 'Thank you. Your support was added.')
  const isOpen = complaint.status === 'submitted' || complaint.status === 'in_progress'
  return (
    <>
      <PageHeader title={complaint.title} subtitle={`${reference(complaint.id)}, ${complaint.address}`}>
        {!complaint.is_mine && isOpen && (
          <Button
            variant="secondary"
            disabled={complaint.supported_by_me}
            loading={support.isPending}
            onClick={() => support.mutate(undefined)}
          >
            <ThumbsUp className="size-4" />
            {complaint.supported_by_me ? 'You support this' : 'I have this problem too'}
          </Button>
        )}
      </PageHeader>
      <div className="grid items-start gap-6 lg:grid-cols-[1fr_22rem]">
        <div className="space-y-6">
          <Card>
            <p className="max-w-prose whitespace-pre-wrap">{complaint.description}</p>
            {complaint.has_photo && <ComplaintPhoto path={`${path}/photo`} />}
          </Card>
          {complaint.is_mine && complaint.status === 'resolved' && <ReviewForm path={path} />}
          {complaint.can_manage && complaint.next_statuses.length > 0 && (
            <ManageForm key={complaint.status} complaint={complaint} />
          )}
          <Timeline complaint={complaint} />
        </div>
        <div className="space-y-6">
        <Card title="Details">
          <dl className="grid grid-cols-[auto_1fr] items-center gap-x-5 gap-y-3">
            <dt className="text-muted">Status</dt>
            <dd>
              <Badge tone={statusTone[complaint.status]}>{label(complaint.status)}</Badge>
            </dd>
            <dt className="text-muted">Priority</dt>
            <dd>
              <Badge tone={priorityTone[complaint.priority]}>
                {label(complaint.priority)}, {complaint.priority_score}/100
              </Badge>
            </dd>
            <dt className="text-muted">Category</dt>
            <dd>{complaint.category.name}</dd>
            <dt className="text-muted">Department</dt>
            <dd>{complaint.department}</dd>
            <dt className="text-muted">Borough</dt>
            <dd>{complaint.borough}</dd>
            <dt className="text-muted">Reported</dt>
            <dd>{formatDateTime(complaint.created_at)}</dd>
            <dt className="text-muted">Deadline</dt>
            <dd>
              {formatDateTime(complaint.due_at)}{' '}
              {isOverdue(complaint) && <Badge tone="danger">Overdue</Badge>}
            </dd>
            <dt className="text-muted">Assigned to</dt>
            <dd>{complaint.assignee?.full_name ?? 'Nobody yet'}</dd>
            <dt className="text-muted">Supporters</dt>
            <dd>{complaint.supporters}</dd>
            {complaint.sensor && (
              <>
                <dt className="text-muted">Sensor</dt>
                <dd>
                  <Link to={`/app/sensors/${complaint.sensor.id}`} className="underline">
                    {complaint.sensor.name}
                  </Link>
                </dd>
              </>
            )}
            {complaint.reporter_name && (
              <>
                <dt className="text-muted">Reporter</dt>
                <dd>{complaint.reporter_name}</dd>
              </>
            )}
            {complaint.rating && (
              <>
                <dt className="text-muted">Rating</dt>
                <dd>{complaint.rating} of 5</dd>
              </>
            )}
            {complaint.solved_in_7_days_probability !== null && isOpen && (
              <>
                <dt className="text-muted">Solved in 7 days</dt>
                <dd>{Math.round(complaint.solved_in_7_days_probability * 100)}% likely</dd>
              </>
            )}
          </dl>
        </Card>
        {complaint.can_manage && isOpen && <SolvedBefore path={`${path}/solved-before`} />}
        </div>
      </div>
    </>
  )
}

/** For officers: similar complaints from the past and what helped. */
function SolvedBefore({ path }: { path: string }) {
  const similar = useQuery({
    queryKey: ['complaint', path],
    queryFn: () => api.get<(Complaint & { solution: string })[]>(path),
  })
  if (!similar.data?.length) return null
  return (
    <Card title="Solved before">
      <ul className="space-y-4">
        {similar.data.map((c) => (
          <li key={c.id}>
            <Link to={`/app/complaints/${c.id}`} className="font-semibold underline">
              {c.title}
            </Link>
            <p className="mt-0.5 text-muted">{c.solution}</p>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function ComplaintPhoto({ path }: { path: string }) {
  const photo = useQuery({ queryKey: ['photo', path], queryFn: () => api.blob(path) })
  const [url, setUrl] = useState('')
  useEffect(() => {
    if (!photo.data) return
    const objectUrl = URL.createObjectURL(photo.data)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [photo.data])
  if (!url) return null
  return <img src={url} alt="Sent by the reporter" className="mt-4 max-h-96 rounded-control" />
}

function ManageForm({ complaint }: { complaint: Complaint }) {
  const categories = useCategories()
  const [category, setCategory] = useState(complaint.category.key)
  const [message, setMessage] = useState('')
  const save = useAction(
    (body: { status?: string }) =>
      api.patch(`/complaints/${complaint.id}`, { ...body, category_key: category, message }),
    'Complaint updated.',
  )
  const buttonText: Record<string, string> = {
    in_progress: complaint.status === 'resolved' ? 'Reopen' : 'Start work',
    resolved: 'Mark as resolved',
    rejected: 'Reject',
  }
  const changed = category !== complaint.category.key || message.trim() !== ''
  return (
    <Card title="Update this complaint">
      <div className="space-y-4">
        <Select
          label="Category"
          hint="Changing it sends the complaint to the department of that category."
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          options={(categories.data ?? [complaint.category]).map((c) => ({
            value: c.key,
            label: c.name,
          }))}
        />
        <Textarea
          label="Message to the reporter"
          hint="Required when you reject a complaint."
          value={message}
          maxLength={1000}
          onChange={(e) => setMessage(e.target.value)}
        />
        <div className="flex flex-wrap gap-2">
          {complaint.next_statuses.map((status) => (
            <Button
              key={status}
              variant={status === 'rejected' ? 'danger' : 'primary'}
              disabled={save.isPending || (status === 'rejected' && !message.trim())}
              onClick={() => save.mutate({ status })}
            >
              {buttonText[status]}
            </Button>
          ))}
          <Button
            variant="secondary"
            disabled={!changed || save.isPending}
            onClick={() => save.mutate({})}
          >
            Save without status change
          </Button>
        </div>
      </div>
    </Card>
  )
}

function ReviewForm({ path }: { path: string }) {
  const [rating, setRating] = useState(0)
  const [message, setMessage] = useState('')
  const review = useAction(
    (solved: boolean) => api.post(`${path}/review`, { solved, rating, message }),
    'Thank you for your feedback.',
  )
  return (
    <Card title="Is the problem solved?">
      <div className="space-y-4">
        <div role="radiogroup" aria-label="Rating" className="flex gap-1">
          {[1, 2, 3, 4, 5].map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={rating === value}
              aria-label={`${value} of 5`}
              onClick={() => setRating(value)}
              className="cursor-pointer p-1"
            >
              <Star className={cx('size-7', value <= rating ? 'fill-current text-accent' : 'text-muted')} />
            </button>
          ))}
        </div>
        <Textarea
          label="Comment (optional)"
          value={message}
          maxLength={1000}
          onChange={(e) => setMessage(e.target.value)}
        />
        <div className="flex flex-wrap gap-2">
          <Button disabled={!rating || review.isPending} onClick={() => review.mutate(true)}>
            Yes, close it
          </Button>
          <Button
            variant="secondary"
            disabled={!rating || review.isPending}
            onClick={() => review.mutate(false)}
          >
            No, open it again
          </Button>
        </div>
      </div>
    </Card>
  )
}

function Timeline({ complaint }: { complaint: Complaint }) {
  const [message, setMessage] = useState('')
  const comment = useAction(async () => {
    await api.post(`/complaints/${complaint.id}/comments`, { message })
    setMessage('')
  }, 'Comment added.')
  return (
    <Card title="Timeline">
      <ol className="space-y-5 border-l-2 border-line pl-5">
        {complaint.updates.map((update) => (
          <li key={update.id} className="relative">
            <span
              className={cx(
                'absolute -left-[1.72rem] top-1.5 size-3 rounded-full border-2 border-surface',
                update.status ? 'bg-accent' : 'bg-line-strong',
              )}
            />
            <p>
              <span className="font-semibold">
                {update.status ? label(update.status) : 'Comment'}
              </span>{' '}
              <span className="text-sm text-muted">
                {update.author?.full_name ?? (complaint.sensor ? 'City sensor' : 'NYC 311 record')}, {formatDateTime(update.created_at)}
              </span>
            </p>
            {update.message && <p className="mt-0.5 whitespace-pre-wrap">{update.message}</p>}
          </li>
        ))}
      </ol>
      <form
        className="mt-6 space-y-3 border-t border-line pt-5"
        onSubmit={(event) => {
          event.preventDefault()
          comment.mutate(undefined)
        }}
      >
        <Textarea
          label="Add a comment"
          className="min-h-20"
          value={message}
          maxLength={1000}
          onChange={(e) => setMessage(e.target.value)}
        />
        <Button type="submit" variant="secondary" disabled={!message.trim()} loading={comment.isPending}>
          Add comment
        </Button>
      </form>
    </Card>
  )
}
