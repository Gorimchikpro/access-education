import {createContext,useContext,useEffect,useState} from 'react'
import type {ReactNode} from 'react'
import type {Opp,Source} from './model'
import {directions,emptyPreferences} from './directions'
import type {Direction,Preferences} from './directions'

type Catalog={opportunities:Opp[];sources:Source[];refreshed?:string;updatedAt?:string}
type Saved=Record<string,string>
function initialPreferences():Preferences{
  try{
    const saved=JSON.parse(localStorage.getItem('access.preferences.v2')??'null')
    if(saved)return {...emptyPreferences,...saved}
    const previous=JSON.parse(localStorage.getItem('access.profile.v1')??'null')
    if(!previous)return emptyPreferences
    const interests=[...(previous.interests??[]),...(previous.subjects??[])]
    const direction=(Object.keys(directions) as Direction[]).find(d=>directions[d].tags.some(tag=>interests.includes(tag)))??''
    return {grade:previous.grade??0,region:previous.region??'',direction}
  }catch{return emptyPreferences}
}
const Context=createContext<{
  opportunities:Opp[];sources:Source[];refreshed?:string;updatedAt?:string;loading:boolean;error:boolean;retry:()=>void;
  preferences:Preferences;setPreferences:(value:Preferences)=>void;saved:Saved;toggle:(id:string)=>void
}|null>(null)
export function AppProvider({children}:{children:ReactNode}){
  const [catalog,setCatalog]=useState<Catalog>({opportunities:[],sources:[]})
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState(false)
  const [retry,setRetry]=useState(0)
  const [preferences,setPreferences]=useState(initialPreferences)
  const [saved,setSaved]=useState<Saved>(()=>{try{return JSON.parse(localStorage.getItem('access.saved.v1')??'{}')??{}}catch{return {}}})
  const [storageError,setStorageError]=useState(false)
  useEffect(()=>{
    try{
      localStorage.setItem('access.preferences.v2',JSON.stringify(preferences))
      localStorage.setItem('access.saved.v1',JSON.stringify(saved))
      localStorage.removeItem('access.profile.v1')
      setStorageError(false)
    }catch{setStorageError(true)}
  },[preferences,saved])
  useEffect(()=>{
    const request=new AbortController()
    let lastAttempt=0
    let inFlight=false
    async function fetchCatalog(initial=false){
      if(inFlight)return
      lastAttempt=Date.now()
      inFlight=true
      if(initial)setLoading(true)
      try{
        const response=await fetch(import.meta.env.BASE_URL+'catalog.json',{signal:request.signal,cache:'no-cache'})
        if(!response.ok)throw Error(String(response.status))
        const data=await response.json()
        if(!Array.isArray(data.opportunities)||!Array.isArray(data.sources))throw Error('Invalid catalog')
        if(!request.signal.aborted){
          const opportunities:Opp[]=data.opportunities.filter((item:Opp)=>item.cost==='free')
          const counts=new Map<string,number>()
          for(const item of opportunities)counts.set(item.source,(counts.get(item.source)??0)+1)
          const sources:Source[]=data.sources.map((source:Source)=>({...source,count:counts.get(source.id)??0}))
          setCatalog({...data,opportunities,sources})
          setError(false)
        }
      }catch{
        if(!request.signal.aborted&&initial)setError(true)
      }finally{inFlight=false;if(!request.signal.aborted&&initial)setLoading(false)}
    }
    void fetchCatalog(true)
    const update=()=>{if(document.visibilityState==='visible'&&Date.now()-lastAttempt>=300000)void fetchCatalog()}
    const timer=window.setInterval(update,3600000)
    document.addEventListener('visibilitychange',update)
    return ()=>{request.abort();window.clearInterval(timer);document.removeEventListener('visibilitychange',update)}
  },[retry])
  function toggle(id:string){
    setSaved(items=>{
      const next={...items}
      if(next[id])delete next[id]
      else next[id]='interested'
      return next
    })
  }
  return <Context.Provider value={{...catalog,loading,error,retry:()=>setRetry(v=>v+1),preferences,setPreferences,saved,toggle}}>
    {storageError&&<p className="notice" role="alert">Браузер обмежив локальне збереження змін.</p>}
    {children}
  </Context.Provider>
}
export function useApp(){return useContext(Context)!}
