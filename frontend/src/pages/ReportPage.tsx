import { useMutation, useQuery } from '@tanstack/react-query'
import L from 'leaflet'
import { LocateFixed } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { CityMap } from '../components/CityMap'
import { useToast } from '../components/toast'
import { Badge, Button, Card, FormError, Input, PageHeader, Select, Textarea } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { reference, statusTone, useCategories, type ComplaintRow } from '../lib/complaints'
import { label } from '../lib/format'
import { useDebounce } from '../lib/hooks'

type Suggestion = {
  categories: { key: string; probability: number }[]
  solved_in_7_days: number | null
  duplicates: ComplaintRow[]
}
type Position = { latitude: number; longitude: number }

export default function ReportPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const categories = useCategories()
  const map = useRef<L.Map | null>(null)
  const pin = useRef<L.CircleMarker | null>(null)

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [address, setAddress] = useState('')
  const [chosenCategory, setChosenCategory] = useState('')
  const [position, setPosition] = useState<Position | null>(null)
  const [photo, setPhoto] = useState<File | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})

  // Ask the server for suggestions shortly after the user stops typing.
  const text = useDebounce(`${title} ${description}`.trim(), 600)
  const suggestion = useQuery({
    queryKey: ['suggest', text, chosenCategory, position],
    queryFn: () =>
      api.post<Suggestion>('/complaints/suggest', {
        text,
        category_key: chosenCategory || null,
        ...position,
      }),
    enabled: text.length >= 10,
    placeholderData: (previous) => previous,
    retry: false,
  })
  const suggested = text.length >= 10 ? (suggestion.data?.categories ?? []) : []
  const category = chosenCategory || suggested[0]?.key || ''
  const nameOf = (key: string) => categories.data?.find((c) => c.key === key)?.name ?? key

  function placePin(latitude: number, longitude: number) {
    if (!map.current) return
    pin.current?.remove()
    pin.current = L.circleMarker([latitude, longitude], {
      radius: 9,
      color: '#fff',
      weight: 3,
      fillColor: '#c22f31',
      fillOpacity: 1,
    }).addTo(map.current)
    setPosition({ latitude, longitude })
    setErrors((current) => ({ ...current, position: '' }))
  }

  function useMyLocation() {
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        placePin(coords.latitude, coords.longitude)
        map.current?.setView([coords.latitude, coords.longitude], 16)
      },
      () => toast.error(new Error('Your location is not available. Click on the map instead.')),
    )
  }

  const create = useMutation({
    mutationFn: async () => {
      const complaint = await api.post<ComplaintRow>('/complaints', {
        title,
        description,
        address,
        category_key: category,
        ...position,
      })
      if (photo) {
        const form = new FormData()
        form.append('photo', photo)
        // The complaint already exists. A bad photo must not hide that from the user.
        await api.put(`/complaints/${complaint.id}/photo`, form).catch(toast.error)
      }
      return complaint
    },
    onSuccess: (complaint) => {
      toast.success(`Reported as ${reference(complaint.id)}.`)
      navigate(`/app/complaints/${complaint.id}`)
    },
    onError: (error) => setErrors((error as ApiError).fields),
  })

  function onSubmit(event: FormEvent) {
    event.preventDefault()
    const problems: Record<string, string> = {}
    if (title.trim().length < 5) problems.title = 'Write at least 5 characters.'
    if (description.trim().length < 10) problems.description = 'Write at least 10 characters.'
    if (address.trim().length < 3) problems.address = 'Enter the street or a landmark.'
    if (!category) problems.category_key = 'Choose a category.'
    if (!position) problems.position = 'Click on the map to mark the place.'
    setErrors(problems)
    if (Object.keys(problems).length === 0) create.mutate()
  }

  return (
    <>
      <PageHeader
        title="Report a problem"
        subtitle="Describe what is wrong. CivicTrack suggests a category and checks if someone reported it already."
      />
      <form onSubmit={onSubmit} noValidate className="grid items-start gap-6 lg:grid-cols-2">
        <Card title="What is wrong?">
          <div className="space-y-4">
            <FormError>{create.error?.message}</FormError>
            <Input
              label="Title"
              maxLength={120}
              placeholder="Street light not working"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              error={errors.title}
            />
            <Textarea
              label="Description"
              maxLength={2000}
              placeholder="Say what you see and since when."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              error={errors.description}
            />
            <div>
              <Select
                label="Category"
                value={category}
                onChange={(e) => setChosenCategory(e.target.value)}
                error={errors.category_key}
                options={[
                  { value: '', label: 'Choose a category' },
                  ...(categories.data ?? []).map((c) => ({ value: c.key, label: c.name })),
                ]}
              />
              {suggested.length > 0 && (
                <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                  <span className="text-muted">Suggested:</span>
                  {suggested.map((item) => (
                    <button
                      key={item.key}
                      type="button"
                      aria-pressed={item.key === category}
                      onClick={() => setChosenCategory(item.key)}
                      className="cursor-pointer rounded-full border border-line-strong px-3 py-1 hover:bg-hover aria-pressed:border-accent aria-pressed:bg-accent-soft"
                    >
                      {nameOf(item.key)}{' '}
                      <span className="tabular-nums text-muted">
                        {Math.round(item.probability * 100)}%
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div>
              <label htmlFor="photo" className="mb-1.5 block text-sm font-semibold">
                Photo (optional)
              </label>
              <input
                id="photo"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
                className="w-full text-sm file:mr-3 file:h-9 file:cursor-pointer file:rounded-control file:border file:border-line-strong file:bg-surface file:px-3 file:font-semibold file:text-ink"
              />
              <p className="mt-1.5 text-sm text-muted">
                Up to 5 MB. Location data inside the photo is removed.
              </p>
            </div>
          </div>
        </Card>
        <div className="space-y-6">
          <Card
            title="Where is it?"
            action={
              <Button small variant="secondary" onClick={useMyLocation}>
                <LocateFixed className="size-4" /> Use my location
              </Button>
            }
          >
            <CityMap
              className="mb-1.5 h-72 rounded-control border border-line-strong"
              onReady={(created) => {
                map.current = created
                created.on('click', (e) => placePin(e.latlng.lat, e.latlng.lng))
              }}
            />
            <p className={errors.position ? 'text-sm text-danger-ink' : 'text-sm text-muted'}>
              {errors.position ||
                (position ? 'Click again to move the pin.' : 'Click on the map to place a pin.')}
            </p>
            {suggestion.error && position && (
              <p className="mt-1 text-sm text-danger-ink">{suggestion.error.message}</p>
            )}
            <div className="mt-4">
              <Input
                label="Address or landmark"
                maxLength={200}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                error={errors.address}
              />
            </div>
          </Card>
          {suggestion.data && suggestion.data.duplicates.length > 0 && (
            <Card title="Is it one of these?">
              <p className="mb-3 text-muted">
                Similar open complaints within 250 metres. Supporting one raises its priority.
              </p>
              <ul className="divide-y divide-line">
                {suggestion.data.duplicates.map((item) => (
                  <li key={item.id} className="flex items-center justify-between gap-3 py-3">
                    <Link to={`/app/complaints/${item.id}`} className="min-w-0 hover:underline">
                      <span className="block truncate font-semibold">{item.title}</span>
                      <span className="block truncate text-sm text-muted">{item.address}</span>
                    </Link>
                    <Badge tone={statusTone[item.status]}>{label(item.status)}</Badge>
                  </li>
                ))}
              </ul>
            </Card>
          )}
          {suggestion.data?.solved_in_7_days != null && category && (
            <p className="px-1 text-muted">
              <strong className="text-ink">
                {Math.round(suggestion.data.solved_in_7_days * 100)}% chance
              </strong>{' '}
              that a {nameOf(category).toLowerCase()} complaint here is solved within 7 days, based
              on past complaints.
            </p>
          )}
          <Button type="submit" loading={create.isPending} className="w-full">
            Send report
          </Button>
        </div>
      </form>
    </>
  )
}
