import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppLayout } from './components/layout/AppLayout'
import { useAuthStore } from './store'
import Dashboard        from './pages/Dashboard'
import JobsPage         from './pages/Jobs'
import ProfilePage      from './pages/Profile'
import ApprovalsPage    from './pages/Approvals'
import TrackerPage      from './pages/Tracker'
import InterviewPage    from './pages/Interview'
import SalaryPage       from './pages/Salary'
import LearningPage     from './pages/Learning'
import ApplicationsPage from './pages/Applications'
import SettingsPage     from './pages/Settings'
import LoginPage        from './pages/Login'

const qc = new QueryClient({
  defaultOptions: { queries: { staleTime: 60_000, retry: 1 } },
})

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { token } = useAuthStore()
  return token ? <>{children}</> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<RequireAuth><AppLayout /></RequireAuth>}>
            <Route index                element={<Dashboard />} />
            <Route path="jobs"          element={<JobsPage />} />
            <Route path="profile"       element={<ProfilePage />} />
            <Route path="applications"  element={<ApplicationsPage />} />
            <Route path="approvals"     element={<ApprovalsPage />} />
            <Route path="tracker"       element={<TrackerPage />} />
            <Route path="interview"     element={<InterviewPage />} />
            <Route path="salary"        element={<SalaryPage />} />
            <Route path="learning"      element={<LearningPage />} />
            <Route path="settings"      element={<SettingsPage />} />
            <Route path="*"             element={<Navigate to="/" replace />} />
          </Route>
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}