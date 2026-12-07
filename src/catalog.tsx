import type { KeyboardEvent } from 'react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Search, SlidersHorizontal, X } from 'lucide-react'
import { activeCount, applyFilters, audiences, emptyFilters, plural, readFilters, sortItems, topicCounts, typeOrder, types, writeFilters } from './data'
import type { Filters, Type } from './data'
import { useApp } from './state'
import { CatalogGate, Empty, OppList, TypeMark, useTitle } from './ui'

const PAGE = 40

function Choice<T extends string>({ name, value, options, onChange }: { name: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  // A radio group: one tab stop, arrow keys move the choice (WAI-ARIA radio group pattern).
  const current = Math.max(0, options.findIndex(([v]) => v === value))
  const move = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
    if (!step) return
    e.preventDefault()
    // Start from the focused button: quick key presses can arrive before the new value renders.
    const focused = [...e.currentTarget.children].indexOf(document.activeElement as Element)
    const next = ((focused >= 0 ? focused : current) + step + options.length) % options.length
    onChange(options[next][0])
    ;(e.currentTarget.children[next] as HTMLElement | undefined)?.focus()
  }
  return <div className="choice" role="radiogroup" aria-label={name} onKeyDown={move}>
    {options.map(([v, label], i) => <button type="button" role="radio" aria-checked={value === v} tabIndex={i === current ? 0 : -1} key={v || 'any'} onClick={() => onChange(v)}>{label}</button>)}
  </div>
}

