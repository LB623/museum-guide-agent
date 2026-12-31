<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {Input} from '@/components/ui/input'
import {NativeSelect} from '@/components/ui/native-select'
import {computed, nextTick, onUnmounted, ref} from 'vue'
import {Check, ArrowUp, ArrowDown, ArrowRight, Route, X, Repeat2, BookOpen, Ticket, RefreshCw, ChevronRight, Clock3} from '@lucide/vue'
import {type Card, useGallery, checked, post} from './store'
import {useVisit, titleOf, stopFor, type Plan} from './visit'
import {matches, planIntent, proposePlan, themeLabel} from './planIntent'
const emit=defineEmits<{open:[card:Card],reset:[],browse:[]}>()
const t=useVisit(),g=useGallery(),s=t.state
const keep=ref(true)
const edit=computed(()=>t.surface==='plan')
const text=ref(''), budget=ref(s.plan.budget),theme=ref(s.plan.theme),first=ref('')
const preferred=ref(s.plan.preferred),anyOf=ref(s.plan.anyOf),reported=ref(s.plan.reported)
const simple=ref(false),controller=new AbortController()
onUnmounted(()=>controller.abort())
const durations=[5,10,20]
const summary=ref<HTMLElement>()
const error=ref(''),info=ref(''),preview=ref<Plan>(),resetting=ref(false),pending=ref(false)
const themes=computed(()=>[...new Set([...g.categories,...g.dynasties,...g.cards.flatMap(c=>c.tags),
  ...(g.materials.includes('金')?['黄金']:[])])])
const displayed=computed(()=>preview.value||s.plan)
const left=computed(()=>displayed.value.stops.filter(p=>!s.done.includes(p.id)))
const total=computed(()=>left.value.reduce((n,v)=>n+v.minutes,0))
const complete=computed(()=>displayed.value.stops.filter(p=>s.done.includes(p.id)))
const available=computed(()=>g.cards.filter(c=>!s.seen.includes(c.id)&&!s.skipped.includes(c.id)&&!s.done.includes(c.id)))
const current=computed(()=>s.plan.stops.some(p=>p.id===s.current&&!s.done.includes(p.id))?t.byId.get(s.current):undefined)
const kept=computed(()=>keep.value&&current.value&&!reported.value.includes(current.value.id)?current.value:undefined)
const choose=computed(()=>{
  const pool=available.value.slice()
  if(kept.value)pool.unshift(kept.value)
  // A footprint can be reopened by name. Finishing and skipping are explicit actions.
  const destination=t.byId.get(first.value)
  if(destination&&s.seen.includes(destination.id)&&!s.done.includes(destination.id)&&
    !s.skipped.includes(destination.id)&&destination!==kept.value)pool.push(destination)
  return pool.filter(a=>!reported.value.includes(a.id)&&matches(a,theme.value,anyOf.value))
})
const choices=computed(()=>available.value.filter(a=>!s.plan.reported.includes(a.id)&&matches(a,s.plan.theme,s.plan.anyOf)&&!s.plan.stops.some(i=>i.id===a.id)))

