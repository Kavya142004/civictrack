import { lazy, Suspense } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { AppLayout, RequireRole } from './components/AppLayout'
import { buttonClass, EmptyState, Spinner } from './components/ui'
import { AdminUsersPage, AuditPage } from './pages/AdminPages'
import { LoginPage, RegisterPage } from './pages/AuthPages'
import { CategoriesPage } from './pages/CategoriesPage'
import { ComplaintPage } from './pages/ComplaintPage'
import { ComplaintsPage } from './pages/ComplaintsPage'
import { DashboardPage } from './pages/DashboardPage'
import { LandingPage } from './pages/LandingPage'
import { ModelPage } from './pages/ModelPage'
import { NotificationsPage } from './pages/NotificationsPage'
import { SensorPage } from './pages/SensorPage'
import { SettingsPage } from './pages/SettingsPage'

// The map library is large, so these pages are only downloaded when they are opened.
const MapPage = lazy(() => import('./pages/MapPage'))
const ReportPage = lazy(() => import('./pages/ReportPage'))
const SensorsPage = lazy(() => import('./pages/SensorsPage'))

export function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/app" element={<AppLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="report" element={<ReportPage />} />
          <Route path="complaints" element={<ComplaintsPage />} />
          <Route path="complaints/:id" element={<ComplaintPage />} />
          <Route path="map" element={<MapPage />} />
          <Route path="sensors" element={<SensorsPage />} />
          <Route path="sensors/:id" element={<SensorPage />} />
          <Route path="model" element={<ModelPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route element={<RequireRole roles={['admin']} />}>
            <Route path="categories" element={<CategoriesPage />} />
            <Route path="users" element={<AdminUsersPage />} />
            <Route path="audit" element={<AuditPage />} />
          </Route>
        </Route>
        <Route
          path="*"
          element={
            <EmptyState
              title="Page not found"
              action={
                <Link to="/" className={buttonClass()}>
                  Go to the start page
                </Link>
              }
            >
              The address may be wrong or the page was moved.
            </EmptyState>
          }
        />
      </Routes>
    </Suspense>
  )
}
