import { createBrowserRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { PreferencesProvider } from '../features/preferences/PreferencesProvider'
import { appRoutes } from './routes'

const router = createBrowserRouter(appRoutes)

export function App() {
  return (
    <PreferencesProvider><RouterProvider router={router} /></PreferencesProvider>
  )
}
