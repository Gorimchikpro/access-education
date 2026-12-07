import { useEffect } from 'react'
import type { ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { Bookmark, CalendarDays, Globe2, GraduationCap, MapPin, Trophy, Wallet } from 'lucide-react'
import { countdown, formats, gradesLabel, keyDate, monthShort, plural, status, types } from './data'
import type { Opp, Type } from './data'
import { useApp } from './state'

export function useTitle(title: string) {
  useEffect(() => { document.title = title ? `${title} · ACCESS` : 'ACCESS · олімпіади, хакатони й курси' }, [title])
}

export function Layout({ children }: { children: ReactNode }) {
  const { pathname } = useLocation()
  const { saved, sources } = useApp()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  const savedCount = Object.keys(saved).length
  const active = sources.filter(s => (s.count ?? 0) > 0).length
  return <>
    <a className="skip" href="#content">До основного вмісту</a>
    <header className="site-header">
      <div className="wrap header-row">
        <Link to="/" className="wordmark" aria-label="ACCESS — на головну">ACCESS</Link>
        <nav aria-label="Розділи">
          <NavLink to="/catalog">Каталог</NavLink>
          <NavLink to="/calendar">Календар</NavLink>
          <NavLink to="/saved">Обране{savedCount > 0 && <span className="count">{savedCount}</span>}</NavLink>
        </nav>
      </div>
    </header>
    <main id="content" tabIndex={-1}>{children}</main>
    <footer className="site-footer">
      <div className="wrap footer-row">
        <p>ACCESS збирає олімпіади, хакатони, курси й вебінари з {active || 'десятків'} офіційних {plural(active, 'джерела', 'джерел', 'джерел')} і оновлює каталог щодня.</p>
        <Link to="/sources">Джерела й стан оновлення</Link>
      </div>
    </footer>
  </>
}

export function TypeMark({ type }: { type: Type }) {
  return <span className={`mark mark-${type}`}>{types[type].one}</span>
}

export function SaveButton({ o, large = false }: { o: Opp; large?: boolean }) {
  const { saved, toggleSaved } = useApp()
  const on = Boolean(saved[o.id])
  return <button type="button" className={large ? 'save save-large' : 'save'} aria-pressed={on}
    aria-label={on ? `Прибрати з обраного: ${o.title}` : `Зберегти: ${o.title}`} onClick={() => toggleSaved(o.id)}>
    <Bookmark size={large ? 18 : 20} fill={on ? 'currentColor' : 'none'} aria-hidden />{large && (on ? 'В обраному' : 'Зберегти')}
  </button>
}

export function MarginDate({ o }: { o: Opp }) {
  const key = keyDate(o)
  if (!key) return <div className="margin margin-open" aria-hidden><span className="margin-note">{{ closed: 'завершено', tba: 'дати згодом' }[status(o) as string] ?? 'будь-коли'}</span></div>
  return <div className="margin">
    <span className="margin-day">{Number(key.date.slice(8))}</span>
    <span className="margin-month">{monthShort(key.date)}</span>
    <span className="margin-note">{key.label}</span>
  </div>
}

export function Facts({ o, compact = false }: { o: Opp; compact?: boolean }) {
  const grade = gradesLabel(o)
  const place = o.format === 'offline' || o.format === 'hybrid' ? (o.location ? `${formats[o.format]}: ${o.location}` : formats[o.format]) : o.format ? formats[o.format] : ''
  const left = countdown(o)
  return <ul className="facts">
    {left && <li className="fact-urgent"><CalendarDays size={15} aria-hidden />{left}</li>}
    {place && <li>{o.format === 'online' ? <Globe2 size={15} aria-hidden /> : <MapPin size={15} aria-hidden />}{place}</li>}
    {grade && <li><GraduationCap size={15} aria-hidden />{grade}</li>}
    {o.cost === 'free' && <li><Wallet size={15} aria-hidden />Безкоштовно</li>}
    {o.cost === 'paid' && !compact && <li><Wallet size={15} aria-hidden />{o.price ?? 'Платно'}</li>}
    {o.prize && !compact && <li><Trophy size={15} aria-hidden />Призи {o.prize}</li>}
  </ul>
}

export function OppRow({ o }: { o: Opp }) {
  return <li className={`row${status(o) === 'closed' ? ' row-closed' : ''}`}>
    <MarginDate o={o} />
    <div className="row-body">
      <p className="row-kicker"><TypeMark type={o.type} /><span className="row-org">{o.organizer}</span></p>
      <h3 className="row-title"><Link to={`/o/${o.id}`}>{o.title}</Link></h3>
      {o.description && <p className="row-desc">{o.description}</p>}
      <Facts o={o} compact />
    </div>
    <SaveButton o={o} />
  </li>
}

export function OppList({ items, limit }: { items: Opp[]; limit?: number }) {
  return <ul className="rows">{(limit ? items.slice(0, limit) : items).map(o => <OppRow key={o.id} o={o} />)}</ul>
}

export function CatalogGate({ children }: { children: ReactNode }) {
  const { loading, error, retry, opportunities } = useApp()
  if (loading && !opportunities.length) return <div className="wrap sheet state-note" role="status">Завантажуємо каталог…</div>
  if (error && !opportunities.length) return <div className="wrap sheet state-note" role="alert">
    <p>Не вдалося завантажити каталог. Перевір з’єднання з інтернетом.</p>
    <button className="button" type="button" onClick={retry}>Спробувати ще раз</button>
  </div>
  return <>{children}</>
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="empty"><h2>{title}</h2>{children}</div>
}
