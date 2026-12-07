import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Search } from 'lucide-react'
import { addDays, canApply, fitsGrade, keyDate, plural, sortItems, status, today, typeOrder, types } from './data'
import type { Opp, Type } from './data'
import { useApp } from './state'
import { CatalogGate, MarginDate, OppList, TypeMark, useTitle } from './ui'

function Section({ title, note, link, linkLabel, items }: { title: string; note: string; link: string; linkLabel: string; items: Opp[] }) {
  if (!items.length) return null
  return <section className="wrap shelf">
    <div className="shelf-head">
      <div><h2>{title}</h2><p>{note}</p></div>
      <Link className="text-link" to={link}>{linkLabel}</Link>
    </div>
    <div className="sheet"><OppList items={items} /></div>
  </section>
}

export function Home() {
  useTitle('')
  const { opportunities, sources, grade } = useApp()
  const active = sources.filter(s => (s.count ?? 0) > 0).length
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const now = today()
  const live = useMemo(() => opportunities.filter(o => status(o, now) !== 'closed'), [opportunities, now])
  const counts = useMemo(() => {
    const map = new Map<Type, number>()
    for (const o of live) map.set(o.type, (map.get(o.type) ?? 0) + 1)
    return map
  }, [live])
  const week = addDays(now, 7)
  const soon = useMemo(() => {
    const dated = sortItems(live.filter(o => { const k = keyDate(o, now); return k?.label === 'дедлайн' && k.date <= addDays(now, 14) && o.audience !== 'adult' && fitsGrade(o, grade) }), 'date', now)
    // Keep room for Ukrainian deadlines: international hackathon listings would otherwise fill the whole list.
    let global = 0
    return dated.filter(o => o.scope !== 'global' || ++global <= 3)
  }, [live, now, grade])
  const sections = useMemo(() => {
    const dated = (list: Opp[]) => sortItems(list, 'smart', now)
    return {
      hackathons: dated(live.filter(o => o.type === 'hackathon' && canApply(o, now) && fitsGrade(o, grade))),
      olympiads: dated(live.filter(o => (o.type === 'olympiad' || o.type === 'contest') && o.audience === 'school' && fitsGrade(o, grade))),
      courses: sortItems(live.filter(o => o.type === 'course' && o.cost === 'free' && o.language === 'Українська' && fitsGrade(o, grade) && !o.discovered), 'smart', now)
        .concat(live.filter(o => o.type === 'course' && o.cost === 'free' && o.language === 'Українська' && o.discovered && o.image)),
      fresh: sortItems(live.filter(o => o.added >= addDays(now, -7) && o.type !== 'course' && o.audience !== 'adult'), 'new', now),
    }
  }, [live, now, grade])

  return <CatalogGate>
    <section className="hero">
      <div className="wrap hero-grid">
        <div className="hero-copy">
          <h1>Олімпіади, хакатони й курси, на які ще можна встигнути</h1>
          <p className="lede">{live.length} {plural(live.length, 'можливість', 'можливості', 'можливостей')} для школярів і студентів з України та світу. Каталог щодня оновлюється з {active} {plural(active, 'джерела', 'джерел', 'джерел')}.</p>
          <form className="hero-search" role="search" onSubmit={e => { e.preventDefault(); navigate('/catalog' + (query.trim() ? '?q=' + encodeURIComponent(query.trim()) : '')) }}>
            <Search size={20} aria-hidden />
            <input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Математика, AI, Python, Київ…" aria-label="Пошук у каталозі" />
            <button className="button" type="submit">Знайти</button>
          </form>
          <ul className="type-links" aria-label="Типи можливостей">
            {typeOrder.filter(t => counts.get(t)).map(t => <li key={t}><Link to={`/catalog?type=${t}`}><TypeMark type={t} /><span>{counts.get(t)}</span></Link></li>)}
          </ul>
        </div>
        <aside className="sheet deadlines" aria-labelledby="soon-title">
          <h2 id="soon-title">Дедлайни найближчих двох тижнів</h2>
          {soon.length ? <ol className="deadline-list">
            {soon.slice(0, 7).map(o => <li key={o.id} className={keyDate(o, now)!.date <= week ? 'is-this-week' : undefined}>
              <MarginDate o={o} />
              <div><Link to={`/o/${o.id}`}>{o.title}</Link><span className="deadline-meta"><TypeMark type={o.type} />{o.organizer}</span></div>
            </li>)}
          </ol> : <p className="state-note">Найближчим часом дедлайнів немає. Подивись курси, вони доступні будь-коли.</p>}
          <Link className="text-link" to="/catalog?sort=date&open=1">Усі відкриті реєстрації</Link>
        </aside>
      </div>
    </section>
    <Section title="Хакатони з відкритою реєстрацією" note="Онлайн і в Україні: від шкільних game jam до міжнародних AI-челенджів." link="/catalog?type=hackathon" linkLabel="Усі хакатони" items={sections.hackathons.slice(0, 6)} />
    <Section title="Олімпіади й конкурси для школярів" note={grade ? `Підібрано для ${grade} класу.` : 'Предметні олімпіади, турніри та конкурси МАН.'} link="/catalog?type=olympiad,contest&for=school" linkLabel="Усі олімпіади" items={sections.olympiads.slice(0, 6)} />
    <Section title="Безкоштовні курси українською" note="Можна почати сьогодні й навчатися у власному темпі." link="/catalog?type=course&free=1" linkLabel="Усі курси" items={sections.courses.slice(0, 6)} />
    <Section title="Нове за тиждень" note="Що з’явилося в каталозі за останні сім днів." link="/catalog?sort=new" linkLabel="Усе нове" items={sections.fresh.slice(0, 6)} />
  </CatalogGate>
}
