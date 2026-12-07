import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { addDays, dateLabel, plural, sortItems, status, today } from './data'
import type { Opp, Source } from './data'
import { useApp } from './state'
import { CatalogGate, Empty, OppList, TypeMark, useTitle } from './ui'

export function SavedPage() {
  useTitle('Обране')
  const { opportunities, saved } = useApp()
  const items = sortItems(opportunities.filter(o => saved[o.id]), 'smart')
  const active = items.filter(o => status(o) !== 'closed')
  const past = items.filter(o => status(o) === 'closed')
  return <CatalogGate>
    <div className="wrap page-head"><h1>Обране</h1><p className="lede">Збережене зберігається в цьому браузері. Дедлайни з обраного видно в календарі.</p></div>
    <div className="wrap">
      {items.length ? <>
        {active.length > 0 && <div className="sheet"><OppList items={active} /></div>}
        {past.length > 0 && <section className="shelf"><div className="shelf-head"><div><h2>Уже завершилися</h2></div></div><div className="sheet"><OppList items={past} /></div></section>}
      </> : <Empty title="Тут поки порожньо"><p>Натисни на закладку біля олімпіади, хакатону чи курсу, щоб не загубити дедлайн.</p><Link className="button" to="/catalog">Відкрити каталог</Link></Empty>}
    </div>
  </CatalogGate>
}

type Entry = { o: Opp; kind: 'deadline' | 'start' }
const WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Нд']

export function CalendarPage() {
  useTitle('Календар')
  const { opportunities, saved } = useApp()
  const now = today()
  const [month, setMonth] = useState(now.slice(0, 7))
  const [onlySaved, setOnlySaved] = useState(() => Object.keys(saved).length > 0)
  const byDay = useMemo(() => {
    const map = new Map<string, Entry[]>()
    for (const o of opportunities) {
      if (onlySaved && !saved[o.id]) continue
      if (o.type === 'course' && !o.deadline) continue
      const add = (date: string | undefined, kind: Entry['kind']) => {
        if (!date || !date.startsWith(month)) return
        map.set(date, [...(map.get(date) ?? []), { o, kind }])
      }
      add(o.deadline, 'deadline')
      if (o.start !== o.deadline) add(o.start, 'start')
    }
    return map
  }, [opportunities, saved, onlySaved, month])
  const first = `${month}-01`
  const offset = (new Date(first + 'T12:00:00Z').getUTCDay() + 6) % 7
  const length = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5, 7)), 0)).getUTCDate()
  const cells = Array.from({ length: Math.ceil((offset + length) / 7) * 7 }, (_, i) => i - offset + 1)
  const shift = (n: number) => { const d = new Date(first + 'T12:00:00Z'); d.setUTCMonth(d.getUTCMonth() + n); setMonth(d.toISOString().slice(0, 7)) }
  const title = new Intl.DateTimeFormat('uk-UA', { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(first + 'T12:00:00Z'))
  const agenda = [...byDay.entries()].filter(([d]) => d >= now || month !== now.slice(0, 7)).sort(([a], [b]) => a.localeCompare(b))

  return <CatalogGate>
    <div className="wrap page-head calendar-head">
      <h1>Календар</h1>
      <div className="month-nav">
        <button type="button" className="icon-button" aria-label="Попередній місяць" onClick={() => shift(-1)}><ChevronLeft size={20} /></button>
        <p className="month-title" aria-live="polite">{title}</p>
        <button type="button" className="icon-button" aria-label="Наступний місяць" onClick={() => shift(1)}><ChevronRight size={20} /></button>
      </div>
      <label className="check"><input type="checkbox" checked={onlySaved} onChange={e => setOnlySaved(e.target.checked)} />Лише обране</label>
    </div>
    <div className="wrap">
      <p className="legend"><span className="legend-deadline" aria-hidden />Червона риска означає дедлайн подачі заявки, без неї подія починається цього дня.</p>
      <div className="sheet month" aria-hidden="true">
        {WEEKDAYS.map(d => <div key={d} className="weekday">{d}</div>)}
        {cells.map((n, i) => {
          if (n < 1 || n > length) return <div key={i} className="day day-blank" />
          const date = `${month}-${String(n).padStart(2, '0')}`
          const entries = byDay.get(date) ?? []
          return <div key={i} className={`day${date === now ? ' is-today' : ''}${date < now ? ' is-past' : ''}`}>
            <span className="day-number">{n}</span>
            {entries.slice(0, 3).map(({ o, kind }) => <Link key={o.id + kind} to={`/o/${o.id}`} tabIndex={-1} className={`day-item day-${o.type}${kind === 'deadline' ? ' is-deadline' : ''}`} title={(kind === 'deadline' ? 'Дедлайн: ' : 'Початок: ') + o.title}>{o.title}</Link>)}
            {entries.length > 3 && <span className="day-more">ще {entries.length - 3}</span>}
          </div>
        })}
      </div>
      <section className="agenda" aria-label="Список подій місяця">
        {agenda.length ? agenda.map(([d, entries]) => <div key={d} className="agenda-day">
          <h2>{dateLabel(d)}{d === now ? ', сьогодні' : d === addDays(now, 1) ? ', завтра' : ''}</h2>
          <ul>{entries.map(({ o, kind }) => <li key={o.id + kind}><TypeMark type={o.type} /><Link to={`/o/${o.id}`}>{o.title}</Link><span className="agenda-kind">{kind === 'deadline' ? 'дедлайн' : 'початок'}</span></li>)}</ul>
        </div>) : <Empty title={onlySaved ? 'У цьому місяці в обраному нічого немає' : 'У цьому місяці подій немає'}>{onlySaved && <button type="button" className="text-button" onClick={() => setOnlySaved(false)}>Показати весь каталог</button>}</Empty>}
      </section>
    </div>
  </CatalogGate>
}

