import {StrictMode} from 'react'
import {createRoot} from 'react-dom/client'
import {BrowserRouter,HashRouter,Link,Navigate,Route,Routes,useLocation} from 'react-router-dom'
import {AppProvider} from './state'
import {Layout,Listing,Details,Empty,SourceDirectory} from './simple'
import {Calendar} from './calendar'
import './simple.css'

function CatalogRedirect(){
  const {search}=useLocation()
  const filters=new URLSearchParams(search)
  if(filters.get('category')==='tech')filters.set('direction','it')
  if(filters.get('category')==='program')return <Navigate replace to="/courses"/>
  filters.delete('category')
  return <Navigate replace to={{pathname:'/',search:filters.toString()}}/>
}
const hashRoutes=import.meta.env.VITE_HASH_ROUTER==='true'
const Router=hashRoutes?HashRouter:BrowserRouter
createRoot(document.getElementById('root')!).render(<StrictMode><Router basename={hashRoutes?undefined:import.meta.env.BASE_URL}><AppProvider><Layout><Routes>
  <Route path="/" element={<Listing key="olympiad" kind="olympiad"/>}/>
  <Route path="/courses" element={<Listing key="course" kind="course"/>}/>
  <Route path="/opportunity/:id" element={<Details/>}/>
  <Route path="/calendar" element={<Calendar/>}/>
  <Route path="/saved" element={<Listing key="saved" kind="saved"/>}/>
  <Route path="/sources" element={<SourceDirectory/>}/>
  <Route path="/explore" element={<CatalogRedirect/>}/>
  {['/onboarding','/dashboard','/profile'].map(path=><Route path={path} key={path} element={<Navigate replace to="/?survey=1"/>}/>)}
  <Route path="/organizers" element={<Navigate replace to="/sources"/>}/>
  <Route path="/about" element={<Navigate replace to="/"/>}/>
  <Route path="/submit" element={<Navigate replace to="/sources"/>}/>
  <Route path="*" element={<Empty title="Сторінку не знайдено"><Link to="/">Повернутися до каталогу</Link></Empty>}/>
</Routes></Layout></AppProvider></Router></StrictMode>)
