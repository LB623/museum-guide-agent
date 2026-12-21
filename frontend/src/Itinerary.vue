<script setup lang="ts">
import {computed, ref} from 'vue'
import {Check, ArrowUp, ArrowDown, ArrowRight, Route, X, Repeat2, BookOpen, Ticket, RefreshCw} from 'lucide-vue-next'
import {type Card, useGallery, checked, post} from './store'
import {useVisit, titleOf, stopFor, type Plan} from './visit'
import {matches, planIntent, themeLabel} from './planIntent'
const emit=defineEmits<{open:[card:Card],reset:[],browse:[]}>()
const t=useVisit(),g=useGallery(),s=t.state
const keep=ref(true)
const edit=computed(()=>t.surface==='plan')
const text=ref(''), budget=ref(s.plan.budget),theme=ref(s.plan.theme),first=ref('')
const error=ref(''),info=ref(''),preview=ref<Plan>(),resetting=ref(false),pending=ref(false)
const themes=computed(()=>[...new Set([...g.categories,...g.dynasties,...g.cards.flatMap(c=>c.tags),
  ...(g.materials.includes('金')?['黄金']:[])])])
const displayed=computed(()=>preview.value||s.plan)
const left=computed(()=>displayed.value.stops.filter(p=>!s.done.includes(p.id)))
const total=computed(()=>left.value.reduce((n,v)=>n+v.minutes,0))
const complete=computed(()=>displayed.value.stops.filter(p=>s.done.includes(p.id)))
const available=computed(()=>g.cards.filter(c=>!s.seen.includes(c.id)&&!s.skipped.includes(c.id)&&!s.done.includes(c.id)))
const current=computed(()=>s.plan.stops.some(p=>p.id===s.current&&!s.done.includes(p.id))?t.byId.get(s.current):undefined)
const kept=computed(()=>keep.value?current.value:undefined)
const choose=computed(()=>{
  const pool=available.value.slice()
  if(kept.value)pool.unshift(kept.value)
  return pool.filter(a=>matches(a,theme.value))
})
const choices=computed(()=>available.value.filter(a=>matches(a,s.plan.theme)&&!s.plan.stops.some(i=>i.id===a.id)))

