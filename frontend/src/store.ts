import {defineStore} from 'pinia'
import {computed, ref} from 'vue'

export type Card = {id:string, name:string, period:string, category:string, dynasty:string, summary:string, cover:string, museum:string, aliases:string[], tags:string[], source:string, usage:string, shape:string, credit:string}
export type Source = {url:string, title:string, text?:string, artifact_name?:string, artifact_id?:string}
export type Detail = Card & {origin:string, dimensions:string, warning:string, images:{id:string, url:string, source:string, caption:string, credit:string, license:string}[], passages:Source[], sources:Source[]}
export type Result = {status:'matched'|'confirm'|'unmatched', id:string|null, candidates:(Card & {dimensions:string, origin:string, museum:string, warning:string})[]}
export type Status = {museum:string,version:string,mode:'demo'|'full', images:boolean, passages:boolean, configured:{embedding:boolean,chat:boolean}}
export type Answer = {question:string, text:string, sources:Source[], passages:Source[], error:string,turn_id?:string}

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
export async function ask(body:unknown, answer:Answer, signal:AbortSignal, onProgress:()=>void) {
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
        if(event==='event: done'){
          answer.turn_id=obj.turn_id
          answer.sources=obj.sources
          answer.passages=obj.passages
          return
        }
        onProgress()
      }
    }
    throw Error('讲解连接中断，请重新提问。')
  } finally { reader.releaseLock() }
}

function getSaved():string[]{
  try{ const ids=JSON.parse(localStorage.getItem('nmc-collection')||'[]');return Array.isArray(ids)?ids:[] }
  catch{ return [] }
}
export const useGallery=defineStore('gallery',()=>{
  const cards=ref<Card[]>([]), saved=ref<string[]>(getSaved()), status=ref<Status>()
  const loadError=ref(''), waiting=ref(true), favOnly=ref(false), query=ref(''), category=ref(''), dynasty=ref('')
  const categories=computed(()=>[...new Set(cards.value.map(c=>c.category))])
  const chronology=['旧石器时代','新石器时代','夏','商','西周','春秋','战国','秦','汉','三国','晋','南北朝','北魏','隋','唐','五代','宋','金','元','明','清','近现代']
  const dynasties=computed(()=>[...new Set(cards.value.map(c=>c.dynasty))].sort((a,b)=>
    (chronology.indexOf(a)+1||100)-(chronology.indexOf(b)+1||100)))
  const favoriteCards=computed(()=>cards.value.filter(a=>saved.value.includes(a.id)))
  const shown=computed(()=>(favOnly.value?favoriteCards.value:cards.value).filter(a=>
      (!category.value||category.value===a.category)
      &&(!dynasty.value||dynasty.value===a.dynasty)
      &&[a.name,a.period,a.category,a.dynasty,...a.aliases].some(field=>field.includes(query.value.trim()))))
  function reset(){query.value='';category.value='';dynasty.value=''}
  function toggle(id:string){
    saved.value=saved.value.includes(id)?saved.value.filter(x=>x!==id):[...saved.value,id]
    try{localStorage.setItem('nmc-collection',JSON.stringify(saved.value))}catch{/* current visit only */}
  }
  async function load(){
    waiting.value=true
    loadError.value=''
    try{
      const items:Card[]=await (await checked('artifacts')).json()
      const state:Status=await (await checked('status')).json()
      if(state.museum!=='中国国家博物馆'||items.some(a=>a.museum!==state.museum)) throw Error('本地服务和国博图录不匹配，请重启新版导览。')
      const lead=['nmc-siyang','nmc-dayu','nmc-houmuwu','nmc-owl','nmc-basin','nmc-dragon','nmc-drum','nmc-camel']
      const order=(a:Card)=>lead.indexOf(a.id)+1||100
      cards.value=items.sort((a,b)=>order(a)-order(b))
      status.value=state
    }catch(e){loadError.value=(e as Error).message}finally{waiting.value=false}
  }
  return {cards,shown,saved,favoriteCards,query,category,dynasty,categories,dynasties,favOnly,status,loadError,waiting,reset,toggle,load}
})

export type Selection = {region:{image_id:string,x:number,y:number,w:number,h:number}, preview:string, caption:string}
