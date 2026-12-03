import { english, levels, status, today } from './model.ts'
import type { Opp, Profile } from './model.ts'

export function recommend(o:Opp, p:Profile, date=today()) {
  const excluded:string[]=[]
  const warnings:string[]=[]
  const reasons:string[]=[]
  if(status(o,date)==='closed') excluded.push('Реєстрація завершилася.')
  if(status(o,date)==='upcoming') warnings.push('Перевірте, коли відкриється реєстрація.')
  if(!o.deadline && o.state!=='ongoing' && status(o,date)!=='closed') warnings.push('Дедлайн подання не підтверджений.')
  if(o.age && p.age && (p.age<o.age[0] || p.age>o.age[1])) excluded.push('Вік поза опублікованим діапазоном.')
  if(o.grades && p.grade && (p.grade<o.grades[0] || p.grade>o.grades[1])) excluded.push('Клас поза опублікованим діапазоном.')
  if(o.regions?.length && p.region && !o.regions.includes(p.region)) excluded.push('Місце проживання не входить до переліку організатора.')
  if(o.minEnglish && p.english && english.indexOf(p.english)<english.indexOf(o.minEnglish)) excluded.push('Організатор вимагає вищий рівень англійської.')
  if(o.eligibility) warnings.push(o.eligibility)
  if((!o.age || !o.grades) && !o.unrestricted) warnings.push('Організатор не вказав повні вікові або класові обмеження.')
  if(!o.regions?.length && o.scope==='regional') warnings.push('Територіальні умови треба уточнити.')
  let total=0, points=0
  function add(weight:number, ratio:number, reason:string) {
    total+=weight
    points+=weight*ratio
    if(ratio>0) reasons.push(reason)
  }
  function overlap(preferences:string[], values:string[]|undefined, weight:number, label:string) {
    if(!values?.length || !preferences.length) return
    const common=preferences.filter(x=>values.includes(x))
    add(weight,Math.min(1,common.length/Math.min(2,values.length)),label+' — '+common.join(', '))
  }
  overlap([...new Set([...p.interests,...p.subjects])],o.tags,40,'Спільні інтереси')
  overlap(p.skills,o.skills,15,'Корисні навички')
  overlap(p.goals,o.goals,15,'Ваші цілі')
  if(o.level && p.level) add(10,levels.indexOf(p.level)>=levels.indexOf(o.level)?1:0,'Підходить рівень підготовки')
  if(o.language==='Українська') add(8,1,'Участь українською')
  else if(o.language==='Англійська' && p.english) add(8,english.indexOf(p.english)>=2?1:0,'Комфортна мова участі')
  if(o.format && p.format!=='any') add(7,Number(o.format===p.format || (o.format==='hybrid' && p.format!=='hybrid')),'Бажаний формат')
  if(o.cost && p.paid!=='any') add(5,Number(o.cost==='free' || p.paid==='paid'),'Підходить вартість')
  return {score:excluded.length?0:Math.round(total ? 100*points/total : 0), excluded,warnings,reasons, eligible:!excluded.length, evidence:total}
}
