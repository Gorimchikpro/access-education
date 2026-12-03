import type {Opp} from './model'
export const directions = {
  it:{label:'IT',tags:['Інформатика','Програмування','Штучний інтелект','Робототехніка','Python','Веброзробка','Дані']},
  math:{label:'Математика',tags:['Математика']},
  science:{label:'Наука',tags:['Інженерія','Фізика','Астрономія','Біологія','Хімія','Екологія','Географія']},
  languages:{label:'Мови',tags:['Українська мова','Література','Англійська мова','Німецька мова']},
  humanities:{label:'Гуманітарні',tags:['Історія','Мистецтво','Підприємництво','Волонтерство','Філософія','Правознавство']},
} as const
export type Direction=keyof typeof directions
export type Preferences={grade:number;region:string;direction:Direction|''}
export type Kind='olympiad'|'course'
export const emptyPreferences:Preferences={grade:0,region:'',direction:''}
export function kindOf(o:Opp):Kind|'other'{
  return o.kind??(o.state==='ongoing'&&!o.start?'course':'olympiad')
}
export function inDirection(o:Opp,d:Direction){
  return o.tags.some(tag=>(directions[d].tags as readonly string[]).includes(tag))||(d==='it'&&o.category==='tech')
}
export function fitsSchool(o:Opp,p:Preferences){
  return (!p.grade || !o.grades || (p.grade>=o.grades[0]&&p.grade<=o.grades[1]))&&
    (!p.grade || !o.gradeOptions || o.gradeOptions.includes(p.grade))&&
    (!p.region || !o.regions?.length || o.regions.includes(p.region))
}
