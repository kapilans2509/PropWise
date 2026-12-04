import { MotionConfig } from 'motion/react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Loading } from './components/ui'
import { AuthProvider, useAuth } from './hooks/useAuth'
import Shell from './layouts/Shell'
import Analytics from './pages/Analytics'
import Approvals from './pages/Approvals'
import Conversations from './pages/Conversations'
import Documents from './pages/Documents'
import FollowUps from './pages/FollowUps'
import LeadDetail from './pages/LeadDetail'
import Leads from './pages/Leads'
import Login from './pages/Login'
import Overview from './pages/Overview'
import Properties, { PropertyDetail } from './pages/Properties'
import Settings from './pages/Settings'

function Protected() {
  const { user, ready } = useAuth()
  if (!ready) return <div className="p-10"><Loading /></div>
  return user ? <Shell /> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route element={<Protected />}>
            <Route index element={<Overview />} />
            <Route path="approvals" element={<Approvals />} />
            <Route path="conversations" element={<Conversations />} />
            <Route path="leads" element={<Leads />} />
            <Route path="leads/:id" element={<LeadDetail />} />
            <Route path="properties" element={<Properties />} />
            <Route path="properties/:id" element={<PropertyDetail />} />
            <Route path="follow-ups" element={<FollowUps />} />
            <Route path="documents" element={<Documents />} />
            <Route path="analytics" element={<Analytics />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
    </MotionConfig>
  )
}