// A manual correction overrides just that part of the last request, including after errors.
type Field='budget'|'theme'|'first'
const corrected=new Set<Field>()
function clear(){preview.value=undefined;info.value=error.value=''}
function newRequest(){corrected.clear();clear()}
function manual(field:Field){
  corrected.add(field)
  if(field==='theme'){first.value='';corrected.add('first')}
  clear()
}
function editPlan(){
  t.show('plan')
  budget.value=total.value||s.plan.budget
  theme.value=s.plan.theme
  text.value=first.value=''
  keep.value=true
  newRequest()
}
async function generate(){
  clear()
  const q=text.value.trim()
  const intent=planIntent(q,g.cards,themes.value)
  if(intent.theme!==undefined&&!corrected.has('theme')){
    if(!corrected.has('first')&&(intent.theme.length!==theme.value.length||intent.theme.some((v,i)=>v!==theme.value[i])))first.value=''
    theme.value=intent.theme
  }
  if(intent.first&&!corrected.has('first'))first.value=intent.first
  if(!corrected.has('budget')){
    if(intent.conflict){error.value='时间条件冲突，请只保留一个时长（'+intent.conflict+'）。';return}
    if(intent.minutes!==undefined)budget.value=intent.minutes
  }
  if(!Number.isSafeInteger(budget.value)||budget.value<1){error.value='请输入大于 0 的整数分钟。';return}
  if(intent.needsModel&&!corrected.has('theme')){
    if(!g.status?.configured.chat){error.value='暂时没听懂这个主题，请从下方选择。';return}
    pending.value=true
    try{
      const result=await (await checked('tour-intent',post({request:q}))).json()
      if(!result.theme&&!result.minutes&&!result.first){error.value='没有匹配的主题，请换个说法或手动选择。';return}
      if(result.theme)theme.value=[result.theme]
      if(result.first&&!corrected.has('first'))first.value=result.first
      if(intent.minutes===undefined&&!corrected.has('budget')&&Number.isSafeInteger(result.minutes)&&result.minutes>0)
        budget.value=result.minutes
    }catch{error.value='暂时不能理解这句话，请手动选择时间和主题。';return}
    finally{pending.value=false}
  }
  if(q&&intent.minutes===undefined)info.value='请确认下面的时间和主题，可以修改后重新生成。'
  const minutesLeft=budget.value,label=themeLabel(theme.value),retained=kept.value
  if(retained&&!matches(retained,theme.value)){
    error.value='正在看的“'+titleOf(retained)+'”不符合“'+label+'”，请修改主题或取消保留这一站。';return
  }
  if(theme.value.length>1&&!g.cards.some(a=>matches(a,theme.value))){
    error.value='这些条件无法同时满足（'+label+'），请修改主题或放宽筛选。';return
  }
  if(theme.value.length&&!choose.value.length){
    error.value='当前馆藏没有符合“'+label+'”的未看文物，请放宽筛选。';return
  }
  if(first.value&&!choose.value.some(c=>c.id===first.value)){
    error.value='首站“'+titleOf(t.byId.get(first.value)!)+'”已看过、已跳过或不符合主题“'+label+'”，请换一件或改为自动选择。';return
  }
  const pool=choose.value.slice()
  if(!pool.length){error.value='可选文物都已看过或跳过了。可以查看本次参观，或开始新参观。';return}
  const n=Math.min(pool.length,Math.ceil(minutesLeft/4))
  const order=[first.value,retained?.id,...s.plan.stops.map(p=>p.id)]
  if(n===1&&retained&&first.value&&first.value!==retained.id){
    order.unshift(retained.id)
    info.value='本次只安排一站，优先保留“'+titleOf(retained)+'”。如需更换首站，请取消保留。'
  }
  const rank=(a:Card)=>order.includes(a.id)?order.indexOf(a.id):999
  pool.sort((a,b)=>rank(a)-rank(b))
  const stops=pool.slice(0,n).map((a,i)=>stopFor(a,Math.floor(minutesLeft/n)+(i>=n-minutesLeft%n?1:0)))
  preview.value={budget:minutesLeft,theme:theme.value,stops:[...s.plan.stops.filter(p=>s.done.includes(p.id)),...stops]}
  text.value=''
  corrected.clear()
}
function move(id:string,dir:number){
  const other=left.value[left.value.findIndex(p=>p.id===id)+dir]
  if(!other)return
  const all=displayed.value.stops,a=all.findIndex(p=>p.id===id),b=all.indexOf(other)
  ;[all[a],all[b]]=[all[b],all[a]]
}
function apply(){
  if(preview.value)s.plan=preview.value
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
  <header class="dialog-title"><h2>{{edit?'帮我规划':'本次参观'}}</h2><button class="icon" aria-label="关闭" @click="t.show('')"><X/></button></header>
  <form v-if="edit" @submit.prevent="generate" novalidate>
    <p class="intro">想看什么，有多少时间？按兴趣安排讲解顺序，时长不含步行。</p>
    <fieldset :disabled="pending">
      <input class="field w-full my-3" v-model="text" @input="newRequest" maxlength="240" aria-label="导览需求" placeholder="例如，十分钟看青铜器，四羊方尊先看">
      <div class="flex gap-2 items-center flex-wrap">
        <button type="button" class="small-btn" v-for="n in [5,10,20]" :key="n" :aria-pressed="budget===n" @click="budget=n;manual('budget')">{{n}} 分钟</button>
        <label><input class="field w-21" aria-label="自定义分钟" type="number" min="1" step="1" v-model.number="budget" @input="manual('budget')"> 分钟</label>
      </div>
      <div class="pair my-3">
        <label>主题<select class="field w-full" aria-label="主题" v-model="theme" @change="manual('theme')">
          <option :value="[]">全部馆藏</option>
          <option v-if="theme.length&&(theme.length>1||!themes.includes(theme[0]))" :value="theme">{{themeLabel(theme)}}</option>
          <option v-for="k in themes" :key="k" :value="[k]">{{themeLabel([k])}}</option>
        </select></label>
        <label>首站<select class="field w-full" aria-label="首站" v-model="first" @change="manual('first')"><option value="">自动选择</option><option v-for="a in choose" :key="a.id" :value="a.id">{{titleOf(a)}}</option></select></label>
      </div>
      <label v-if="current" class="mb-3 block"><input type="checkbox" v-model="keep" @change="first='';manual('first')"> 保留正在看的一站（{{titleOf(current)}}）</label>
      <p class="muted mb-3">可直接手动选。复杂描述可能发给 DeepSeek 解析，请勿填写个人信息。</p>
      <button class="btn primary" type="submit"><Route :size="17"/>{{pending?'正在理解需求…':s.plan.stops.length?'预览调整':'生成计划'}}</button>
      <button class="btn" v-if="s.plan.stops.length" @click="t.show('visit');clear()" type="button">保留原计划</button>
    </fieldset>
    <p role="alert" v-if="error" class="error">{{error}} <button type="button" class="underline" @click="text=first='';theme=[];newRequest()">清除条件</button></p>
    <p v-if="info" class="intro">{{info}}</p>
  </form>
  <template v-else>
    <div class="ledger"><span>看过 <b>{{t.visited.length}}</b> 件</span><span>已提问 <b>{{s.questions}}</b> 次</span>
      <button class="small-btn" @click="t.show('report')"><Ticket :size="16"/>生成纪念卡</button></div>
    <div class="flex items-center justify-between gap-3">
      <button class="btn primary" @click="editPlan"><Route :size="17"/>{{s.plan.stops.length?'调整计划':'帮我规划'}}</button>
      <button class="link" v-if="!resetting" @click="resetting=true"><RefreshCw :size="15"/>开始新参观</button>
    </div>
    <div class="notice" v-if="resetting">清除本次进度、对比和问答记录？收藏会保留。<div class="mt-2 flex gap-3"><button class="small-btn" @click="emit('reset')">确认开始新参观</button><button @click="resetting=false">取消</button></div></div>
  </template>
  <template v-if="(preview||!edit)&&displayed.stops.length">
    <h3 class="section-name">{{themeLabel(displayed.theme)}}　{{left.length?'还剩 '+total+' 分钟':'计划已完成'}}</h3>
    <p v-for="stop in complete" :key="stop.id" class="muted flex items-center gap-2 mb-2"><Check :size="16"/>{{titleOf(t.byId.get(stop.id)!)}}　已完成</p>
    <div class="stop" v-for="(stop,i) in left" :key="stop.id">
      <img :src="t.byId.get(stop.id)?.cover" alt="">
      <div class="min-w-0">
        <div class="flex items-center gap-3"><strong>{{titleOf(t.byId.get(stop.id)!)}}</strong><span class="muted">{{stop.minutes}} 分钟</span>
        <button class="icon ml-auto" :disabled="!i" aria-label="上移" @click="move(stop.id,-1)"><ArrowUp :size="15"/></button>
        <button class="icon" :disabled="i===left.length-1" aria-label="下移" @click="move(stop.id,1)"><ArrowDown :size="15"/></button></div>
        <p class="muted">{{stop.why}}</p><p class="my-1">{{stop.question}}</p>
        <div v-if="!edit" class="flex gap-3 items-center flex-wrap mt-2">
          <button class="small-btn" @click="emit('open',t.byId.get(stop.id)!)"><BookOpen :size="15"/>查看档案</button>
          <button class="link" @click="t.done(stop.id)">已看完</button><button class="link" @click="skip(stop.id)">跳过</button>
          <button class="link" v-if="choices.length" @click="replaceStop(stop.id)"><Repeat2 :size="13"/>换一件</button>
        </div>
      </div>
    </div>
    <button v-if="preview" class="btn primary mt-4" @click="apply">确认计划<ArrowRight :size="17"/></button>
  </template>
  <template v-if="!edit">
    <h3 class="section-name">参观足迹</h3>
    <div class="flex flex-wrap gap-2">
      <button v-for="a in t.visited" :key="a.id" class="small-btn" @click="emit('open',a)">{{titleOf(a)}}</button>
      <span class="muted" v-if="!t.visited.length">打开文物档案就会在这里留下足迹。</span>
      <button class="link" @click="emit('browse')">探索馆藏<ArrowRight :size="16"/></button>
    </div>
  </template>
</section>
</template>
<style scoped>
.ledger{display:flex;align-items:center;gap:18px;margin:18px 0;padding:15px 0;border-block:1px solid var(--line);flex-wrap:wrap}
.ledger b{font:26px Georgia;color:var(--pine)}
.ledger button{margin-left:auto}
.stop{display:grid;grid-template-columns:78px minmax(0,1fr);gap:16px;padding:14px 0;border-bottom:1px solid var(--line)}
.stop img{width:78px;height:93px;object-fit:cover;border-radius:6px;margin-top:5px}
.stop .icon{width:23px;height:26px}
@media(max-width:550px){.stop{display:block}.stop img{display:none}.ledger{gap:8px}.ledger b{font-size:20px}.ledger .small-btn{padding:0 8px}}
</style>
