import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { BrowserRouter, Route, Routes } from 'react-router'
import { TopBar } from './components/TopBar'
import { PreferencesProvider } from './lib/preferences'
import { Entry } from './pages/Entry'
import { Factory } from './pages/Factory'
import { LotTrace } from './pages/LotTrace'
import { NotFound } from './pages/NotFound'
import { Pcp } from './pages/Pcp'
import { StationDetail } from './pages/StationDetail'

const queryClient = new QueryClient({
  // The person decides when to retry, with the "Try again" button.
  // networkMode: run even when the browser says it is offline; the API may be on this machine.
  defaultOptions: {
    queries: { retry: false, refetchOnWindowFocus: false, networkMode: 'always' },
    mutations: { networkMode: 'always' },
  },
})

export function App() {
  const { t } = useTranslation()
  return (
    <PreferencesProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <TopBar />
          <Routes>
            <Route path="/" element={<Entry />} />
            <Route path="/games/:gameId" element={<Factory />} />
            <Route path="/games/:gameId/pcp" element={<Pcp />} />
            <Route path="/games/:gameId/stations/:stationId" element={<StationDetail />} />
            <Route path="/games/:gameId/lots/:lotId" element={<LotTrace />} />
            <Route path="*" element={<NotFound title={t('error.pageNotFoundTitle')} />} />
          </Routes>
        </BrowserRouter>
      </QueryClientProvider>
    </PreferencesProvider>
  )
}
