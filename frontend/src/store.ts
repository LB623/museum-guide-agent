import {defineStore} from 'pinia'
import {computed, ref, watch} from 'vue'

export type Card = {
  id:string, name:string, period:string, category:string, dynasty:string, summary:string, cover:string, preview:string, stage:string,
  museum:string, material:string, form:string, usage:string, craft:string, decoration:string,
  source:string, shape:string, credit:string, tags:string[], aliases:string[], part_count:number
}
export type Source = {url:string, title:string, text?:string, artifact_name?:string, artifact_id?:string}
export type Photo = {url:string, source:string, caption:string}
export type Part = {
  id:string, name:string, text:string, tags:string[], url:string,
  image:Photo & {original:string, crop:[number,number,number,number]|null}
}
export type Detail = Card & {measurements:{label:string,value:string,url:string,title:string}[], origin:string, dimensions:string, warning:string, images:(Photo & {id:string, credit:string, license:string})[], parts:Part[], passages:Source[], sources:Source[]}
export type Candidate=Card & {part:Part|null,dimensions:string,warning:string}
export type Result = {
  engine:'qwen'|'local', adjudicated:boolean, notice:string|null
} & (
  {status:'matched', id:string, candidates:[Candidate]} |
  {status:'confirm', id:string, candidates:Candidate[]} |
  {status:'unmatched', id:null, candidates:[]}
)
export type Status = {museum:string,version:string,mode:'demo'|'full',count:number, images:boolean, passages:boolean, local:boolean, local_semantic?:boolean, configured:{embedding:boolean,chat:boolean}}
export type Answer = {question:string, turn_id?:string, text:string, sources:Source[], passages:Source[], error:string}

export class ApiError extends Error {
  readonly status:number
  constructor(status:number,message:string){
    super(message)
    this.name='ApiError'
    this.status=status
  }
}

export async function checked(path:string, init:RequestInit={}){
  let r:Response
  try{ r=await fetch('/api/'+path,init) }catch(e){
    if(init.signal?.aborted) throw e
    throw Error('连接中断，请检查本地导览服务后重试。')
  }
  if(!r.ok){
    const detail=(await r.json().catch(()=>null))?.detail
    throw new ApiError(r.status,typeof detail==='string'?detail:'暂时无法完成操作，请稍后重试。')
  }
  return r
}

export function post(body:unknown,signal?:AbortSignal){
  return {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal}
}
export async function ask(body:unknown, answer:Answer, signal:AbortSignal, onProgress?:()=>void) {
  const r=await checked('chat',post(body,signal))
  const reader=r.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buf=''
  try {
    while(true){
      const {done,value}=await reader.read()
      if(done) break
      buf+=value
      const blocks=buf.split('\n\n')
      buf=blocks.pop()!
      for(const block of blocks){
        const [event,payload]=block.split('\n')
        const obj=JSON.parse(payload.slice(6))
        if(event==='event: error') throw Error(obj.message)
        if(event==='event: delta') answer.text+=obj.text
        const complete=event==='event: done'
        if(complete){
          answer.turn_id=obj.turn_id
          answer.sources=obj.sources
          answer.passages=obj.passages
        }
        // Notify before Vue renders the last chunk's controls and references.
        onProgress?.()
        if(complete)return
      }
    }
    throw Error('讲解连接中断，请重新提问。')
  } finally { reader.releaseLock() }
}

const savedKey='nmc-collection'
function getSaved():string[]{
  try{ const ids=JSON.parse(localStorage.getItem(savedKey)||'[]');return Array.isArray(ids)?ids:[] }
  catch{ return [] }
}
export const useGallery=defineStore('gallery',()=>{
  const cards=ref<Card[]>([]), saved=ref<string[]>(getSaved()), status=ref<Status>()
  // Only a validated catalog can unlock saved visits. The upload dialog polls status independently.
  const catalogId=ref('')
  const loadError=ref(''), waiting=ref(true), favOnly=ref(false), query=ref(''), category=ref(''), dynasty=ref(''), material=ref('')
  const categories=computed(()=>[...new Set(cards.value.map(c=>c.category))])
  const materials=computed(()=>[...new Set(cards.value.flatMap(c=>c.material.split('、')))])
  const chronology=['旧石器时代','新石器时代','夏','商','西周','春秋','战国','秦','汉','西汉','东汉','三国','晋','西晋','东晋','南北朝','北朝','北魏','隋','唐','五代','辽','宋','北宋','金','南宋','元','明','清','近现代']
  const dynasties=computed(()=>[...new Set(cards.value.map(c=>c.dynasty))].sort((a,b)=>
    (chronology.indexOf(a)+1||100)-(chronology.indexOf(b)+1||100)))
  const favoriteCards=computed(()=>cards.value.filter(a=>saved.value.includes(a.id)))
  const matches=ref<Card[]>([])
  const shown=computed(()=>favOnly.value?matches.value.filter(a=>saved.value.includes(a.id)):matches.value)
  const filtering=computed(()=>!!(query.value.trim()||category.value||dynasty.value||material.value))
  let request:AbortController|undefined
  // Share the API's matching rules, including aliases, part names and part tags.
  async function search(){
    request?.abort()
    loadError.value=''
    if(!filtering.value){
      matches.value=cards.value
      waiting.value=false
      return
    }
    request=new AbortController()
    const {signal}=request
    const params=new URLSearchParams({q:query.value.trim(),category:category.value,dynasty:dynasty.value,material:material.value})
    waiting.value=true
    try{
      const items=await (await checked('artifacts?'+params,{signal})).json()
      if(!signal.aborted) matches.value=items
    }catch(e){if(!signal.aborted)loadError.value=(e as Error).message}
    finally{if(!signal.aborted)waiting.value=false}
  }
  watch([query,category,dynasty,material],()=>{if(cards.value.length)void search()})
  function reset(){query.value='';category.value='';dynasty.value='';material.value=''}
  function toggle(id:string){
    saved.value=saved.value.includes(id)?saved.value.filter(x=>x!==id):[...saved.value,id]
    try{localStorage.setItem(savedKey,JSON.stringify(saved.value))}catch{/* current visit only */}
  }
  async function load(){
    waiting.value=true
    loadError.value=''
    catalogId.value=''
    try{
      const [items,info]=await Promise.all([checked('artifacts'),checked('status')])
      const rows:Card[]=await items.json(),state:Status=await info.json()
      if(state.museum!=='中国国家博物馆'||!state.version||!['demo','full'].includes(state.mode)||
         !rows.length||rows.length!==state.count||new Set(rows.map(a=>a.id)).size!==rows.length||
         rows.some(a=>!a.id||a.museum!==state.museum)) throw Error('本地服务和国博图录不匹配，请重启新版导览。')
      cards.value=rows
      status.value=state
      catalogId.value=state.version+'-'+state.mode
      await search()
    }catch(e){loadError.value=(e as Error).message}finally{waiting.value=false}
  }
  async function refreshStatus(signal:AbortSignal){
    const info:Status=await (await checked('status',{cache:'no-store',signal})).json()
    if(catalogId.value&&(info.version+'-'+info.mode!==catalogId.value||info.count!==cards.value.length||info.museum!==status.value?.museum))
      throw Error('馆藏已切换，请刷新页面后重试。')
    if(!signal.aborted)status.value=info
    return info
  }
  return {cards,catalogId,shown,saved,favoriteCards,query,category,dynasty,material,categories,dynasties,materials,filtering,favOnly,status,loadError,waiting,reset,toggle,load,search,refreshStatus}
})

export type Selection = {region:{image_id:string,x:number,y:number,w:number,h:number}, preview:string, caption:string}
