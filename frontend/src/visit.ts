import {defineStore} from 'pinia'
import {computed, reactive, ref, watch} from 'vue'
import {useGallery, type Card} from './store'

export const styles=['普通游客','儿童','历史爱好者','专业','快速浏览','英文'] as const
export type Style = typeof styles[number]
export type Stop = {id:string, minutes:number, why:string, question:string}
type Surface = 'visit'|'plan'|'graph'|'compare'|'report'|''
export type Plan = {budget:number,theme:string[],preferred:string[],anyOf:string[],reported:string[],stops:Stop[]}
const names:Record<string,string>={
  'nmc-250991':'四羊方尊', 'nmc-247375':'大盂鼎', 'nmc-247255':'后母戊鼎','nmc-250872':'妇好鸮尊'
}
export const titleOf=(c:Card)=>names[c.id]||c.name
export function wantsPreviousComparison(question:string){
  return /上一件|上一个|刚才(?:看过?|参观过?)?(?:的)?(?:那|这)?(?:件|个)/.test(question)&&
    /区别|差异|异同|不同|对比|比较|有何不一样|有什么不一样|比一比/.test(question)
}
const specials:Record<string,string>={
  'nmc-250991':'为什么叫四羊方尊？','nmc-247375':'鼎内的铭文记下了什么？','nmc-247255':'它有几根柱足？',
  'nmc-250872':'它为什么站得稳？','nmc-247218':'鱼纹和人面怎样组合？','nmc-250793':'它的身体是什么形状？',
  'nmc-247253':'他在表演什么？','nmc-247230':'驼背上有几个人？'
}
export const promptFor=(a:Card)=>specials[a.id]||'它的造型有什么特点？'
export function emptyPlan():Plan{return {budget:10,theme:[],preferred:[],anyOf:[],reported:[],stops:[]}}
function fresh(){
  return {current:'',recent:[] as string[],seen:[] as string[],done:[] as string[],skipped:[] as string[],compare:[] as string[],
          plan:emptyPlan(),questions:0,style:'普通游客' as Style}
}
export const useVisit=defineStore('visit',()=>{
  const g=useGallery()
  const state=reactive(fresh())
  const surface=ref<Surface>(''), graphId=ref(''), replacing=ref('')
  const storageKey=computed(()=>g.catalogId?'tour-'+g.catalogId:'')
  const byId=computed(()=>new Map(g.cards.map(c=>[c.id,c])))
  const list=(ids:string[])=>ids.map(i=>byId.value.get(i)).filter((c):c is Card=>!!c)
  const visited=computed(()=>list(state.seen))
  const previous=computed(()=>{
    const id=state.recent.slice().reverse().find(id=>id!==state.current)
    return id?byId.value.get(id):undefined
  })
  const selected=computed(()=>list(state.compare))
  const completed=computed(()=>state.plan.stops.length>0&&state.plan.stops.every(s=>state.done.includes(s.id)))
  let earlyCatalog=''
  watch(storageKey,key=>{
    if(!key)return
    // Recognition can open a detail before the first catalog fetch completes.
    const early=earlyCatalog===g.catalogId?{...state}:undefined
    earlyCatalog=''
    Object.assign(state,fresh())
    try{
      const old=JSON.parse(sessionStorage.getItem(key)||'null')||{}
      for(const field of ['seen','done','skipped','compare'] as const){
        if(Array.isArray(old[field]))state[field]=list([...new Set<string>(old[field])]).map(c=>c.id)
      }
      if(state.seen.includes(old.current))state.current=old.current
      // The older, deduplicated footprint list cannot recover the order of repeat visits.
      if(Array.isArray(old.recent))state.recent=old.recent.filter((id:string)=>state.seen.includes(id)).slice(-12)
      else if(state.current)state.recent=[state.current]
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
        const labels=(v:unknown):string[]=>Array.isArray(v)&&v.every(t=>typeof t==='string')?v:[]
        state.plan={theme,budget:old.plan.budget,stops,preferred:labels(old.plan.preferred),anyOf:labels(old.plan.anyOf),
          reported:list(labels(old.plan.reported)).map(c=>c.id)}
      }
    }catch{Object.assign(state,fresh())}
    if(early){
      for(const c of list(early.seen))if(!state.seen.includes(c.id))state.seen.push(c.id)
      for(const c of list(early.recent))viewed(c.id)
      state.compare=[...new Set([...state.compare,...list(early.compare).map(c=>c.id)])].slice(0,3)
      state.questions+=early.questions
      if(early.style!=='普通游客')state.style=early.style
    }
  },{immediate:true,flush:'sync'})
  watch(state,()=>{
    const plan={...state.plan,stops:state.plan.stops.map(({id,minutes})=>({id,minutes}))}
    try{if(storageKey.value)sessionStorage.setItem(storageKey.value,JSON.stringify({...state,plan}))}catch{/* tab memory only */}
  },{deep:true})
  function viewed(id:string){
    if(!storageKey.value&&g.status){
      const catalog=g.status.version+'-'+g.status.mode
      if(earlyCatalog!==catalog)Object.assign(state,fresh())
      earlyCatalog=catalog
    }
    state.current=id
    if(state.recent.at(-1)!==id)state.recent=[...state.recent.slice(-11),id]
    if(!state.seen.includes(id))state.seen.push(id)
  }
  function comparePrevious(){
    if(!previous.value||!byId.value.has(state.current))return
    state.compare=[state.current,previous.value.id]
    show('compare')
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
  return {state,surface,graphId,byId,selected,visited,previous,comparePrevious,completed,replacing,show,add,viewed,done,reset}
})

export function stopFor(a:Card,minutes:number):Stop{
  const why=a.period+'的'+a.category+'，'+(a.shape||a.summary).split('。')[0]+'。'
  return {id:a.id,minutes,why,question:promptFor(a)}
}
