import { Link, useParams } from 'react-router-dom'
import { CalendarPlus, ExternalLink, PlayCircle } from 'lucide-react'
import { audiences, canApply, countdown, dateLabel, fitsGrade, formats, gradesLabel, modes, rangeLabel, scopes, sortItems, status, statusLabels, today, types } from './data'
import type { Opp } from './data'
import { download, makeIcs } from './ics'
import { useApp } from './state'
import { CatalogGate, Empty, OppList, SaveButton, TypeMark, useTitle } from './ui'

function Timeline({ o }: { o: Opp }) {
  const now = today()
  const steps = [
    o.opens && { date: o.opens, label: 'Відкриття реєстрації' },
    o.deadline && { date: o.deadline, label: o.type === 'course' ? 'Останній день запису' : 'Дедлайн заявки' },
    o.start && { date: o.start, end: o.end, label: o.type === 'webinar' ? 'Ефір' : o.type === 'course' ? 'Старт курсу' : 'Проведення' },
    !o.start && o.end && { date: o.end, label: 'Завершення' },
  ].filter(Boolean).sort((a, b) => (a as { date: string }).date.localeCompare((b as { date: string }).date)) as { date: string; end?: string; label: string }[]
  if (!steps.length) return null
  return <ol className="timeline">
    {steps.map(s => <li key={s.label} className={(s.end ?? s.date) < now ? 'is-past' : undefined}>
      <span className="timeline-date">{s.end && s.end !== s.date ? rangeLabel(s.date, s.end) : dateLabel(s.date, true)}</span>
      <span className="timeline-label">{s.label}</span>
    </li>)}
  </ol>
}

export function DetailsPage() {
  const { id } = useParams()
  const { byId, opportunities, sources, grade } = useApp()
  const o = byId.get(id ?? '')
  useTitle(o?.title ?? 'Не знайдено')
  if (!o) return <CatalogGate><div className="wrap"><Empty title="Такого запису немає"><p>Можливо, подія вже завершилася і зникла з каталогу.</p><Link to="/catalog">Перейти до каталогу</Link></Empty></div></CatalogGate>

  const source = sources.find(s => s.id === o.source)
  const state = status(o)
  const apply = canApply(o)
  const left = countdown(o)
  const facts: [string, string][] = ([
    ['Для кого', audiences[o.audience]],
    ['Класи', gradesLabel(o)],
    ['Формат', o.format ? formats[o.format] + (o.location ? `, ${o.location}` : '') : ''],
    ['Рівень', scopes[o.scope]],
    ['Регіони', o.regions?.join(', ') ?? ''],
    ['Вартість', o.cost === 'free' ? 'Безкоштовно' : o.cost === 'paid' ? (o.price ?? 'Платно') : 'Уточнюй в організатора'],
    ['Призи', o.prize ?? ''],
    ['Мова', o.language ?? ''],
    ['Складність', o.level ?? ''],
    ['Хто подає заявку', o.applicationMode ? modes[o.applicationMode] : ''],
  ] as [string, string][]).filter(([, v]) => v)
  const calendarDay = o.deadline ?? o.start
  const related = sortItems(opportunities.filter(x => x.id !== o.id && x.type === o.type && status(x) !== 'closed' && x.tags.some(t => o.tags.includes(t))), 'smart').slice(0, 4)

  return <CatalogGate>
    <article className="wrap details">
      <Link className="back" to={`/catalog?type=${o.type}`}>{types[o.type].many}</Link>
      <div className="details-grid">
        <div className="sheet details-main">
          <p className="row-kicker"><TypeMark type={o.type} /><span className={`status status-${state}`}>{statusLabels[state]}</span></p>
          <h1>{o.title}</h1>
          <p className="details-org">{o.organizer}</p>
          {o.image && <img className="details-image" src={o.image} alt="" loading="lazy" referrerPolicy="no-referrer" onError={e => { e.currentTarget.hidden = true }} />}
          {o.description && <p className="details-desc">{o.description}</p>}
          {(apply || left) && <div className="mobile-cta">
            {left && <p className="countdown">{left}</p>}
            {apply && <a className="button" href={o.registration} target="_blank" rel="noreferrer">{o.type === 'course' ? 'Почати навчання' : o.type === 'webinar' ? 'Зареєструватися' : 'Подати заявку'}<ExternalLink size={16} aria-hidden /></a>}
          </div>}
          {o.eligibility && <p className="note">{o.eligibility}</p>}
          {!fitsGrade(o, grade) && <p className="note note-warn">Умови участі не збігаються з твоїм класом ({grade}).</p>}
          {o.variants?.length ? <section className="variants">
            <h2>{o.type === 'course' ? 'Обери клас' : 'Предмети'}</h2>
            <ul>{o.variants.map(v => <li key={v.label}>{v.url ? <a href={v.url} target="_blank" rel="noreferrer">{v.label}</a> : <span>{v.label}</span>}
              {v.grades && !v.label.includes('клас') && <small>{v.grades[0] === v.grades[1] ? `${v.grades[0]} кл.` : `${v.grades[0]}–${v.grades[1]} кл.`}</small>}</li>)}</ul>
          </section> : null}
          {o.applicationSteps?.length ? <section className="steps"><h2>Як податися</h2><ol>{o.applicationSteps.map(s => <li key={s}>{s}</li>)}</ol></section> : null}
          {o.tags.length > 0 && <ul className="tags">{o.tags.map(t => <li key={t}><Link to={`/catalog?topic=${encodeURIComponent(t)}`}>{t}</Link></li>)}</ul>}
        </div>
        <aside className="details-side">
          <div className="sheet side-card">
            <Timeline o={o} />
            {left && <p className="countdown">{left}</p>}
            <div className="actions">
              {apply && <a className="button" href={o.registration} target="_blank" rel="noreferrer">{o.type === 'course' ? 'Почати навчання' : o.type === 'webinar' ? 'Зареєструватися' : 'Подати заявку'}<ExternalLink size={16} aria-hidden /></a>}
              {(!apply || o.registration !== o.url) && <a className={apply ? 'outline' : 'button'} href={o.url} target="_blank" rel="noreferrer">Сторінка організатора<ExternalLink size={16} aria-hidden /></a>}
              {o.video && <a className="outline" href={o.video} target="_blank" rel="noreferrer"><PlayCircle size={17} aria-hidden />Відео на YouTube</a>}
              <SaveButton o={o} large />
              {calendarDay && state !== 'closed' && <button type="button" className="outline" onClick={() => download(`${o.id}.ics`, makeIcs(o.id, (o.deadline ? 'Дедлайн: ' : '') + o.title, calendarDay, o.url), 'text/calendar')}>
                <CalendarPlus size={17} aria-hidden />Додати в календар</button>}
            </div>
          </div>
          <dl className="sheet facts-table">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          <p className="provenance">
            {o.via ? 'Запис знайдено автоматично в оголошенні організатора. Перевір дати й умови на офіційній сторінці. ' : ''}
            Перевірено {dateLabel(o.checked, true)}{source ? <>, джерело: <a href={source.url} target="_blank" rel="noreferrer">{source.name}</a></> : null}.
          </p>
        </aside>
      </div>
      {related.length > 0 && <section className="shelf"><div className="shelf-head"><div><h2>Схоже</h2></div></div><div className="sheet"><OppList items={related} /></div></section>}
    </article>
  </CatalogGate>
}
