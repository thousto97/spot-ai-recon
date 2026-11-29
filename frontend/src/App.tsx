import { createBrowserRouter, RouterProvider } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { Dashboard } from '@/pages/Dashboard'
import { Spotlight } from '@/pages/Spotlight'
import { ExceptionDetail } from '@/pages/ExceptionDetail'
import { Resolutions } from '@/pages/Resolutions'
import { AuditTrail } from '@/pages/AuditTrail'
import { DataPage } from '@/pages/DataPage'
import { Settings } from '@/pages/Settings'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
})

const router = createBrowserRouter([
  {
    path: '/',
    element: <AppShell />,
    children: [
      { index: true, element: <Dashboard /> },
      { path: 'spotlight', element: <Spotlight /> },
      { path: 'spotlight/:id', element: <ExceptionDetail /> },
      { path: 'resolutions', element: <Resolutions /> },
      { path: 'audit', element: <AuditTrail /> },
      { path: 'data', element: <DataPage /> },
      { path: 'settings', element: <Settings /> },
    ],
  },
])

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}
