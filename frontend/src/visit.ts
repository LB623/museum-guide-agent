import {defineStore} from 'pinia'
import {computed, reactive, ref, watch} from 'vue'
import {useGallery, type Card} from './store'

export const styles=['普通游客','儿童','历史爱好者','专业','快速浏览','英文'] as const
export type Style = typeof styles[number]
export type Stop = {id:string, minutes:number, why:string, question:string}
type Surface = 'visit'|'plan'|'graph'|'compare'|'report'|''
export type Plan = {budget:number, theme:string[], stops:Stop[]}
const names:Record<string,string>={
  'nmc-250991':'四羊方尊', 'nmc-247375':'大盂鼎', 'nmc-247255':'后母戊鼎','nmc-250872':'妇好鸮尊'
}
export const titleOf=(c:Card)=>names[c.id]||c.name
const specials:Record<string,string>={
  'nmc-250991':'为什么叫四羊方尊？','nmc-247375':'鼎内的铭文记下了什么？','nmc-247255':'它有几根柱足？',
  'nmc-250872':'它为什么站得稳？','nmc-247218':'鱼纹和人面怎样组合？','nmc-250793':'它的身体是什么形状？',
  'nmc-247253':'他在表演什么？','nmc-247230':'驼背上有几个人？'
}
export const promptFor=(a:Card)=>specials[a.id]||'它的造型有什么特点？'
export function emptyPlan():Plan{return {budget:10,theme:[],stops:[]}}
function fresh(){
  return {current:'',seen:[] as string[],done:[] as string[],skipped:[] as string[],compare:[] as string[],
          plan:emptyPlan(),questions:0,style:'普通游客' as Style}
}
export const useVisit=defineStore('visit',()=>{
  const g=useGallery()
  const state=reactive(fresh())
  const surface=ref<Surface>(''), graphId=ref(''), replacing=ref('')
  const storageKey=computed(()=>g.status?'tour-'+g.status.version+'-'+g.status.mode:'')
  const byId=computed(()=>new Map(g.cards.map(c=>[c.id,c])))
  const list=(ids:string[])=>ids.map(i=>byId.value.get(i)).filter((c):c is Card=>!!c)
  const visited=computed(()=>list(state.seen))
  const selected=computed(()=>list(state.compare))
  const completed=computed(()=>state.plan.stops.length>0&&state.plan.stops.every(s=>state.done.includes(s.id)))
  watch(storageKey,key=>{
    if(!key)return
    Object.assign(state,fresh())
    try{
      const old=JSON.parse(sessionStorage.getItem(key)||'null')
      if(!old)return
      for(const field of ['seen','done','skipped','compare'] as const){
        if(Array.isArray(old[field]))state[field]=list([...new Set<string>(old[field])]).map(c=>c.id)
      }
      if(state.seen.includes(old.current))state.current=old.current
      state.compare=state.compare.slice(0,3)
      if(Number.isSafeInteger(old.questions)&&old.questions>0)state.questions=old.questions
      if(styles.includes(old.style))state.style=old.style
      // Earlier plans used 、 to separate conditions in a single string.
      const saved=old.plan?.theme
      const theme=typeof saved==='string'?saved.split('、').filter(Boolean):saved
      if(Array.isArray(old.plan?.stops)&&Array.isArray(theme)&&theme.every(t=>typeof t==='string')&&Number.isSafeInteger(old.plan.budget)){
        // Rebuild explanatory copy from the current catalog instead of persisting text.
        const stops:Stop[]=[]
        for(const s of old.plan.stops){
          const c=byId.value.get(s.id)
          if(c&&Number.isSafeInteger(s.minutes)&&s.minutes>0)stops.push(stopFor(c,s.minutes))
        }
        state.plan={theme,budget:old.plan.budget,stops}
      }
    }catch{Object.assign(state,fresh())}
  },{immediate:true})
  watch(state,()=>{
    const {budget,theme,stops}=state.plan
    const plan={budget,theme,stops:stops.map(({id,minutes})=>({id,minutes}))}
    try{if(storageKey.value)sessionStorage.setItem(storageKey.value,JSON.stringify({...state,plan}))}catch{/* tab memory only */}
  },{deep:true})
  function viewed(id:string){
    state.current=id
    if(!state.seen.includes(id))state.seen.push(id)
  }
  function add(id:string){
    if(state.compare.includes(id)){show('compare');return}
    if(state.compare.length>=3){replacing.value=id;show('compare');return}
    state.compare.push(id)
  }
  function show(p:Surface,id=''){
    if(p==='graph')graphId.value=id
    if(p!=='compare')replacing.value=''
    surface.value=p
  }
  function done(id:string){
    if(!state.done.includes(id))state.done.push(id)
    if(!completed.value)show('visit')
    else show('report')
  }
  function reset(){Object.assign(state,fresh());graphId.value='';show('')}
  return {state,surface,graphId,byId,selected,visited,completed,replacing,show,add,viewed,done,reset}
})

export function stopFor(a:Card,minutes:number):Stop{
  const why=a.period+'的'+a.category+'，'+(a.shape||a.summary).split('。')[0]+'。'
  return {id:a.id,minutes,why,question:promptFor(a)}
}
