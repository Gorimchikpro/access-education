export type Type = 'olympiad' | 'contest' | 'hackathon' | 'course' | 'webinar' | 'program'
export type Audience = 'school' | 'student' | 'adult' | 'all'
export type Variant = { label: string; url?: string; grades?: [number, number] }
export type Opp = {
  id: string; title: string; organizer: string; description?: string; url: string; source: string
  type: Type; audience: Audience; scope: 'regional' | 'national' | 'global'; category?: string; tags: string[]
  format?: 'online' | 'offline' | 'hybrid'; location?: string; regions?: string[]
  cost?: 'free' | 'paid'; price?: string; prize?: string; level?: string; language?: string
  opens?: string; deadline?: string; start?: string; end?: string; state?: 'open' | 'closed' | 'ongoing' | 'upcoming'
  registration?: string; applicationMode?: 'individual' | 'team' | 'school' | 'either'; applicationSteps?: string[]
  eligibility?: string; grades?: [number, number]; gradeOptions?: number[]; age?: [number, number]
  image?: string; video?: string; series?: string; variants?: Variant[]; participants?: number
  checked: string; added: string; discovered?: boolean; via?: 'auto' | 'ai'
}
export type Source = { id: string; name: string; url: string; kind?: string; description?: string; state?: string; updated?: string; count?: number; collect?: unknown[] }
export type Catalog = { opportunities: Opp[]; sources: Source[]; refreshed?: string; updatedAt?: string }

export const types: Record<Type, { one: string; many: string }> = {
  olympiad: { one: 'Олімпіада', many: 'Олімпіади' },
  contest: { one: 'Конкурс', many: 'Конкурси й турніри' },
  hackathon: { one: 'Хакатон', many: 'Хакатони' },
  course: { one: 'Курс', many: 'Курси' },
  webinar: { one: 'Вебінар', many: 'Вебінари' },
  program: { one: 'Програма', many: 'Програми й стипендії' },
}
export const typeOrder: Type[] = ['olympiad', 'contest', 'hackathon', 'course', 'webinar', 'program']
export const audiences: Record<Audience, string> = { school: 'Школярам', student: 'Студентам', adult: 'Від 18 років', all: 'Усім охочим' }
export const formats = { online: 'Онлайн', offline: 'Наживо', hybrid: 'Онлайн і наживо' } as const
export const scopes = { regional: 'Регіональний рівень', national: 'Україна', global: 'Міжнародний рівень' } as const
export const modes = { individual: 'Подаєшся сам', team: 'Подається команда', school: 'Реєструє школа або вчитель', either: 'Сам або через школу' } as const

