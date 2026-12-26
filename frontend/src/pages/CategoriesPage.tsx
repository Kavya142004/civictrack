import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useToast } from '../components/toast'
import { Button, Card, FormError, Input, Modal, PageHeader, QueryState } from '../components/ui'
import { api, ApiError } from '../lib/api'
import { useCategories, type Category } from '../lib/complaints'

export function CategoriesPage() {
  const categories = useCategories()
  const [editing, setEditing] = useState<Category | null>(null)
  return (
    <>
      <PageHeader
        title="Categories"
        subtitle="Severity sets the priority. The deadline is used for new complaints."
      />
      <Card>
        <QueryState query={categories}>
          {(data) => (
            <div className="-m-5 overflow-x-auto">
              <table className="w-full text-left">
                <thead className="border-b border-line text-sm text-muted">
                  <tr>
                    {['Category', 'Department', 'Severity', 'Deadline', ''].map((header) => (
                      <th key={header} className="px-5 py-2.5 font-semibold">
                        {header}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.map((category) => (
                    <tr key={category.key} className="border-b border-line last:border-0">
                      <td className="px-5 py-3 font-semibold">{category.name}</td>
                      <td className="px-5 py-3">{category.department.name}</td>
                      <td className="px-5 py-3 tabular-nums">{category.severity} of 5</td>
                      <td className="px-5 py-3 tabular-nums">{category.sla_hours} hours</td>
                      <td className="px-5 py-3 text-right">
                        <Button
                          small
                          variant="secondary"
                          aria-label={`Edit ${category.name}`}
                          onClick={() => setEditing(category)}
                        >
                          Edit
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </QueryState>
      </Card>
      {editing && <EditCategory category={editing} onClose={() => setEditing(null)} />}
    </>
  )
}

function EditCategory({ category, onClose }: { category: Category; onClose: () => void }) {
  const queryClient = useQueryClient()
  const toast = useToast()
  const [severity, setSeverity] = useState(String(category.severity))
  const [hours, setHours] = useState(String(category.sla_hours))
  const save = useMutation({
    mutationFn: () =>
      api.patch(`/categories/${category.key}`, {
        severity: Number(severity),
        sla_hours: Number(hours),
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['categories'] })
      toast.success('Category saved.')
      onClose()
    },
  })
  const error = save.error as ApiError | null
  return (
    <Modal title={category.name} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate()
        }}
      >
        <FormError>{error?.message}</FormError>
        <Input
          label="Severity (1 to 5)"
          type="number"
          min={1}
          max={5}
          required
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          error={error?.fields.severity}
        />
        <Input
          label="Deadline in hours"
          type="number"
          min={1}
          max={2000}
          required
          value={hours}
          onChange={(e) => setHours(e.target.value)}
          error={error?.fields.sla_hours}
        />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={save.isPending}>
            Save
          </Button>
        </div>
      </form>
    </Modal>
  )
}
