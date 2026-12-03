import {useEffect,useState} from 'react'
import type {ReactNode} from 'react'
import {Link,NavLink,useLocation,useParams,useSearchParams} from 'react-router-dom'
import {Bookmark,Search,X} from 'lucide-react'
import {applicationModes,canApply,catalogUpdateLabel,dateLabel,formats,matchesQuery,rangeLabel,regions,sortOpportunities,status,statuses,today} from './model'
import type {Opp} from './model'
import {directions,emptyPreferences,fitsSchool,inDirection,kindOf} from './directions'
import type {Direction,Kind} from './directions'
import {useApp} from './state'

const options=Object.entries(directions) as [Direction,(typeof directions)[Direction]][]
const links=[['/','Олімпіади'],['/courses','Курси'],['/calendar','Календар'],['/saved','Обране']]
export function Layout({children}:{children:ReactNode}){
  const {pathname}=useLocation()
  useEffect(()=>{window.scrollTo(0,0);document.title=(links.find(([path])=>path===pathname)?.[1]??'Освітні можливості')+' · ACCESS'},[pathname])
  return <><a className="skip" href="#content" onClick={event=>{event.preventDefault();document.getElementById('content')?.focus()}}>До вмісту</a><header><div className="wrap topbar">
    <Link className="brand" to="/">ACCESS<span>.</span></Link>
    <nav aria-label="Основні розділи">{links.map(([path,label])=><NavLink key={path} to={path} end>{label}</NavLink>)}</nav>
  </div></header><main className="wrap main" id="content" tabIndex={-1}>{children}</main><footer><div className="wrap footer"><span>ACCESS</span><Link to="/sources">Джерела й оновлення</Link></div></footer></>
}
export function Empty({title,children}:{title:string;children?:ReactNode}){return <div className="empty"><h2>{title}</h2>{children}</div>}
export function CatalogState(){
  const {loading,error,retry}=useApp()
  if(loading)return <p className="notice" role="status">Завантажуємо каталог…</p>
  if(error)return <p className="notice" role="alert">Каталог недоступний. <button className="text-button" onClick={retry}>Спробувати ще раз</button></p>
  return null
}
function Survey({onClose,onApply}:{onClose:()=>void;onApply:(direction:Direction|'')=>void}){
  const {preferences,setPreferences}=useApp()
  const [draft,setDraft]=useState(preferences)
  function update<K extends keyof typeof draft>(key:K,value:(typeof draft)[K]){
    setDraft(old=>({...old,[key]:value}))
  }
  return <form className="survey" onSubmit={event=>{event.preventDefault();setPreferences(draft);onApply(draft.direction)}} aria-label="Мініанкета">
    <div className="survey-title"><h2>Що тобі показати?</h2><button className="icon-button" type="button" aria-label="Закрити анкету" onClick={onClose}><X size={17}/></button></div>
    <div className="survey-fields">
      <label>Клас<select value={draft.grade} onChange={e=>update('grade',Number(e.target.value))}><option value={0}>Усі класи</option>{Array.from({length:12},(_,i)=><option key={i} value={i+1}>{i+1} клас</option>)}</select></label>
      <label>Область проживання<select value={draft.region} onChange={e=>update('region',e.target.value)}><option value="">Усі області</option>{regions.map(r=><option key={r}>{r}</option>)}</select></label>
      <label>Напрям<select value={draft.direction} onChange={e=>update('direction',e.target.value as Direction|'')}><option value="">Усі напрями</option>{options.map(([id,d])=><option value={id} key={id}>{d.label}</option>)}</select></label>
    </div>
    <div className="survey-actions"><button className="button" type="submit">Застосувати</button><button className="text-button" type="button" onClick={()=>{setPreferences(emptyPreferences);onApply('')}}>Скинути</button></div>
  </form>
}
const contestStatus=(o:Opp)=>o.deadline&&o.deadline>=today()?'До '+dateLabel(o.deadline):o.start&&o.start>=today()?dateLabel(o.start,true):statuses[status(o)]
function BookmarkButton({o}:{o:Opp}){
  const {saved,toggle}=useApp()
  return <button className="icon-button bookmark" type="button" aria-pressed={!!saved[o.id]} aria-label={(saved[o.id]?'Видалити з обраного: ':'Зберегти: ')+o.title} onClick={()=>toggle(o.id)}><Bookmark size={19} fill={saved[o.id]?'currentColor':'none'}/></button>
}
function ResourceRow({o}:{o:Opp}){
  const course=kindOf(o)==='course'
  const apply=(!course||o.activity==='webinar')&&canApply(o)
  const grade=o.grades?rangeLabel(o.grades):o.gradeOptions?.join(', ')
  const meta=[o.organizer,o.activity==='hackathon'?'Хакатон':o.activity==='webinar'?'Вебінар':'',course&&!o.start?(o.language??''):contestStatus(o),grade&&!/клас/i.test(o.title)?grade+' кл.':'',o.cost==='free'?'Безкоштовно':'',apply&&o.applicationMode?applicationModes[o.applicationMode]:''].filter(Boolean)
  return <li className="resource">
    <div className="resource-body"><h2><Link to={'/opportunity/'+o.id}>{o.title}</Link></h2><p className="metadata">{meta.join(' · ')}</p>{!o.series&&<p className="summary">{o.description}</p>}</div>
    <div className="row-actions"><div className="row-links">
      <a className={apply?'external apply-link':'external'} href={apply?o.registration:o.url} target="_blank" rel="noreferrer">{apply?'Подати заявку':o.activity==='webinar'?'До вебінару':course?'До курсу':'Джерело'}</a>
      {o.video&&o.video!==o.url&&<a className="external video-link" href={o.video} target="_blank" rel="noreferrer">YouTube</a>}
    </div><BookmarkButton o={o}/></div>
  </li>
}
export function Listing({kind}:{kind:Kind|'saved'}){
  const {opportunities,preferences,setPreferences,saved,loading,error,refreshed,updatedAt}=useApp()
  const updateLabel=catalogUpdateLabel(updatedAt,refreshed)
  const [params,setParams]=useSearchParams()
  const query=params.get('q')??''
  const [size,setSize]=useState(30)
  const isSaved=kind==='saved'
  const course=kind==='course'
  const direction=options.find(([id])=>id===(params.get('direction')??preferences.direction))?.[0]
  const past=params.get('archive')==='1'
  const applyOnly=params.get('apply')==='1'
  const across=!isSaved&&params.get('all')==='1'
  const requestedType=params.get('type')
  const activity=requestedType==='standard'||(requestedType==='hackathon'&&(across||!course))||
    (requestedType==='webinar'&&(across||course))?requestedType:null
  const openSurvey=params.get('survey')==='1'
  function change(key:string,value:string,replace=false){
    setParams(previous=>{const next=new URLSearchParams(previous);if(value)next.set(key,value);else next.delete(key);return next},{replace,preventScrollReset:true})
    setSize(30)
  }
  const filtered=sortOpportunities(opportunities.filter(o=>{
    if(isSaved)return !!saved[o.id]&&matchesQuery(o,query)
    if(activity==='standard'&&o.activity)return false
    if((activity==='hackathon'||activity==='webinar')&&o.activity!==activity)return false
    const itemKind=kindOf(o)
    return (across?itemKind!=='other':itemKind===kind)&&matchesQuery(o,query)&&(!direction||inDirection(o,direction))&&fitsSchool(o,preferences)&&(past||status(o)!=='closed')&&(!applyOnly||itemKind==='course'||canApply(o))
  }),'active')
  const sorted=!isSaved&&!course?[...filtered.filter(o=>canApply(o)),...filtered.filter(o=>!canApply(o))]:filtered
  const series=new Set<string>()
  const first:Opp[]=[], more:Opp[]=[]
  for(const item of sorted) {
    if(!query&&!direction&&!isSaved&&item.series&&series.has(item.series))more.push(item)
    else first.push(item)
    if(item.series)series.add(item.series)
  }
  const list=[...first,...more]
  const settings=[preferences.grade?preferences.grade+' клас':'',preferences.region].filter(Boolean).join(', ')
  return <><div className="page-title"><div><h1>{across?'Пошук у каталозі':isSaved?'Обране':course?'Курси':'Олімпіади'}</h1>
    <p>{across?'Безкоштовні олімпіади, хакатони, курси й вебінари.':isSaved?'Збережені курси та змагання.':course?'Безкоштовні онлайн-курси, вебінари й відеоуроки.':'Безкоштовні шкільні олімпіади, хакатони й конкурси.'}</p></div>
    {!isSaved&&<button className="outline" type="button" aria-expanded={openSurvey} onClick={()=>change('survey',openSurvey?'':'1')}>{settings||'Вказати клас і область'}</button>}</div>
    {openSurvey&&!isSaved&&<Survey onClose={()=>change('survey','')} onApply={nextDirection=>{setParams(previous=>{const next=new URLSearchParams(previous);next.delete('survey');if(nextDirection)next.set('direction',nextDirection);else next.delete('direction');return next});setSize(30)}}/>}
    {!isSaved&&<div className="directions" aria-label="Напрями">
      <button type="button" aria-pressed={!direction} onClick={()=>change('direction','all')}>Усі</button>
      {options.map(([id,value])=><button type="button" key={id} aria-pressed={direction===id} onClick={()=>change('direction',id)}>{value.label}</button>)}
    </div>}
    <div className="list-controls"><form className="search" role="search" onSubmit={e=>{e.preventDefault();change('q',query.trim())}}>
      <Search size={19}/><input type="search" aria-label="Пошук" placeholder="Назва, предмет або організатор" value={query} onChange={e=>change('q',e.target.value,true)}/>
    </form>{!isSaved&&<button type="button" className="outline search-scope" aria-pressed={across} onClick={()=>change('all',across?'':'1')}>Увесь каталог</button>}</div>
    {!isSaved&&<div className="directions activity-filters" aria-label="Тип можливості">
      <button type="button" aria-pressed={!activity} onClick={()=>change('type','')}>Усі формати</button>
      <button type="button" aria-pressed={activity==='standard'} onClick={()=>change('type','standard')}>{across?'Курси й олімпіади':course?'Курси':'Олімпіади й конкурси'}</button>
      {(across||!course)&&<button type="button" aria-pressed={activity==='hackathon'} onClick={()=>change('type','hackathon')}>Хакатони</button>}
      {(across||course)&&<button type="button" aria-pressed={activity==='webinar'} onClick={()=>change('type','webinar')}>Вебінари</button>}
    </div>}
    {!isSaved&&!course&&<div className="catalog-filters"><label className="archive"><input type="checkbox" checked={applyOnly} onChange={e=>change('apply',e.target.checked?'1':'')}/> Можна податися</label>{!applyOnly&&<label className="archive"><input type="checkbox" checked={past} onChange={e=>change('archive',e.target.checked?'1':'')}/> Завершені теж</label>}</div>}
    {!!query.trim()&&!isSaved&&<div className="search-elsewhere"><a href={'https://www.youtube.com/results?'+new URLSearchParams({search_query:query.trim()})} target="_blank" rel="noreferrer">Шукати на YouTube</a><a href={'https://www.google.com/search?'+new URLSearchParams({q:query.trim()})} target="_blank" rel="noreferrer">Шукати в інтернеті</a></div>}
    <CatalogState/>
    {!loading&&!error&&<><div className="list-meta"><span role="status">Знайдено: {list.length}</span>{!isSaved&&updateLabel&&<span>Останнє оновлення <time dateTime={updatedAt??refreshed}>{updateLabel}</time></span>}</div>
      {list.length?<ul className="resources">{list.slice(0,size).map(o=><ResourceRow o={o} key={o.id}/>)}</ul>:<Empty title={isSaved?'Обране поки порожнє':'За цими умовами нічого не знайдено'}>{isSaved?<Link to="/">До олімпіад</Link>:<button className="text-button" type="button" onClick={()=>{setPreferences(emptyPreferences);setParams({})}}>Скинути фільтри</button>}</Empty>}
      {list.length>size&&<button className="outline more" type="button" onClick={()=>setSize(n=>n+30)}>Показати ще</button>}</>}
  </>
}
export function Details(){
  const {id}=useParams()
  const {opportunities,preferences,loading,error}=useApp()
  const o=opportunities.find(o=>o.id===id)
  if(!o)return <><CatalogState/>{!loading&&!error&&<Empty title="Запис не знайдено"><Link to="/">До каталогу</Link></Empty>}</>
  const course=kindOf(o)==='course'
  const meta=[
    (o.grades||o.gradeOptions)&&['Класи',o.gradeOptions?.join(', ')??rangeLabel(o.grades)],
    o.format&&['Формат',formats[o.format]],o.start&&['Проведення',dateLabel(o.start,true)+(o.end&&o.end!==o.start?' – '+dateLabel(o.end,true):'')],o.deadline&&['Дедлайн',dateLabel(o.deadline,true)],
    o.applicationMode&&['Хто подає',applicationModes[o.applicationMode]],o.regions?.length&&['Регіони',o.regions.join(', ')],
    o.language&&['Мова',o.language],(o.price||o.cost)&&['Вартість',o.price||(o.cost==='free'?'Безкоштовно':'Платно')]
  ].filter((entry):entry is string[]=>Array.isArray(entry))
  return <article className="details"><Link className="back" to={course?'/courses':'/'}>{course?'Усі курси':'Усі олімпіади'}</Link>
    <div className="page-title"><div><h1>{o.title}</h1><p>{o.organizer}</p></div><BookmarkButton o={o}/></div>
    <p>{o.description}</p>
    {meta.length>0&&<dl>{meta.map(([name,val])=><div key={name}><dt>{name}</dt><dd>{val}</dd></div>)}</dl>}
    {o.eligibility&&<p className="notice">{o.eligibility}</p>}
    {o.applicationSteps?.length&&<section className="application-steps"><h2>Як податися</h2><ol>{o.applicationSteps.map(step=><li key={step}>{step}</li>)}</ol></section>}
    {!fitsSchool(o,preferences)&&<p className="notice">Опубліковані умови не збігаються з указаним класом або областю.</p>}
    <div className="details-actions">{canApply(o)&&<a className="button" href={o.registration} target="_blank" rel="noreferrer">{o.activity==='webinar'?'Зареєструватися':course?'Почати навчання':'Подати заявку'}</a>}
    {(!canApply(o)||o.url!==o.registration)&&<a className={canApply(o)?'outline':'button'} href={o.url} target="_blank" rel="noreferrer">Офіційне джерело</a>}
    {o.video&&<a className="outline" href={o.video} target="_blank" rel="noreferrer">Дивитися на YouTube</a>}</div>
    <p className="metadata">Перевірено {dateLabel(o.checked,true)}</p>
  </article>
}
export function SourceDirectory(){
  const {sources,loading,error,refreshed,updatedAt}=useApp()
  const updateLabel=catalogUpdateLabel(updatedAt,refreshed)
  const sourceStatus=(s:typeof sources[number])=>s.state==='ok'?'Перевірено автоматично':s.state==='partial'?'Частково перевірено':s.state==='error'?'Помилка доступу':s.state==='review'?'Потребує уточнення':s.state==='disabled'?'Очікує ключ YouTube API':s.adapter||s.discovery||s.monitor||s.youtube||s.youtubeSearch||s.check_courses?'Очікує перевірки':'Ручна перевірка'
  return <><div className="page-title"><div><h1>Джерела</h1><p>{updateLabel?<>Останнє оновлення <time dateTime={updatedAt??refreshed}>{updateLabel}</time></>:'Організатори олімпіад і автори курсів.'}</p></div></div>
  <CatalogState/>{!loading&&!error&&<ul className="source-list">{sources.map(s=><li key={s.id}><a href={s.url} target="_blank" rel="noreferrer">{s.name}</a><span className="metadata">{s.count??0} у каталозі · {sourceStatus(s)}{s.updated?' · '+dateLabel(s.updated,true):''}</span></li>)}</ul>}</>
}
