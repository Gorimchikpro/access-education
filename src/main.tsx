import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, HashRouter, Link, Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom'
import '@fontsource-variable/unbounded'
import '@fontsource-variable/manrope'
import './styles.css'
import { AppProvider } from './state'
import { Empty, Layout, useTitle } from './ui'
import { Home } from './home'
import { CatalogPage } from './catalog'
import { DetailsPage } from './details'
import { CalendarPage, SavedPage, SourcesPage } from './pages'

function OldDetails() {
  const { id } = useParams()
  return <Navigate replace to={`/o/${id}`} />
}

function OldExplore() {
  const params = new URLSearchParams(useLocation().search)
  const next = new URLSearchParams()
  if (params.get('q')) next.set('q', params.get('q')!)
  if (params.get('category') === 'program') next.set('type', 'course')
  return <Navigate replace to={{ pathname: '/catalog', search: next.toString() }} />
}

function NotFound() {
  useTitle('Сторінку не знайдено')
  return <div className="wrap"><Empty title="Такої сторінки немає"><p>Посилання застаріло або містить помилку.</p><Link className="button" to="/catalog">Відкрити каталог</Link></Empty></div>
}

const hashRoutes = import.meta.env.VITE_HASH_ROUTER === 'true'
const Router = hashRoutes ? HashRouter : BrowserRouter

createRoot(document.getElementById('root')!).render(<StrictMode>
  <Router basename={hashRoutes ? undefined : import.meta.env.BASE_URL}>
    <AppProvider>
      <Layout>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/catalog" element={<CatalogPage />} />
          <Route path="/o/:id" element={<DetailsPage />} />
          <Route path="/calendar" element={<CalendarPage />} />
          <Route path="/saved" element={<SavedPage />} />
          <Route path="/sources" element={<SourcesPage />} />
          <Route path="/courses" element={<Navigate replace to="/catalog?type=course" />} />
          <Route path="/opportunity/:id" element={<OldDetails />} />
          <Route path="/explore" element={<OldExplore />} />
          {['/onboarding', '/dashboard', '/profile', '/about'].map(path => <Route key={path} path={path} element={<Navigate replace to="/" />} />)}
          {['/organizers', '/submit'].map(path => <Route key={path} path={path} element={<Navigate replace to="/sources" />} />)}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Layout>
    </AppProvider>
  </Router>
</StrictMode>)