// A manual correction overrides just that part of the last request, including after errors.
type Field='budget'|'theme'|'first'
const corrected=new Set<Field>()
let avoidFirst=new Set<string>()
function clear(){preview.value=undefined;info.value=error.value=''}
function newRequest(){corrected.clear();avoidFirst.clear();clear()}
function manual(field:Field){
  corrected.add(field)
  if(field!=='budget')avoidFirst.clear()
  if(field==='theme'){first.value='';preferred.value=[];anyOf.value=[];corrected.add('first')}
  clear()
}
function editPlan(){
  t.show('plan')
  budget.value=total.value||s.plan.budget
  theme.value=s.plan.theme
  preferred.value=s.plan.preferred
  anyOf.value=s.plan.anyOf
  reported.value=s.plan.reported
  simple.value=false
  text.value=first.value=''
  keep.value=true
  newRequest()
}
async function generate(){
  if(pending.value)return
  clear()
  const q=text.value.trim()
  const intent=planIntent(q,g.cards,themes.value)
  if(q){
    simple.value=intent.simple
    if(!corrected.has('first')){
      first.value=intent.first||''
      avoidFirst=intent.avoidFirst
    }
    reported.value=[...new Set([...s.plan.reported,...intent.reported])]
      .filter(id=>id!==first.value&&!intent.correctedVisits.has(id))
  }
  if(intent.theme!==undefined&&!corrected.has('theme')){
    theme.value=intent.theme
    preferred.value=intent.preferred
    anyOf.value=intent.anyOf
  }else if((intent.first||intent.avoidFirst.size||intent.reported.length||intent.correctedVisits.size)&&!corrected.has('theme')){
    // A new destination supersedes the unconfirmed preview, not the active plan.
    const destination=t.byId.get(first.value)
    theme.value=s.plan.theme.filter(tag=>!destination||!tag.startsWith('!')||
      ![destination.name,...destination.aliases].includes(tag.slice(1)))
    preferred.value=s.plan.preferred
    anyOf.value=s.plan.anyOf
  }
  if(!corrected.has('budget')){
    if(intent.conflict){error.value='时间条件冲突，请只保留一个时长（'+intent.conflict+'）。';return}
    if(intent.minutes!==undefined)budget.value=intent.minutes
  }
  if(!Number.isSafeInteger(budget.value)||budget.value<1){error.value='请输入大于 0 的整数分钟。';return}
  if(intent.needsModel&&!corrected.has('theme')){
    if(!g.status?.configured.chat){error.value='暂时没听懂这个主题，请从下方选择。';return}
    pending.value=true
    try{
      const result=await (await checked('tour-intent',post({request:q},controller.signal))).json()
      if(!result.theme&&!result.minutes&&!result.first){error.value='没有匹配的主题，请换个说法或手动选择。';return}
      if(result.theme){theme.value=[result.theme];preferred.value=[];anyOf.value=[]}
      if(result.first&&!corrected.has('first'))first.value=result.first
      if(intent.minutes===undefined&&!corrected.has('budget')&&Number.isSafeInteger(result.minutes)&&result.minutes>0)
        budget.value=result.minutes
    }catch{error.value='暂时不能理解这句话，请手动选择时间和主题。';return}
    finally{pending.value=false}
  }
  if(q&&intent.minutes===undefined)info.value='请确认下面的时间和主题，可以修改后重新生成。'
  const draft={budget:budget.value,theme:theme.value,preferred:preferred.value,anyOf:anyOf.value,reported:reported.value}
  const result=proposePlan(draft,g.cards,choose.value,s.plan,s.done,first.value,kept.value,avoidFirst)
  if(result.error){error.value=result.error;return}
  if(result.notice)info.value=result.notice
  preview.value=result.plan
  text.value=''
  corrected.clear()
  await nextTick()
  summary.value?.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
}
function move(id:string,dir:number){
  const other=left.value[left.value.findIndex(p=>p.id===id)+dir]
  if(!other)return
  const all=displayed.value.stops,a=all.findIndex(p=>p.id===id),b=all.indexOf(other)
  ;[all[a],all[b]]=[all[b],all[a]]
}
function apply(){
  if(preview.value)s.plan=preview.value
  if(simple.value)s.style='普通游客'
  clear();first.value='';t.show('visit')
}
function skip(id:string){
  const slot=s.plan.stops.findIndex(p=>p.id===id)
  if(slot<0)return
  if(!s.skipped.includes(id))s.skipped.push(id)
  s.plan.stops.splice(slot,1)
}
function replaceStop(id:string){
  const slot=s.plan.stops.findIndex(p=>p.id===id)
  const alternate=choices.value[0]
  if(slot>=0&&alternate)s.plan.stops[slot]=stopFor(alternate,s.plan.stops[slot].minutes)
}
</script>
<template>
<section class="tool-sheet trip">
  <header class="dialog-title"><h2>{{edit?'帮我规划':'本次参观'}}</h2><Button variant="ghost" size="icon" aria-label="关闭" @click="t.show('')"><X/></Button></header>
  <form v-if="edit" @submit.prevent="generate" novalidate>
    <label class="request-label" for="tour-request">想看什么，有多少时间？</label>
    <fieldset :disabled="pending">
      <div class="request">
        <Route :size="20" aria-hidden="true"/>
        <Input id="tour-request" class="w-full" v-model="text" @input="newRequest" maxlength="240" aria-label="导览需求" placeholder="例如，十分钟看青铜器"/>
      </div>
      <p class="muted request-note">也可以直接选择下方的时长、主题和首站。</p>
      <p class="field-name">讲解时长 <span class="muted">不含步行时间</span></p>
      <div class="duration">
        <div class="segments" role="group" aria-label="推荐时长" :style="{'--selected':durations.indexOf(budget)}">
          <Button variant="plain" type="button" v-for="n in durations" :key="n" :aria-pressed="budget===n" @click="budget=n;manual('budget')">{{n}} 分钟</Button>
        </div>
        <label>自定 <Input aria-label="自定义分钟" inputmode="numeric" type="number" min="1" step="1" v-model.number="budget" @input="manual('budget')"/> 分钟</label>
      </div>
      <div class="pair field-name">
        <label>主题<NativeSelect class="w-full" aria-label="主题" v-model="theme" @change="manual('theme')">
          <option :value="[]">全部馆藏</option>
          <option v-if="theme.length&&(theme.length>1||!themes.includes(theme[0]))" :value="theme">{{themeLabel(theme)}}</option>
          <option v-for="k in themes" :key="k" :value="[k]">{{themeLabel([k])}}</option>
        </NativeSelect></label>
        <label>首站<NativeSelect class="w-full" aria-label="首站" v-model="first" @change="manual('first')"><option value="">自动选择</option><option v-for="a in choose" :key="a.id" :value="a.id">{{titleOf(a)}}</option></NativeSelect></label>
      </div>
      <label v-if="current" class="mb-3 block"><input type="checkbox" v-model="keep" @change="first='';manual('first')"> 保留正在看的一站（{{titleOf(current)}}）</label>
      <p class="muted">复杂描述可能发给 DeepSeek 解析，请勿填写个人信息。</p>
      <div class="plan-actions">
        <Button variant="ghost" v-if="s.plan.stops.length" @click="t.show('visit');clear()" type="button">保留原计划</Button>
        <Button :variant="preview ? 'secondary' : 'default'" type="submit"><Route :size="17"/>{{pending?'正在理解需求…':s.plan.stops.length?'预览调整':'生成计划'}}</Button>
      </div>
    </fieldset>
    <p role="alert" v-if="error" class="error">{{error}} <Button variant="plain" type="button" class="underline" @click="text=first='';theme=[];preferred=[];anyOf=[];reported=[];simple=false;newRequest()">清除条件</Button></p>
    <p v-if="info" class="intro">{{info}}</p>
  </form>
  <template v-else>
    <div class="ledger">
      <!-- Repeat the engraved ring from the keepsake. -->
      <svg viewBox="-155 -155 310 310" aria-hidden="true" fill="none">
        <circle v-for="r in [73,79,121,127,139]" :key="r" :r="r"/>
        <path v-for="i in 28" :key="i" :transform="'rotate('+360*i/28+')'" d="M0 83 10 93V111L0 119 -10 111V93Z M-4 94H4V107H-4Z"/>
      </svg>
      <span>看过 <b>{{t.visited.length}}</b> 件</span><span>已提问 <b>{{s.questions}}</b> 次</span>
      <Button variant="outline" size="sm" @click="t.show('report')"><Ticket :size="17"/>生成纪念卡</Button>
    </div>
    <div class="flex flex-wrap items-center justify-between gap-3">
      <Button @click="editPlan"><Route :size="17"/>{{s.plan.stops.length?'调整计划':'帮我规划'}}</Button>
      <Button variant="link" v-if="!resetting" :disabled="!g.catalogId" @click="resetting=true"><RefreshCw :size="15"/>开始新参观</Button>
    </div>
    <p v-if="!g.catalogId" role="status" class="muted">{{g.loadError?'请关闭此页并重新加载图录，再开始新参观。':'正在恢复参观记录，完成后可以开始新参观。'}}</p>
    <div class="notice" v-else-if="resetting" role="alert">清除本次进度、对比和问答记录？收藏会保留。<div class="mt-2 flex flex-wrap gap-3"><Button variant="outline" size="sm" @click="emit('reset')">确认开始新参观</Button><Button variant="plain" @click="resetting=false">取消</Button></div></div>
  </template>
  <section v-if="(preview||!edit)&&displayed.stops.length">
    <h3 ref="summary" class="section-name itinerary-heading" aria-live="polite">{{themeLabel(displayed.theme)}} <span><Clock3 v-if="left.length" :size="16" aria-hidden="true"/>{{left.length?'还剩 '+total+' 分钟':'计划已完成'}}</span></h3>
    <p v-if="displayed.anyOf.length" class="muted">只看{{displayed.anyOf.join('或')}}</p>
    <p v-if="displayed.preferred.length" class="muted">优先看{{themeLabel(displayed.preferred)}}，有余时再看其他馆藏。</p>
    <p v-if="displayed.reported.length" class="muted">你已看过{{displayed.reported.map(id=>titleOf(t.byId.get(id)!)).join('、')}}，本次不重复安排。</p>
    <p v-if="preview&&simple" class="muted">确认后使用普通游客讲解风格。</p>
    <div v-if="!edit" class="progress" role="progressbar" aria-label="已完成的站数" :aria-valuenow="complete.length" :aria-valuemax="displayed.stops.length">
      <span :style="{transform:'scaleX('+complete.length/displayed.stops.length+')'}"></span>
    </div>
    <p v-for="stop in complete" :key="stop.id" class="muted done"><Check :size="16"/>{{titleOf(t.byId.get(stop.id)!)}}　已完成</p>
    <TransitionGroup name="station" tag="ol" class="stations">
      <li class="stop" v-for="(stop,i) in left" :key="stop.id" :aria-labelledby="'stop-'+stop.id">
        <div class="stop-art"><img :src="t.byId.get(stop.id)?.preview" alt="" loading="lazy"><span aria-hidden="true">{{i+complete.length+1}}</span></div>
        <div class="stop-title">
          <strong :id="'stop-'+stop.id">{{titleOf(t.byId.get(stop.id)!)}}</strong>
          <span class="muted">{{stop.minutes}} 分钟</span>
        </div>
        <div v-if="left.length>1" class="flex">
          <Button variant="ghost" size="icon" :disabled="!i" aria-label="上移" :aria-describedby="'stop-'+stop.id" @click="move(stop.id,-1)"><ArrowUp :size="16"/></Button>
          <Button variant="ghost" size="icon" :disabled="i===left.length-1" aria-label="下移" :aria-describedby="'stop-'+stop.id" @click="move(stop.id,1)"><ArrowDown :size="16"/></Button>
        </div>
        <div class="stop-detail">
          <p class="muted">{{stop.why}}</p><p class="question">{{stop.question}}</p>
          <div v-if="!edit" class="stop-actions">
            <Button variant="outline" size="sm" @click="emit('open',t.byId.get(stop.id)!)"><BookOpen :size="15"/>查看档案</Button>
            <Button variant="link" @click="t.done(stop.id)">已看完</Button><Button variant="link" @click="skip(stop.id)">跳过</Button>
            <Button variant="link" v-if="choices.length" @click="replaceStop(stop.id)"><Repeat2 :size="14"/>换一件</Button>
          </div>
        </div>
      </li>
    </TransitionGroup>
    <div v-if="preview" class="confirm">
      <Button @click="apply">确认计划<ArrowRight :size="17"/></Button>
    </div>
  </section>
  <template v-if="!edit">
    <div class="footprint-title">
      <h3 class="section-name">参观足迹</h3>
      <Button variant="link" @click="emit('browse')">探索馆藏<ArrowRight :size="16"/></Button>
    </div>
    <p class="muted" v-if="!t.visited.length">打开文物档案就会在这里留下足迹。</p>
    <div v-else class="footprints">
      <Button variant="plain" v-for="a in t.visited" :key="a.id" @click="emit('open',a)">
        <img :src="a.preview" alt="" loading="lazy">{{titleOf(a)}}<ChevronRight class="ml-auto" :size="16"/>
      </Button>
    </div>
  </template>