const stateText: Record<string, string> = { ok: 'Оновлено', partial: 'Частково оновлено', error: 'Недоступне', review: 'Сторінка змінилась', disabled: 'Потрібен ключ API' }

export function SourcesPage() {
  useTitle('Джерела')
  const { sources, updatedAt } = useApp()
  const sorted = [...sources].sort((a, b) => (b.count ?? 0) - (a.count ?? 0) || a.name.localeCompare(b.name, 'uk'))
  const active = sorted.filter(s => (s.count ?? 0) > 0), idle = sorted.filter(s => !s.count)
  const row = (s: Source) => <li key={s.id}>
    <div><a href={s.url} target="_blank" rel="noreferrer">{s.name}</a>{s.description && <p>{s.description}</p>}</div>
    <span className="source-count">{s.count ?? 0}</span>
    <span className={`source-state state-${s.state ?? 'manual'}`}>{s.state ? stateText[s.state] ?? s.state : 'Додано вручну'}{s.updated ? `, ${dateLabel(s.updated)}` : ''}</span>
  </li>
  const stamp = updatedAt ? new Intl.DateTimeFormat('uk-UA', { dateStyle: 'long', timeStyle: 'short', timeZone: 'Europe/Kyiv' }).format(new Date(updatedAt)) : ''
  return <CatalogGate>
    <div className="wrap page-head"><h1>Джерела</h1>
      <p className="lede">Кожен запис має посилання на організатора. Зараз записи дають {active.length} {plural(active.length, 'джерело', 'джерела', 'джерел')} з {sources.length}{stamp ? `, останнє оновлення ${stamp} за Києвом` : ''}.</p></div>
    <div className="wrap">
      <ul className="sheet sources">{active.map(row)}</ul>
      {idle.length > 0 && <section className="sources-idle" aria-labelledby="idle-title">
        <h2 id="idle-title">Без записів зараз</h2>
        <p>Ці сайти ми перевіряємо щодня, але відкритих можливостей на них зараз немає або сторінка тимчасово недоступна. Щойно з’явиться оголошення, воно потрапить у каталог.</p>
        <ul className="sheet sources">{idle.map(row)}</ul>
      </section>}
    </div>
  </CatalogGate>
}
