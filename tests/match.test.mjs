import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {recommend} from '../src/match.ts'
import {blankProfile,canApply,matchesQuery,status} from '../src/model.ts'
import {makeIcs} from '../src/ics.ts'
import {fitsSchool,inDirection,kindOf} from '../src/directions.ts'

const data=JSON.parse(readFileSync(new URL('../public/catalog.json',import.meta.url),'utf8')).opportunities
const get=id=>{const item=data.find(x=>x.id===id);assert.ok(item,id);return item}
const asOf='2026-12-02'
const profile={...blankProfile,age:14,grade:8,region:'Київська',interests:['Програмування','Інформатика'],goals:['Вивчати нове'],format:'online'}
test('mandatory rules: independently labelled pairs from the official catalog',()=>{
  const cases=[
    ['krok-do-znan-2027',8,3,asOf,true],['krok-do-znan-2027',17,11,'2026-12-31',true],
    ['krok-do-znan-2027',18,10,asOf,false],['krok-do-znan-2027',9,2,asOf,false],
    ['krok-do-znan-2027',14,8,'2027-01-01',false],['nss-space-settlement-2027',17,11,asOf,true],
    ['nss-space-settlement-2027',16,10,'2027-02-16',false],['kangaroo-national-2026',11,6,'2026-12-11',true],
    ['kangaroo-national-2026',14,8,'2026-12-11',false],['technovation-2027',19,11,asOf,false],
    ['teens-in-ai',12,7,asOf,false],['uoai-2027',15,9,asOf,false],
  ]
  for(const [id,age,grade,date,expected] of cases) {
    assert.equal(recommend(get(id),{...profile,age,grade},date).eligible,expected,id+' / '+age+' / '+grade)
  }
})
test('real-course comparison gives a higher and reproducible rank for a related profile',()=>{
  const relevant=recommend(get('cs50'),profile,asOf)
  const other=recommend(get('cs50'),{...profile,interests:['Мистецтво'],goals:[]},asOf)
  assert.equal(relevant.score,100)
  assert.ok(other.score<relevant.score)
  assert.deepEqual(recommend(get('cs50'),profile,asOf),relevant)
  assert.ok(relevant.reasons.some(reason=>reason.includes('Інформатика')))
})
test('unknown criteria warn; regional and language requirements reject independently',()=>{
  const record=get('nss-space-settlement-2027')
  assert.ok(recommend(record,profile,asOf).warnings.length)
  assert.match(recommend({...record,regions:['Львівська']},profile,asOf).excluded[0],/Місце/)
  assert.match(recommend({...record,minEnglish:'B2'},{...profile,english:'A2'},asOf).excluded[0],/англійської/)
})
test('upcoming, participation window, and closed dates are distinct',()=>{
  const contest=get('kangaroo-national-2026')
  assert.equal(status(contest,'2026-12-10'),'upcoming')
  assert.equal(status(contest,'2026-12-11'),'open')
  assert.equal(status(contest,'2026-12-14'),'closed')
  assert.equal(status(get('olimpis-ukrainian-2027'),asOf),'upcoming')
})
test('search supports multiword queries and alternate apostrophes',()=>{
  assert.ok(matchesQuery(get('nss-space-settlement-2027'),"o'neill nss"))
  assert.ok(matchesQuery(get('cs50'),'українському програмування'))
  assert.ok(matchesQuery(get('waterloo-gauss-2027'),'Ватерлоо олимпиада'))
  assert.ok(matchesQuery(get('kpi-winter-nmt-2027'),'КПІ YouTube'))
  assert.equal(matchesQuery(get('cs50'),'екологія'),false)
})
test('calendar export encodes all-day boundaries and folds at 75 UTF-8 octets',()=>{
  const title='Дедлайн, конкурс; '+('освітня можливість '.repeat(8))
  const payload=makeIcs('test',title,'2026-12-31','https://example.org/',new Date('2026-12-02T12:34:56Z'))
  assert.match(payload,/DTSTAMP:20261202T123456Z\r\nDTSTART;VALUE=DATE:20261231\r\nDTEND;VALUE=DATE:20270101/)
  assert.ok(payload.split('\r\n').every(line=>Buffer.byteLength(line)<=75))
  assert.ok(payload.replace(/\r\n /g,'').includes('SUMMARY:Дедлайн\\, конкурс\\;'))
})

test('the short survey filters by reported grade and region and ignores age',()=>{
  const p={grade:8,region:'Київська',direction:'it'}
  assert.equal(kindOf(get('cs50')),'course')
  assert.equal(kindOf(get('kangaroo-national-2026')),'olympiad')
  assert.ok(inDirection(get('cs50'),'it'))
  assert.equal(fitsSchool(get('kangaroo-national-2026'),p),false)
  assert.equal(fitsSchool({...get('cs50'),gradeOptions:[7,9]},p),false)
  assert.equal(fitsSchool({...get('cs50'),regions:['Львівська']},p),false)
  assert.equal(fitsSchool({...get('cs50'),age:[16,18]},p),true)
})

test('open applications require an official link within the announced window',()=>{
  const item=get('naurok-dignity-2026')
  assert.equal(canApply(item,'2026-12-02'),true)
  assert.equal(canApply(item,'2026-11-15'),false)
  assert.equal(canApply(item,'2026-12-15'),false)
  assert.equal(canApply({...item,registration:undefined},'2026-12-02'),false)
  assert.equal(canApply({...item,state:'closed'},'2026-12-02'),false)
})