const KYIV = 'Europe/Kyiv'
export const today = () => new Intl.DateTimeFormat('sv-SE', { timeZone: KYIV, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date())
const day = (iso: string) => Date.parse(iso + 'T12:00:00Z')
export const daysBetween = (from: string, to: string) => Math.round((day(to) - day(from)) / 86400000)
export const addDays = (iso: string, n: number) => new Date(day(iso) + n * 86400000).toISOString().slice(0, 10)

export function plural(n: number, one: string, few: string, many: string) {
  const a = Math.abs(n) % 100, b = a % 10
  if (a > 10 && a < 20) return many
  if (b === 1) return one
  if (b >= 2 && b <= 4) return few
  return many
}
export function dateLabel(iso?: string, withYear = false) {
  if (!iso) return ''
  return new Intl.DateTimeFormat('uk-UA', { day: 'numeric', month: 'long', ...(withYear ? { year: 'numeric' } : {}), timeZone: 'UTC' }).format(new Date(day(iso)))
}
export function monthShort(iso: string) {
  return new Intl.DateTimeFormat('uk-UA', { month: 'short', timeZone: 'UTC' }).format(new Date(day(iso))).replace('.', '')
}
export function rangeLabel(a?: string, b?: string) {
  if (!a) return dateLabel(b, true)
  if (!b || a === b) return dateLabel(a, true)
  const sameYear = a.slice(0, 4) === b.slice(0, 4)
  return `${dateLabel(a, !sameYear)} – ${dateLabel(b, true)}`
}
export function gradesLabel(o: Opp) {
  if (o.grades) return o.grades[0] === o.grades[1] ? `${o.grades[0]} клас` : `${o.grades[0]}–${o.grades[1]} класи`
  if (o.gradeOptions?.length) {
    const g = o.gradeOptions
    const continuous = g.every((v, i) => i === 0 || v === g[i - 1] + 1)
    return continuous && g.length > 1 ? `${g[0]}–${g[g.length - 1]} класи` : `${g.join(', ')} ${g.length > 1 ? 'класи' : 'клас'}`
  }
  if (o.age) return `${o.age[0]}–${o.age[1]} років`
  return ''
}

export type Status = 'open' | 'upcoming' | 'tba' | 'ongoing' | 'closed'
export function status(o: Opp, now = today()): Status {
  const last = o.end ?? o.deadline
  // Registration that has closed counts as closed even if the event itself is still ahead.
  if (o.state === 'closed' || (o.deadline && o.deadline < now) || (last && last < now)) return 'closed'
  if (o.opens && o.opens > now) return 'upcoming'
  if (o.start && o.start > now && !o.deadline) return 'upcoming'
  // Olympiads, contests and hackathons always have dates; without them the organiser has not announced them yet.
  if (!o.deadline && !o.start && !o.end) return ['olympiad', 'contest', 'hackathon'].includes(o.type) ? 'tba' : 'ongoing'
  if (o.type === 'course' && !o.deadline && (!o.start || o.start <= now)) return 'ongoing'
  return 'open'
}
export const statusLabels: Record<Status, string> = { open: 'Можна податися', upcoming: 'Незабаром', tba: 'Дати уточнюються', ongoing: 'Доступно будь-коли', closed: 'Завершено' }

/** The one date that matters most right now, shown in the notebook margin. */
export function keyDate(o: Opp, now = today()): { date: string; label: string } | null {
  if (o.opens && o.opens > now) return { date: o.opens, label: 'старт реєстрації' }
  if (o.deadline && o.deadline >= now) return { date: o.deadline, label: 'дедлайн' }
  if (o.start && o.start >= now) return { date: o.start, label: o.type === 'webinar' ? 'ефір' : 'початок' }
  if (o.end && o.end >= now && o.type !== 'course') return { date: o.end, label: 'до' }
  return null
}
export function countdown(o: Opp, now = today()) {
  const key = keyDate(o, now)
  if (!key || key.label !== 'дедлайн') return ''
  const n = daysBetween(now, key.date)
  if (n === 0) return 'Останній день'
  if (n === 1) return 'Залишився 1 день'
  return `${plural(n, 'Залишився', 'Залишилося', 'Залишилося')} ${n} ${plural(n, 'день', 'дні', 'днів')}`
}
export const canApply = (o: Opp, now = today()) => Boolean(o.registration) && ['open', 'ongoing'].includes(status(o, now))

const normalize = (value: string) => value.toLowerCase().normalize('NFC').replace(/[’‘ʼ'`]/g, '').replace(/ё/g, 'е')
const aliases: Record<string, string> = {
  'Програмування': 'it іт coding code programming программирование',
  'Інформатика': 'it іт informatics computer science информатика',
  'Штучний інтелект': 'ai ші ml artificial intelligence',
  'Математика': 'math математика',
  'Фізика': 'physics физика',
  'Англійська мова': 'english английский',
}
const typeAliases: Record<Type, string> = {
  olympiad: 'олімпіада олимпиада olympiad', contest: 'конкурс турнір contest competition', hackathon: 'хакатон hackathon',
  course: 'курс course навчання', webinar: 'вебінар вебинар webinar лекція', program: 'програма стипендія грант program',
}
const haystacks = new WeakMap<Opp, string>()
function haystack(o: Opp) {
  let text = haystacks.get(o)
  if (!text) {
    text = normalize([o.title, o.organizer, o.description, o.location, o.series, typeAliases[o.type], ...o.tags,
      ...o.tags.map(t => aliases[t] ?? ''), ...(o.variants ?? []).map(v => v.label), o.url.replace(/^https:\/\//, '').split('/')[0]].join(' '))
    haystacks.set(o, text)
  }
  return text
}
export function matches(o: Opp, query: string) {
  const words = normalize(query.trim()).split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const text = haystack(o)
  return words.every(w => text.includes(w))
}
export function fitsGrade(o: Opp, grade: number) {
  if (!grade) return true
  if (o.grades) return o.grades[0] <= grade && grade <= o.grades[1]
  if (o.gradeOptions) return o.gradeOptions.includes(grade)
  if (o.age) return o.age[0] <= grade + 7 && grade + 6 <= o.age[1]
  return o.audience !== 'student' && o.audience !== 'adult'
}

/** Students also see 18+ events; everyone sees events open to all. */
export function forAudience(o: Opp, audience: Audience) {
  if (o.audience === audience || (audience !== 'all' && o.audience === 'all')) return true
  return audience === 'student' && o.audience === 'adult'
}

export type Filters = {
  q: string; types: Type[]; audience: Audience | ''; format: '' | 'online' | 'offline'; scope: '' | 'ukraine' | 'global'
  free: boolean; topic: string; grade: number; open: boolean; past: boolean; sort: 'smart' | 'new' | 'date'
}
export const emptyFilters: Filters = { q: '', types: [], audience: '', format: '', scope: '', free: false, topic: '', grade: 0, open: false, past: false, sort: 'smart' }

export function readFilters(params: URLSearchParams, grade = 0): Filters {
  const typeList = (params.get('type') ?? '').split(',').filter((t): t is Type => t in types)
  const pick = <T extends string>(key: string, allowed: readonly T[]) => (allowed.includes(params.get(key) as T) ? params.get(key) as T : '' as T)
  return {
    q: params.get('q') ?? '', types: typeList, audience: pick('for', ['school', 'student', 'all'] as const),
    format: pick('format', ['online', 'offline'] as const), scope: pick('scope', ['ukraine', 'global'] as const),
    free: params.get('free') === '1', topic: params.get('topic') ?? '', grade: Number(params.get('grade') ?? grade) || 0,
    open: params.get('open') === '1', past: params.get('past') === '1',
    sort: (['new', 'date'] as const).find(s => s === params.get('sort')) ?? 'smart',
  }
}
export function writeFilters(f: Filters) {
  const p = new URLSearchParams()
  if (f.q) p.set('q', f.q)
  if (f.types.length) p.set('type', f.types.join(','))
  if (f.audience) p.set('for', f.audience)
  if (f.format) p.set('format', f.format)
  if (f.scope) p.set('scope', f.scope)
  if (f.free) p.set('free', '1')
  if (f.topic) p.set('topic', f.topic)
  if (f.grade) p.set('grade', String(f.grade))
  if (f.open) p.set('open', '1')
  if (f.past) p.set('past', '1')
  if (f.sort !== 'smart') p.set('sort', f.sort)
  return p
}
export function activeCount(f: Filters) {
  return [f.types.length > 0, f.audience, f.format, f.scope, f.free, f.topic, f.grade, f.open, f.past].filter(Boolean).length
}

export function applyFilters(items: Opp[], f: Filters, now = today()) {
  return items.filter(o => {
    const s = status(o, now)
    if (!f.past && s === 'closed') return false
    if (f.types.length && !f.types.includes(o.type)) return false
    if (f.audience && !forAudience(o, f.audience)) return false
    if (f.format === 'online' && o.format === 'offline') return false
    if (f.format === 'offline' && (o.format ?? 'online') === 'online') return false
    if (f.scope === 'ukraine' && o.scope === 'global') return false
    if (f.scope === 'global' && o.scope !== 'global') return false
    if (f.free && o.cost !== 'free') return false
    if (f.topic && !o.tags.includes(f.topic)) return false
    if (f.grade && !fitsGrade(o, f.grade)) return false
    if (f.open && !canApply(o, now)) return false
    return matches(o, f.q)
  })
}

const rank: Record<Status, number> = { open: 0, upcoming: 1, tba: 2, ongoing: 3, closed: 4 }
/** 0: Ukrainian or hand-picked, 1: found automatically abroad, 2: adults only. */
export const relevance = (o: Opp) => o.audience === 'adult' ? 2 : o.scope === 'global' && o.discovered ? 1 : 0
export function sortItems(items: Opp[], sort: Filters['sort'], now = today()) {
  const when = (o: Opp) => keyDate(o, now)?.date ?? '9999'
  return [...items].sort((a, b) => {
    if (sort === 'new') return b.added.localeCompare(a.added) || when(a).localeCompare(when(b))
    if (sort === 'date') return when(a).localeCompare(when(b)) || a.title.localeCompare(b.title, 'uk')
    // smart: past last, then what suits a Ukrainian pupil, then things you can act on soon, curated before discovered
    const sa = status(a, now), sb = status(b, now)
    return Number(sa === 'closed') - Number(sb === 'closed') || relevance(a) - relevance(b) || rank[sa] - rank[sb] || when(a).localeCompare(when(b)) ||
      Number(Boolean(a.discovered)) - Number(Boolean(b.discovered)) || a.title.localeCompare(b.title, 'uk')
  })
}

export function topicCounts(items: Opp[]) {
  const counts = new Map<string, number>()
  for (const o of items) for (const t of o.tags) counts.set(t, (counts.get(t) ?? 0) + 1)
  return [...counts.entries()].sort((a, b) => b[1] - a[1])
}