</section>
</template>
<style scoped>
.trip{font-variant-numeric:tabular-nums}
.trip form,.ledger,.stations{animation:trip-in .34s var(--ease)}
@keyframes trip-in{from{opacity:.35;transform:translateY(5px)}}
fieldset,.field-name label{min-width:0}
.request-label{display:block;font:700 clamp(1.16rem,3.8vw,1.4rem)/1.5 var(--serif);letter-spacing:.02em;text-wrap:balance}
.request{position:relative;color:var(--muted);margin-top:12px}
.request svg{position:absolute;left:1rem;top:50%;translate:0 -50%;color:var(--pine);pointer-events:none}
.request input{padding-left:3rem;min-height:3.25rem;font-size:1rem;background:var(--paper);border-radius:1rem}
.request input:focus{background:var(--surface)}
.request-note{margin-top:6px}
.field-name{margin:22px 0 7px;font-weight:600}
.field-name .muted{margin-left:6px}
.duration{display:flex;flex-wrap:wrap;align-items:center;gap:12px}
.duration label{display:flex;align-items:center;gap:8px;color:var(--muted);white-space:nowrap;min-width:0}
.duration input{width:5.5rem}
.segments{position:relative;isolation:isolate;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));flex:1 1 14rem;padding:3px;background:var(--soft);border-radius:14px}
.segments::before{
  content:'';position:absolute;z-index:-1;inset:3px auto 3px 3px;width:calc((100% - 6px)/3);
  background:var(--surface);border-radius:11px;box-shadow:0 2px 6px #081f1514,0 0 0 1px #081f1508;
  transform:translateX(calc(max(0,var(--selected)) * 100%));transition:transform .38s var(--settle),opacity .16s;
}
.segments:not(:has([aria-pressed=true]))::before{opacity:0}
.segments button{min-height:38px;border-radius:11px;color:var(--muted)}
.segments button[aria-pressed=true]{color:var(--pine);font-weight:650}
.segments button:hover{color:var(--ink)}
.pair{margin-bottom:18px}
.pair select{font-weight:400;text-overflow:ellipsis}
.plan-actions,.confirm{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end;margin-top:24px}
.ledger{
  isolation:isolate;position:relative;display:flex;align-items:center;flex-wrap:wrap;
  gap:1.75rem;overflow:hidden;border-radius:20px;margin:0 0 24px;padding:1.75rem;
  color:#f5f1e4;background:linear-gradient(110deg,#123932,#1d5346);
}
.ledger>svg{position:absolute;z-index:-1;right:-2rem;top:50%;translate:0 -50%;width:17rem;stroke:#edd39b;opacity:.22;stroke-width:1.1}
.ledger span{display:flex;align-items:baseline;gap:.42rem}
.ledger b{font-size:2rem;font-weight:550;line-height:1.2;color:#ffe6b3}
.ledger button{margin-left:auto;background:#f8e3b4;color:#17372f;border:none}
.ledger button:hover:enabled{background:#ffedc9}
.ledger :focus-visible{outline-color:#ffe6b3}
.itinerary-heading,.footprint-title{display:flex;align-items:center;justify-content:space-between;gap:6px 16px;flex-wrap:wrap}
.itinerary-heading span{display:flex;align-items:center;gap:6px;font:500 .875rem/1.6 system-ui,sans-serif;color:var(--pine)}
.progress{height:4px;background:var(--soft);border-radius:2px;margin-bottom:1rem}
.progress span{display:block;height:100%;transform-origin:left;border-radius:inherit;background:var(--accent);transition:transform .48s var(--ease)}
.done{display:flex;align-items:center;gap:8px;margin:8px 0;animation:mark-done .28s var(--ease)}
.done svg{color:var(--pine)}
@keyframes mark-done{from{opacity:0;transform:translateY(5px)}}
.stop{display:grid;grid-template-columns:88px minmax(0,1fr) auto;align-items:center;gap:4px 20px;padding:18px 0;border-bottom:1px solid var(--line)}
.stop img,.footprints img{object-fit:contain;border-radius:12px;background:#fff;padding:4px;box-shadow:var(--photo-shadow)}
.stop-art{position:relative;grid-row:1/3;align-self:start;margin-top:5px}
.stop-art img{width:100%;aspect-ratio:1;padding:8%}
.stop-art span{
  position:absolute;top:-5px;left:-4px;display:grid;place-items:center;
  min-width:1.4rem;padding-inline:4px;border-radius:99px;color:var(--pine);background:var(--soft);
  font-size:.78rem;font-weight:600;line-height:1.4rem;
}
.stop:first-child .stop-art span{color:var(--on-accent);background:var(--accent)}
.stop-title{display:flex;align-items:baseline;flex-wrap:wrap;gap:0 10px}
.stop-title strong{font:700 1.18rem/1.5 var(--serif)}
.stop-detail{grid-column:2/-1}
.question{margin-top:6px;font-weight:500}
.stop-actions{display:flex;align-items:center;gap:6px 16px;flex-wrap:wrap;margin-top:14px}
.stop-actions .link{min-height:36px}
.station-move{transition:transform .4s var(--settle)}
.station-enter-active{transition:transform .34s var(--ease),opacity .24s}
.station-enter-from{opacity:0;transform:translateY(7px)}
.confirm svg,.footprints svg{transition:transform .35s var(--ease)}
.confirm button:hover svg,.footprints button:hover svg{transform:translateX(3px)}
.footprint-title{margin:20px 0 8px}
.footprint-title h3{margin:0}
.footprints{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:6px 14px}
.footprints button{display:flex;align-items:center;gap:12px;padding:8px;text-align:left;border-radius:14px}
.footprints button:hover{background:var(--soft)}
.footprints img{width:48px;height:48px;flex:none}
.footprints svg{color:var(--muted)}
@media(min-height:600px){
  .confirm{position:sticky;bottom:0;background:var(--surface);padding-block:12px;margin-top:0;box-shadow:0 -8px 10px var(--surface)}
  .stations .icon{scroll-margin-block:90px}
}
@media(max-width:550px){
  .stop{grid-template-columns:54px minmax(0,1fr) auto;gap:10px}
  .stop-art{grid-row:auto}
  .stop-art span{min-width:1.1rem;line-height:1.1rem;font-size:.7rem}
  .stop-detail{grid-column:1/-1}
  .stop-title{flex-direction:column}
  .stop-title strong{font-size:1rem}
  .stop-actions{column-gap:12px}
  .ledger{gap:16px 20px;padding:20px}
  .ledger b{font-size:1.75rem}
  .ledger button,.confirm button,.plan-actions:has(:only-child) button{width:100%}
  .plan-actions .btn{padding-inline:12px;flex:1}
  .segments button,.stop-actions .link,.trip .icon{min-height:44px}
  .duration label{flex:1 1 10rem}
  .duration input{flex:1;min-width:0}
}
@media(max-width:380px){
  .ledger{padding:16px;gap:14px}
  .stop-actions{gap:4px 10px}
  .stop-actions .small-btn{padding-inline:9px}
  .stop-actions svg{display:none}
}
@container site (max-width:19rem){
  .request svg{left:14px}
  .request input{padding-left:44px;min-height:2.75rem}
  .duration input{padding-inline:8px}
  .confirm{position:static;box-shadow:none}
  .stop{grid-template-columns:54px minmax(0,1fr)}
  .stop-title+.flex{grid-column:1/-1;justify-content:end}
}
</style>
