import { test } from 'node:test'
import assert from 'node:assert/strict'
import { applyFilters, countdown, emptyFilters, fitsGrade, keyDate, matches, plural, readFilters, sortItems, status, writeFilters } from '../src/data.ts'

const NOW = '2026-12-07'
const base = { title: 'Олімпіада з математики', organizer: 'МАН', url: 'https://man.gov.ua/x', source: 'man', tags: ['Математика'], audience: 'school', scope: 'national', checked: NOW, added: NOW }
const item = (fields) => ({ ...base, id: fields.id ?? fields.title ?? 'x', type: 'olympiad', ...fields })

test('status: passed deadline closes registration even before the event', () => {
  assert.equal(status(item({ deadline: '2026-12-01', start: '2027-01-10' }), NOW), 'closed')
  assert.equal(status(item({ deadline: '2026-12-20' }), NOW), 'open')
  assert.equal(status(item({ opens: '2027-01-01', deadline: '2027-02-01' }), NOW), 'upcoming')
  assert.equal(status(item({ type: 'course' }), NOW), 'ongoing')
  assert.equal(status(item({}), NOW), 'tba')
  assert.equal(status(item({ type: 'program' }), NOW), 'ongoing')
  assert.equal(status(item({ state: 'closed', deadline: '2027-01-01' }), NOW), 'closed')
})

test('keyDate picks the next date that matters', () => {
  assert.deepEqual(keyDate(item({ opens: '2027-01-01', deadline: '2027-02-01' }), NOW), { date: '2027-01-01', label: 'старт реєстрації' })
  assert.deepEqual(keyDate(item({ deadline: '2026-12-10', start: '2027-01-01' }), NOW), { date: '2026-12-10', label: 'дедлайн' })
  assert.deepEqual(keyDate(item({ type: 'webinar', start: '2026-12-09' }), NOW), { date: '2026-12-09', label: 'ефір' })
  assert.equal(keyDate(item({ type: 'course' }), NOW), null)
})

test('countdown uses Ukrainian plural forms', () => {
  assert.equal(countdown(item({ deadline: NOW }), NOW), 'Останній день')
  assert.equal(countdown(item({ deadline: '2026-12-08' }), NOW), 'Залишився 1 день')
  assert.equal(countdown(item({ deadline: '2026-12-10' }), NOW), 'Залишилося 3 дні')
  assert.equal(countdown(item({ deadline: '2026-12-19' }), NOW), 'Залишилося 12 днів')
  assert.equal(plural(21, 'a', 'b', 'c'), 'a')
  assert.equal(plural(112, 'a', 'b', 'c'), 'c')
})

test('search matches aliases, variants and apostrophes', () => {
  const o = item({ tags: ['Програмування'], variants: [{ label: 'Хімія' }], title: 'Обʼєднана олімпіада' })
  assert.ok(matches(o, 'python') === false)
  assert.ok(matches(o, 'coding'))
  assert.ok(matches(o, 'хімія'))
  assert.ok(matches(o, "об'єднана"))
  assert.ok(matches(o, 'man.gov.ua'))
})

test('grade fit respects ranges and audience', () => {
  assert.ok(fitsGrade(item({ grades: [8, 11] }), 9))
  assert.ok(!fitsGrade(item({ grades: [8, 11] }), 7))
  assert.ok(!fitsGrade(item({ audience: 'student' }), 10))
  assert.ok(fitsGrade(item({ audience: 'all' }), 5))
  assert.ok(!fitsGrade(item({ audience: 'adult' }), 11))
})

test('filters round-trip through the URL', () => {
  const f = { ...emptyFilters, q: 'AI', types: ['hackathon', 'contest'], audience: 'school', free: true, grade: 10, sort: 'date' }
  assert.deepEqual(readFilters(writeFilters(f)), f)
  assert.deepEqual(readFilters(new URLSearchParams('type=bogus&for=nobody&sort=weird')), emptyFilters)
})

test('applyFilters hides closed items unless asked and keeps "all" audience for school', () => {
  const rows = [item({ id: 'a', deadline: '2026-12-20' }), item({ id: 'b', deadline: '2026-11-01' }), item({ id: 'c', audience: 'all', deadline: '2026-12-30' })]
  assert.deepEqual(applyFilters(rows, { ...emptyFilters, audience: 'school' }, NOW).map(o => o.id), ['a', 'c'])
  assert.deepEqual(applyFilters(rows, { ...emptyFilters, past: true }, NOW).map(o => o.id), ['a', 'b', 'c'])
  const adult = [...rows, item({ id: 'd', audience: 'adult', deadline: '2026-12-30' })]
  assert.deepEqual(applyFilters(adult, { ...emptyFilters, audience: 'student' }, NOW).map(o => o.id), ['c', 'd'])
  assert.deepEqual(applyFilters(adult, { ...emptyFilters, audience: 'school' }, NOW).map(o => o.id), ['a', 'c'])
})

test('smart sort puts open items with the nearest date first', () => {
  const rows = [item({ id: 'later', deadline: '2027-01-20' }), item({ id: 'closed', deadline: '2026-11-01' }), item({ id: 'soon', deadline: '2026-12-09' }), item({ id: 'course', type: 'course' })]
  assert.deepEqual(sortItems(rows, 'smart', NOW).map(o => o.id), ['soon', 'later', 'course', 'closed'])
})

test('smart sort puts Ukrainian and curated items before discovered global and adult-only ones', () => {
  const rows = [item({ id: 'adult', audience: 'adult', scope: 'global', deadline: '2026-12-08' }),
    item({ id: 'found', scope: 'global', discovered: true, deadline: '2026-12-08' }),
    item({ id: 'ua', deadline: '2027-01-20' }), item({ id: 'tba' }), item({ id: 'course', type: 'course' })]
  assert.deepEqual(sortItems(rows, 'smart', NOW).map(o => o.id), ['ua', 'tba', 'course', 'found', 'adult'])
})
