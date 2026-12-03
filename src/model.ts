export const categories = {
  olympiad:'Олімпіади', tech:'Технології та IT', science:'Наука та інженерія', creative:'Творчість',
  finance:'Гранти й стипендії', program:'Освітні програми', international:'Міжнародний обмін', initiative:'Молодіжні ініціативи',
} as const
export type Category = keyof typeof categories
export const formats = { online:'Онлайн', offline:'Офлайн', hybrid:'Змішаний' } as const
export const scopes = { regional:'Регіональний', national:'Всеукраїнський', global:'Міжнародний' } as const
export const costs = { free:'Безкоштовно', paid:'Платно' } as const
export const statuses = { open:'Відкрита реєстрація', ongoing:'Доступно постійно', upcoming:'Незабаром', closed:'Реєстрацію завершено', unknown:'Уточніть реєстрацію' } as const
export const regions = ['АР Крим','Вінницька','Волинська','Дніпропетровська','Донецька','Житомирська','Закарпатська','Запорізька','Івано-Франківська','Київська','Кіровоградська','Луганська','Львівська','Миколаївська','Одеська','Полтавська','Рівненська','Сумська','Тернопільська','Харківська','Херсонська','Хмельницька','Черкаська','Чернівецька','Чернігівська','м. Київ','м. Севастополь','За кордоном']
export const topics = ['Математика','Інформатика','Програмування','Штучний інтелект','Робототехніка','Інженерія','Фізика','Астрономія','Біологія','Хімія','Екологія','Географія','Історія','Українська мова','Література','Мистецтво','Англійська мова','Підприємництво','Волонтерство','Міжнародний обмін']
export const skillOptions = ['Python','Scratch','Веброзробка','Аналіз даних','Робота в команді','Дослідження','Публічні виступи','Написання текстів','Дизайн']
export const goals = ['Вивчати нове','Позмагатися','Створити проєкт','Знайти команду','Отримати стипендію','Навчатися за кордоном']
export const levels = ['Початковий','Середній','Просунутий']
export const english = ['A1','A2','B1','B2','C1','C2']
export type Profile = { age:number; grade:number; region:string; subjects:string[]; interests:string[]; skills:string[]; level:string; english:string; format:string; paid:string; goals:string[] }
export const blankProfile: Profile = { age:0,grade:0,region:'',subjects:[],interests:[],skills:[],level:'',english:'',format:'any',paid:'any',goals:[] }
export type Opp = {
  id:string; title:string; organizer:string; description:string; category:Category; tags:string[]; skills?:string[]; goals?:string[]; level?:string;
  age?:[number,number]; grades?:[number,number]; regions?:string[]; eligibility?:string; unrestricted?:boolean; language?:string; minEnglish?:string;
  format?:keyof typeof formats; scope:keyof typeof scopes; cost?:keyof typeof costs; price?:string;
  deadline?:string; start?:string; end?:string; opens?:string; registration?:string; state?:'ongoing'|'closed'|'upcoming'|'open';
  stages?:string[]; url:string; source:string; checked:string; added:string;
  kind?:'olympiad'|'course'|'other'; video?:string; gradeOptions?:number[]; series?:string
  activity?:'hackathon'|'webinar'
  applicationMode?:'individual'|'team'|'school'|'either'; applicationSteps?:string[]
}
export type Source = {id:string; name:string; url:string; kind:string; description:string; adapter?:string; discovery?:string; reviewed?:string; state?:string; updated?:string; count?:number; attempt?:string; monitor?:boolean; youtube?:string; youtubeSearch?:boolean; check_courses?:boolean}
export const today = () => new Intl.DateTimeFormat('sv-SE',{ timeZone:'Europe/Kyiv',year:'numeric',month:'2-digit',day:'2-digit' }).format(new Date())
export const dayOffset = (iso:string,offset:number) => new Date(Date.parse(iso+'T12:00:00Z') + offset*86400000).toISOString().slice(0,10)
export function dateLabel(iso?:string, year=false) {
  return iso ? new Intl.DateTimeFormat('uk-UA', { day:'numeric', month:'short', ...(year ? {year:'numeric'} : {}), timeZone:'UTC' }).format(new Date(iso+'T12:00:00Z')) : 'Не вказано'
}
export function catalogUpdateLabel(timestamp?:string, date?:string) {
  const instant=timestamp?new Date(timestamp):null
  if(instant&&Number.isFinite(instant.getTime())){
    const options={dateStyle:'long',timeStyle:'short',timeZone:'Europe/Kyiv'} as const
    return new Intl.DateTimeFormat('uk-UA',options).format(instant)+' за Києвом'
  }
  return date?dateLabel(date,true):null
}
export function status(o:Opp, date=today()):keyof typeof statuses {
  if(o.state==='closed'||(o.deadline&&o.deadline<date)||(o.end&&o.end<date)) return 'closed'
  if(o.opens&&o.opens>date) return 'upcoming'
  if(o.state==='upcoming'&&(!o.start||o.start>date)) return 'upcoming'
  if(o.state==='ongoing'&&o.start) return o.start>date?'upcoming':'open'
  if(o.state==='ongoing') return 'ongoing'
  if(o.deadline || o.state==='open') return 'open'
  return o.state ?? 'unknown'
}
export function canApply(o:Opp,date=today()){
  const enrollment=status(o,date)
  return Boolean(o.registration&&(enrollment==='open'||enrollment==='ongoing'))
}
export const applicationModes={individual:'Індивідуальна заявка',team:'Заявка команди',school:'Подає школа або вчитель',either:'Самостійно або через школу'} as const
export function rangeLabel(range?:[number,number], suffix='') {
  return range ? (range[0]===range[1] ? String(range[0]) : range.join('–'))+suffix : 'Не вказано'
}
const normalize = (value:string) => value.toLowerCase().replace(/[’‘ʼ']/g,'').normalize('NFC')
export function matchesQuery(o:Opp,q:string) {
  const initials=o.organizer.match(/[\p{L}\p{N}]+/gu)?.filter(word=>!['in','of','the','and'].includes(word.toLowerCase())).map(word=>word[0]).join('')
  const source=o.url.replace(/^https?:\/\//,'').split('/')[0]
  const aliases=o.tags.flatMap(tag=>searchAliases[tag]??[])
  const organizerAlias=o.source==='waterloo'?'Ватерлоо':o.source==='kpi'?'КПІ KPI':''
  const contestAliases=o.kind==='olympiad'||o.category==='olympiad'?'олимпиада olympiad contest':''
  const activityAliases=o.activity==='hackathon'?'хакатон hackathon':o.activity==='webinar'?'вебінар вебинар webinar майстер-клас':''
  const haystack=normalize([o.title,o.organizer,initials,organizerAlias,source,o.description,o.eligibility,o.video,contestAliases,activityAliases,categories[o.category],...o.tags,...aliases].join(' '))
  return normalize(q.trim()).split(/\s+/).every(word=>haystack.includes(word))
}
const searchAliases:Record<string,string[]>={'Програмування':['it','іт','coding','code','программирование'],'Інформатика':['it','іт','informatics','computer science','информатика'],'Штучний інтелект':['ai','ші','artificial intelligence'],'Математика':['math','математика','математичний'],'Фізика':['physics','физика'],'Англійська мова':['english','английский']}
export function sortOpportunities(items:Opp[], sort:string) {
  return [...items].sort((a,b)=>{
    const deadline = () => (a.deadline??'9999').localeCompare(b.deadline??'9999') || a.title.localeCompare(b.title,'uk')
    if(sort==='deadline') return deadline()
    if(sort==='title') return a.title.localeCompare(b.title,'uk')
    if(sort==='new') return b.added.localeCompare(a.added) || deadline()
    return ['open','ongoing','upcoming','unknown','closed'].indexOf(status(a))-['open','ongoing','upcoming','unknown','closed'].indexOf(status(b)) || deadline()
  })
}
