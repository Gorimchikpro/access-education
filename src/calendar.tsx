import {useState} from 'react'
import {Link} from 'react-router-dom'
import {ChevronLeft,ChevronRight} from 'lucide-react'
import {dateLabel,today} from './model'
import type {Opp} from './model'
import {download,makeIcs} from './ics'
import {useApp} from './state'
import {CatalogState,Empty} from './simple'

type Entry={o:Opp;day:string;label:string;key:string;count:number}
function eventsFor(items:Opp[]):Entry[]{
  const events=new Map<string,Entry>()
  for(const o of items){
    const dates=[['Реєстрація',o.opens],['Дедлайн',o.deadline],['Проведення',o.start],['Завершення',o.end!==o.start?o.end:undefined]] as const
    dates.forEach(([label,day],i)=>{
      if(!day)return
      const key=o.series?o.source+'-'+day+'-'+i:o.id+'-'+i
      const entry=events.get(key)
      if(entry)entry.count++
      else events.set(key,{o,day,label,key,count:1})
    })
  }
  return [...events.values()].sort((a,b)=>a.day.localeCompare(b.day)||a.o.title.localeCompare(b.o.title,'uk'))
}
export function Calendar(){
  const {opportunities,saved,loading,error}=useApp()
  const [month,setMonth]=useState(()=>today().slice(0,7))
  const [view,setView]=useState('month')
  const [onlySaved,setOnlySaved]=useState(false)
  const [day,setDay]=useState('')
  const [year,number]=month.split('-').map(Number)
  const first=new Date(Date.UTC(year,number-1,1))
  const leading=(first.getUTCDay()+6)%7
  const days=new Date(Date.UTC(year,number,0)).getUTCDate()
  const rows=eventsFor(opportunities.filter(o=>!onlySaved||saved[o.id])).filter(e=>e.day.startsWith(month))
  const entries=view==='month'&&day?rows.filter(e=>e.day===day):rows
  function move(delta:number){setMonth(new Date(Date.UTC(year,number-1+delta,1)).toISOString().slice(0,7));setDay('')}
  return <><div className="page-title"><div><h1>Календар</h1><p>Дати змагань, навчальних подій і дедлайни реєстрації.</p></div></div>
    <div className="calendar-controls"><div className="month"><button className="icon-button" aria-label="Попередній місяць" onClick={()=>move(-1)} type="button"><ChevronLeft size={19}/></button><h2>{new Intl.DateTimeFormat('uk-UA',{month:'long',year:'numeric',timeZone:'UTC'}).format(first)}</h2><button className="icon-button" aria-label="Наступний місяць" onClick={()=>move(1)} type="button"><ChevronRight size={19}/></button></div>
    <div className="calendar-view"><button type="button" className="outline" onClick={()=>{setMonth(today().slice(0,7));setDay('')}}>Сьогодні</button><button type="button" className="outline" onClick={()=>setView(view==='month'?'list':'month')}>{view==='month'?'Список':'Місяць'}</button></div></div>
    <label className="archive calendar-saved"><input type="checkbox" checked={onlySaved} onChange={e=>setOnlySaved(e.target.checked)}/> Лише обране</label>
    <CatalogState/>{!loading&&!error&&<>
      {view==='month'&&<div className="calendar-grid">{['Пн','Вт','Ср','Чт','Пт','Сб','Нд'].map(d=><span className="weekday" key={d}>{d}</span>)}{Array.from({length:leading},(_,i)=><span key={'blank'+i}/>)}{Array.from({length:days},(_,i)=>{
        const iso=month+'-'+String(i+1).padStart(2,'0')
        const count=rows.filter(e=>e.day===iso).length
        return <button className="calendar-day" type="button" aria-pressed={day===iso} aria-current={iso===today()?'date':undefined} aria-label={dateLabel(iso)+', подій: '+count} key={iso} onClick={()=>setDay(day===iso?'':iso)}>{i+1}{count>0&&<small>{count}</small>}</button>
      })}</div>}
      {day&&view==='month'&&<p className="selected-day">{dateLabel(day,true)} <button className="text-button" type="button" onClick={()=>setDay('')}>Весь місяць</button></p>}
      {entries.length?<ul className="resources calendar-results">{entries.map(({o,day,label,key,count})=>{
        const title=count>1&&o.series?o.series:o.title
        return <li className="resource" key={key}><div><p className="metadata">{dateLabel(day)} · {label}</p>{count>1?<a href={o.url}>{title}</a>:<Link to={'/opportunity/'+o.id}>{title}</Link>}</div><button className="outline" type="button" aria-label={'Експортувати '+label+' — '+title+' в ICS'} onClick={()=>download(key+'.ics',makeIcs(key,label+' — '+title,day,o.url),'text/calendar;charset=utf-8')}>ICS</button></li>
      })}</ul>:<Empty title="На цей період подій немає"/>}
    </>}
  </>
}
