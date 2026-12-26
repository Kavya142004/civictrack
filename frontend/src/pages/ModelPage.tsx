import { useQuery } from '@tanstack/react-query'
import { BarList, LineChart } from '../components/charts'
import { Card, PageHeader, QueryState, Stat } from '../components/ui'
import { api } from '../lib/api'
import { useCategories } from '../lib/complaints'

type Pairs = { found: number; false_alarms: number; roc_auc: number }

type Metrics = {
  category: {
    model: string
    training_texts: { official: number; everyday: number }
    citizen_test: {
      sentences: number
      accuracy: number
      top3_accuracy: number
      accuracy_without_everyday_phrases: number
      accuracy_only_words: number
      f1_per_category: Record<string, number>
    }
  }
  duplicates: { pairs: number; sentences: Pairs; same_words: Pairs }
  resolution: {
    model: string
    train_rows: number
    test_rows: number
    test: { roc_auc: number; accuracy: number }
    category_rate_baseline: { roc_auc: number; accuracy: number }
    calibration: { predicted: number; actual: number }[]
  }
}

const percent = (value: number) => `${Math.round(value * 100)}%`

export function ModelPage() {
  const metrics = useQuery({
    queryKey: ['model-metrics'],
    queryFn: () => api.get<Metrics>('/model-metrics'),
  })
  return (
    <>
      <PageHeader
        title="How predictions work"
        subtitle="Results measured on data the models did not see during training."
      />
      <QueryState query={metrics}>{(data) => <Results metrics={data} />}</QueryState>
    </>
  )
}

function Results({ metrics }: { metrics: Metrics }) {
  const categories = useCategories()
  const { category, duplicates, resolution } = metrics
  const test = category.citizen_test
  const nameOf = (key: string) => categories.data?.find((c) => c.key === key)?.name ?? key
  const f1 = Object.entries(test.f1_per_category).sort((a, b) => b[1] - a[1])
  return (
    <div className="space-y-10">
      <section className="space-y-4">
        <h2 className="text-xl font-bold">Which category is it?</h2>
        <p className="max-w-prose text-muted">
          Trained on {category.training_texts.official} official NYC 311 descriptions and{' '}
          {category.training_texts.everyday} everyday phrases. A small transformer (MiniLM) turns each
          text into numbers that describe its meaning. Tested on {test.sentences} sentences written
          the way people talk.
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Stat label="First suggestion is right" value={percent(test.accuracy)} />
          <Stat label="Right one is in the top 3" value={percent(test.top3_accuracy)} />
          <Stat
            label="Only counting words (TF-IDF)"
            value={percent(test.accuracy_only_words)}
            note="The simple method to beat"
          />
        </div>
        <Card title="F1 score per category (1 is perfect)">
          <BarList
            data={f1.map(([key, value]) => ({ label: nameOf(key), value }))}
            format={(value) => value.toFixed(2)}
          />
        </Card>
      </section>
      <section className="space-y-4">
        <h2 className="text-xl font-bold">Did somebody report it already?</h2>
        <p className="max-w-prose text-muted">
          {duplicates.pairs} pairs of sentences about the same kind of problem. Half of them describe
          the same case in other words. Half of the pairs chose the limit, the other half is the test.
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Stat label="Duplicates found" value={percent(duplicates.sentences.found)} />
          <Stat label="False alarms" value={percent(duplicates.sentences.false_alarms)} />
          <Stat
            label="ROC AUC"
            value={duplicates.sentences.roc_auc.toFixed(2)}
            note={`${duplicates.same_words.roc_auc.toFixed(2)} when only equal words count`}
          />
        </div>
      </section>
      <section className="space-y-4">
        <h2 className="text-xl font-bold">Will it be solved within 7 days?</h2>
        <p className="max-w-prose text-muted">
          Trained on {resolution.train_rows.toLocaleString('en-IN')} complaints and tested on{' '}
          {resolution.test_rows.toLocaleString('en-IN')} from the week after. It uses the category,
          borough, weekday and time of day.
        </p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Stat
            label="ROC AUC"
            value={resolution.test.roc_auc.toFixed(3)}
            note="0.5 is guessing, 1 is perfect"
          />
          <Stat
            label="AUC using only the category average"
            value={resolution.category_rate_baseline.roc_auc.toFixed(3)}
            note="The simple method to beat"
          />
          <Stat label="Accuracy" value={percent(resolution.test.accuracy)} />
        </div>
        <Card title="Predicted chance compared with what happened">
          <LineChart
            summary="Predicted and actual share of complaints solved within 7 days"
            labels={resolution.calibration.map((_, i) => `Group ${i + 1}`)}
            max={1}
            format={percent}
            series={[
              { name: 'Predicted', color: 'var(--series-1)', values: resolution.calibration.map((c) => c.predicted) },
              { name: 'Actual', color: 'var(--series-2)', values: resolution.calibration.map((c) => c.actual) },
            ]}
          />
          <p className="mt-2 text-sm text-muted">
            Test complaints sorted by prediction and cut into 8 equal groups. The model is too
            careful for slow categories: more of them were solved than it expected.
          </p>
        </Card>
      </section>
    </div>
  )
}