export function CatalogPage() {
  const { opportunities, grade: savedGrade, setGrade } = useApp()
  const [params, setParams] = useSearchParams()
  const filters = readFilters(params, savedGrade)
  const [query, setQuery] = useState(filters.q)
  const [size, setSize] = useState(PAGE)
  const [panel, setPanel] = useState(false)
  useTitle(filters.types.length === 1 ? types[filters.types[0]].many : 'Каталог')
  useEffect(() => setQuery(filters.q), [filters.q])

  function update(patch: Partial<Filters>) {
    const next = { ...filters, ...patch }
    if ('grade' in patch) setGrade(next.grade)
    setParams(writeFilters(next), { replace: 'q' in patch, preventScrollReset: true })
    setSize(PAGE)
  }
  function toggleType(t: Type) {
    update({ types: filters.types.includes(t) ? filters.types.filter(x => x !== t) : [...filters.types, t] })
  }
  const results = useMemo(() => sortItems(applyFilters(opportunities, filters), filters.sort), [opportunities, params, savedGrade])
  const topics = useMemo(() => topicCounts(applyFilters(opportunities, { ...filters, topic: '' })).slice(0, 18), [opportunities, params, savedGrade])
  const typeCounts = useMemo(() => {
    const base = applyFilters(opportunities, { ...filters, types: [] })
    return new Map(typeOrder.map(t => [t, base.filter(o => o.type === t).length]))
  }, [opportunities, params, savedGrade])
  const active = activeCount(filters)

  const sidebar = <div className="filters" id="filters">
    <fieldset>
      <legend>Що шукаєш</legend>
      <div className="type-toggles">
        {typeOrder.map(t => <button key={t} type="button" aria-pressed={filters.types.includes(t)} onClick={() => toggleType(t)} disabled={!typeCounts.get(t) && !filters.types.includes(t)}>
          <TypeMark type={t} /><span className="tally">{typeCounts.get(t)}</span>
        </button>)}
      </div>
    </fieldset>
    <fieldset>
      <legend>Для кого</legend>
      <Choice name="Для кого" value={filters.audience} onChange={audience => update({ audience })}
        options={[['', 'Усі'], ['school', audiences.school], ['student', 'Студентам і 18+']]} />
    </fieldset>
    <fieldset>
      <legend><label htmlFor="grade">Мій клас</label></legend>
      <select id="grade" value={filters.grade} onChange={e => update({ grade: Number(e.target.value) })}>
        <option value={0}>Будь-який</option>
        {Array.from({ length: 11 }, (_, i) => <option key={i + 1} value={i + 1}>{i + 1} клас</option>)}
      </select>
    </fieldset>
    <fieldset>
      <legend>Формат</legend>
      <Choice name="Формат" value={filters.format} onChange={format => update({ format })} options={[['', 'Будь-який'], ['online', 'Онлайн'], ['offline', 'Наживо']]} />
    </fieldset>
    <fieldset>
      <legend>Де</legend>
      <Choice name="Де" value={filters.scope} onChange={scope => update({ scope })} options={[['', 'Усюди'], ['ukraine', 'Україна'], ['global', 'Світ']]} />
    </fieldset>
    <fieldset className="checks">
      <legend>Умови</legend>
      <label><input type="checkbox" checked={filters.free} onChange={e => update({ free: e.target.checked })} />Лише безкоштовні</label>
      <label><input type="checkbox" checked={filters.open} onChange={e => update({ open: e.target.checked })} />Реєстрація відкрита зараз</label>
      <label><input type="checkbox" checked={filters.past} onChange={e => update({ past: e.target.checked })} />Показати завершені</label>
    </fieldset>
    {topics.length > 0 && <fieldset>
      <legend>Тема</legend>
      <div className="topics">
        {topics.map(([t, n]) => <button key={t} type="button" aria-pressed={filters.topic === t} onClick={() => update({ topic: filters.topic === t ? '' : t })}>{t} <span className="tally">{n}</span></button>)}
      </div>
    </fieldset>}
    {active > 0 && <button type="button" className="text-button" onClick={() => { setParams(writeFilters({ ...emptyFilters, q: filters.q })); setGrade(0) }}>Скинути фільтри</button>}
  </div>

  return <CatalogGate>
    <div className="wrap page-head">
      <h1>{filters.types.length === 1 ? types[filters.types[0]].many : 'Каталог'}</h1>
      <form className="search" role="search" onSubmit={e => { e.preventDefault(); update({ q: query.trim() }) }}>
        <Search size={19} aria-hidden />
        <input type="search" value={query} placeholder="Назва, предмет, організатор або місто" aria-label="Пошук"
          onChange={e => { setQuery(e.target.value); update({ q: e.target.value }) }} />
      </form>
    </div>
    <div className="wrap catalog">
      <aside className={panel ? 'catalog-side is-open' : 'catalog-side'} aria-label="Фільтри">
        <div className="side-head"><h2>Фільтри</h2><button type="button" className="icon-button" aria-label="Закрити фільтри" onClick={() => setPanel(false)}><X size={20} /></button></div>
        {sidebar}
        <button type="button" className="button side-done" onClick={() => setPanel(false)}>Показати {results.length}</button>
      </aside>
      <section className="catalog-results" aria-live="polite">
        <div className="results-bar">
          <p role="status">{results.length} {plural(results.length, 'результат', 'результати', 'результатів')}</p>
          <button type="button" className="outline filters-open" aria-expanded={panel} aria-controls="filters" onClick={() => setPanel(true)}>
            <SlidersHorizontal size={17} aria-hidden />Фільтри{active > 0 && <span className="count">{active}</span>}
          </button>
          <label className="sort">Порядок
            <select value={filters.sort} onChange={e => update({ sort: e.target.value as Filters['sort'] })}>
              <option value="smart">Спершу актуальні</option>
              <option value="date">За датою</option>
              <option value="new">Нові в каталозі</option>
            </select>
          </label>
        </div>
        {results.length ? <div className="sheet"><OppList items={results} limit={size} /></div> :
          <Empty title="За цими умовами нічого немає">
            <p>Спробуй прибрати частину фільтрів або змінити запит.</p>
            {filters.q && <p><a href={'https://www.google.com/search?' + new URLSearchParams({ q: filters.q + ' олімпіада хакатон курс для школярів' })} target="_blank" rel="noreferrer">Пошукати «{filters.q}» в інтернеті</a></p>}
          </Empty>}
        {results.length > size && <button type="button" className="outline more" onClick={() => setSize(n => n + PAGE)}>Показати ще {Math.min(PAGE, results.length - size)}</button>}
      </section>
    </div>
  </CatalogGate>
}
