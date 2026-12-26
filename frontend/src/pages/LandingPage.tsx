import { ArrowRight, ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/Brand'
import { buttonClass } from '../components/ui'
import { useAuth } from '../lib/auth'

const routes = [
  { problem: 'Deep pothole near the bus stop', department: 'Transport', hours: 120 },
  { problem: 'Dirty water coming out of the manhole', department: 'Water and Sewer', hours: 48 },
  { problem: 'Garbage not collected for five days', department: 'Sanitation', hours: 72 },
]

const features = [
  {
    title: 'It picks the department',
    text: 'You describe the problem in your own words. A text model trained on NYC 311 complaints suggests the category, and you confirm it.',
  },
  {
    title: 'It finds duplicates',
    text: 'If someone nearby reported the same thing, you can support their complaint. More supporters means a higher priority.',
  },
  {
    title: 'It watches the deadline',
    text: 'Every category has a deadline. When it passes, the responsible officers are told automatically.',
  },
  {
    title: 'You decide when it is done',
    text: 'After a repair you get asked if the problem is really solved. If not, the complaint opens again.',
  },
]

export function LandingPage() {
  const { user } = useAuth()
  return (
    <div>
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5 sm:px-6">
        <Brand />
        <nav className="flex items-center gap-2">
          {user ? (
            <Link to="/app" className={buttonClass()}>
              Open dashboard
            </Link>
          ) : (
            <>
              <Link to="/login" className={buttonClass('ghost')}>
                Sign in
              </Link>
              <Link to="/register" className={buttonClass()}>
                Create account
              </Link>
            </>
          )}
        </nav>
      </header>
      <main>
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-20 pt-10 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pt-16">
          <div>
            <h1 className="text-5xl font-extrabold leading-[1.05] tracking-tight sm:text-6xl">
              Tell the city once. See it get fixed.
            </h1>
            <p className="mt-6 max-w-lg text-lg text-muted">
              Report potholes, leaks, dark streets and more. CivicTrack sends each report to the
              right department and shows you every step until it is solved.
            </p>
            <Link to={user ? '/app/report' : '/register'} className={`${buttonClass()} mt-8 h-12 px-6 text-base`}>
              Report a problem <ArrowRight className="size-5" />
            </Link>
          </div>
          <div aria-label="Examples of how reports are routed" className="space-y-3">
            {routes.map((route) => (
              <div
                key={route.problem}
                className="rounded-xl bg-[#00694b] p-1.5 text-white shadow-md"
              >
                <div className="flex items-center gap-5 rounded-lg border-2 border-white px-5 py-4">
                  <ArrowUpRight className="size-11 shrink-0" strokeWidth={3} aria-hidden />
                  <div className="min-w-0">
                    <p className="text-2xl font-bold leading-tight">{route.department}</p>
                    <p className="mt-0.5 text-white/85">{route.problem}</p>
                  </div>
                  <p className="ml-auto shrink-0 text-right text-2xl font-bold leading-none">
                    {route.hours}
                    <span className="block text-sm font-semibold">hours</span>
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>
        <section className="border-t border-line bg-surface">
          <div className="mx-auto grid max-w-6xl gap-x-12 gap-y-10 px-4 py-16 sm:grid-cols-2 sm:px-6">
            {features.map((feature) => (
              <div key={feature.title}>
                <h2 className="text-xl font-bold">{feature.title}</h2>
                <p className="mt-2 max-w-md text-muted">{feature.text}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
      <footer className="mx-auto max-w-6xl px-4 py-8 text-sm text-muted sm:px-6">
        Student project. Demo data comes from NYC 311 (NYC Open Data). Not connected to any real
        city service.
      </footer>
    </div>
  )
}
