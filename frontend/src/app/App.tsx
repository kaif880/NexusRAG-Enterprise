import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { PreferencesProvider } from '../features/preferences/PreferencesProvider'
import { AuthProvider } from '../features/auth/AuthProvider'
import { HealthProvider } from '../features/health/HealthProvider'
import { appRoutes } from './routes'

const router = createBrowserRouter(appRoutes)

export function App() {
  return (
    <PreferencesProvider>
      <HealthProvider><AuthProvider><RouterProvider router={router} /></AuthProvider></HealthProvider>
    </PreferencesProvider>
  )
}
