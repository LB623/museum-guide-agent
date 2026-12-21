<script setup lang="ts">
import {computed,ref} from 'vue'
import {ArrowLeft, Network, List, Minus, Plus, Locate, ExternalLink, Columns2, X} from 'lucide-vue-next'
import {useGallery,type Card} from './store'
import {useVisit,titleOf} from './visit'
const emit=defineEmits<{open:[card:Card]}>()
const g=useGallery(), t=useVisit()
const center=computed(()=>t.byId.get(t.graphId)!)
const history=ref<{id:string,edge:string}[]>([])
const list=ref(matchMedia('(max-width:780px)').matches)
const zoom=ref(Math.min(1,(innerWidth*.94-38)/556)),dx=ref(0),dy=ref(0),active=ref('')
type Edge={type:string,relation:string,value:string,evidence:string,url:string}
function edges(c:Card):Edge[]{
  const result:Edge[]=[]
  function add(type:string,relation:string,value:string,evidence:string,url=c.source){
    result.push({type,relation,value,evidence,url})
  }
  add('门类','所属门类',c.category,'门类 · '+c.category)
  add('时代','所属朝代',c.dynasty,'时代 · '+c.period)
  if(c.id==='nmc-247375')add('人物','作器者','盂','内壁铭文记载周康王对盂的训诰和赏赐，盂铸造此鼎。','https://www.chnmuseum.cn/portals/0/web/zt/202106dayuding/')
  if(c.id==='nmc-250991')add('地点','出土地','湖南宁乡','出土记录 · 湖南宁乡','https://www.chnmuseum.cn/portals/0/web/zt/100n/guobao_content-8.html?id=30')
  if(c.id==='nmc-250991'||c.id==='nmc-250872')add('用途','用于','盛酒','用途 · 尊是盛酒器')
  return result
}
const key=(e:Edge)=>e.type+'-'+e.value
const links=computed(()=>edges(center.value))
const focus=computed(()=>links.value.find(e=>key(e)===active.value)||links.value[0])
const nodes=computed(()=>links.value.map((e,i)=>{
  const angle=(links.value.length===2?0:-Math.PI/2)+2*Math.PI*i/links.value.length
  return {...e,x:Math.cos(angle)*212,y:Math.sin(angle)*160}
}))
const related=computed(()=>g.cards.map(card=>({card,e:edges(card).find(edge=>key(edge)===key(focus.value))})).filter(r=>r.e&&r.card.id!==t.graphId))
function recenter(){zoom.value=Math.min(1,(innerWidth*.94-38)/556);dx.value=dy.value=0}
function step(c:Card){
  history.value.push({id:t.graphId,edge:active.value})
  t.graphId=c.id;active.value='';recenter()
}
function back(){
  const last=history.value.pop()
  if(last){t.graphId=last.id;active.value=last.edge;recenter()}
  else t.show('')
}
let drag:{x:number,y:number}|undefined
function start(e:PointerEvent){
  if((e.target as HTMLElement).closest('button'))return
  drag={x:e.clientX-dx.value,y:e.clientY-dy.value}
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function move(e:PointerEvent){
  if(drag){dx.value=e.clientX-drag.x;dy.value=e.clientY-drag.y}
}
</script>
<template>
<section class="tool-sheet graph">
  <header class="dialog-title">
    <div class="flex items-center gap-2"><button class="icon" aria-label="上一步" @click="back"><ArrowLeft :size="19"/></button><h2>探索关联</h2></div>
    <div class="flex items-center gap-2">
      <button class="small-btn" @click="list=!list"><Network v-if="list" :size="16"/><List v-else :size="16"/>{{list?'图谱':'关系列表'}}</button>
      <button class="icon" aria-label="关闭" @click="t.show('')"><X/></button>
    </div>
  </header>
  <div class="workspace">
    <div>
      <div v-if="!list" class="plot">
        <div class="pan" @pointerdown="start" @pointermove="move" @pointerup="drag=undefined" @pointercancel="drag=undefined">
          <div class="plane" :style="{transform:'translate('+dx+'px,'+dy+'px) scale('+zoom+')'}">
            <svg width="600" height="430" viewBox="-300 -215 600 430"><line v-for="n in nodes" :key="key(n)" :x2="n.x" :y2="n.y" :stroke="key(n)===key(focus)?'#246653':'#95a79f'" stroke-width="1.3"/></svg>
            <button class="node core" @click="emit('open',center)"><img :src="center.cover" alt="">{{titleOf(center)}}</button>
            <template v-for="n in nodes" :key="key(n)">
              <button class="node edge" @click="active=key(n)" :style="{left:n.x*.51+'px',top:n.y*.51+'px'}">{{n.relation}}</button>
              <button class="node entity" :data-type="n.type" :aria-pressed="key(n)===key(focus)" @click="active=key(n)" :style="{left:n.x+'px',top:n.y+'px'}"><small>{{n.type}}</small>{{n.value}}</button>
            </template>
          </div>
        </div>
        <div class="controls flex"><button class="icon" aria-label="缩小" @click="zoom=Math.max(.45,zoom-.15)"><Minus :size="17"/></button><button class="icon" aria-label="回到中心" @click="recenter"><Locate :size="17"/></button><button class="icon" aria-label="放大" @click="zoom=Math.min(2,zoom+.15)"><Plus :size="17"/></button></div>
      </div>
      <div class="list" v-else>
        <h3 class="section-name">{{center.name}}</h3>
        <button v-for="n in nodes" :key="key(n)" class="small-btn" :aria-pressed="key(n)===key(focus)" @click="active=key(n)">{{n.relation}}　{{n.value}}</button>
      </div>
      <div class="flex flex-wrap gap-2 mt-3 items-center">
        <button class="small-btn" @click="emit('open',center)">{{titleOf(center)}} · 查看档案</button>
        <button class="small-btn" @click="t.add(center.id)">{{t.state.compare.includes(center.id)?'已加入':'加入对比'}}</button>
        <button v-if="t.selected.length" class="link" @click="t.show('compare')"><Columns2 :size="15"/>查看对比 · {{t.selected.length}}</button>
      </div>
    </div>
    <div class="related">
      <h3>{{titleOf(center)}} · {{focus.relation}}</h3>
      <a :href="focus.url" target="_blank" rel="noreferrer">{{focus.evidence}} <ExternalLink :size="13"/></a>
      <p class="muted mt-4">{{focus.value}}　另有 {{related.length}} 件关联藏品</p>
      <div v-for="{card,e} in related" :key="card.id" class="row">
        <button class="flex items-center gap-3 text-left" @click="step(card)"><img :src="card.cover" alt=""><strong>{{titleOf(card)}}</strong></button>
        <a :href="e!.url" target="_blank" rel="noreferrer">{{e!.evidence}} <ExternalLink :size="13"/></a>
        <div class="flex gap-4 mt-2">
          <button class="link" @click="step(card)">展开</button>
          <button class="link" @click="emit('open',card)">查看档案</button>
          <button class="link" @click="t.add(card.id)">{{t.state.compare.includes(card.id)?'已加入':'加入对比'}}</button>
        </div>
      </div>
      <button v-if="!related.length" class="link mt-4" @click="back">暂无更多关联，返回上一步</button>
    </div>
  </div>
</section>
</template>
<style scoped>
.graph{width:min(975px,94vw)}
.workspace{margin-top:20px;display:grid;grid-template-columns:minmax(0,1.85fr) minmax(250px,1fr);gap:22px}
.plot,.list{position:relative;border-radius:12px;background:#f0f2eb;padding:20px}
.list button{display:flex;justify-content:flex-start;width:100%;margin-bottom:9px}
.plot{height:430px;background-image:radial-gradient(#a4ac932e 1px,transparent 1px);background-size:16px 16px}
.pan{position:absolute;inset:0;overflow:hidden;touch-action:none;cursor:grab;user-select:none}
.pan:active{cursor:grabbing}
.plane{position:absolute;top:50%;left:50%}
.plane svg{position:absolute;left:-300px;top:-215px}
.node,.node:active:not(:disabled){position:absolute;transform:translate(-50%,-50%);background:#fdfcf8;white-space:nowrap;color:var(--pine)}
.core{border-radius:50%;height:112px;width:112px;box-shadow:0 0 0 1px #ccb891,0 0 0 5px #ccb89135;font-weight:600}
.core img{width:60px;height:60px;object-fit:cover;margin:0 auto 4px;border-radius:50%}
.edge{font-size:12px;background:#f0f2eb;padding:3px}
.entity{font-size:16px;padding:9px 15px;border:1px solid #99b2a6;border-radius:12px}
.entity small{display:block;font-size:11px;opacity:.82}
.entity[data-type="时代"]{border-radius:50%;min-width:75px}
.entity[data-type="人物"]{border-radius:50% 50% 5px 5px}
.entity[data-type="用途"]{border-radius:30px}
.entity[data-type="地点"]{border-radius:0}
.entity[aria-pressed=true]{background:var(--pine);color:#fff}
.controls{position:absolute;bottom:8px;right:8px;background:#fff;border-radius:20px}
.related{max-height:490px;overflow:auto;padding:4px}
.related h3{font-size:20px;line-height:1.5;color:var(--pine)}
.related a{font-size:13px;color:#876336;display:inline;line-height:1.9}
.related a svg{display:inline-block}
.row{padding:13px 0;border-top:1px solid var(--line);margin-top:8px}
.row img{height:46px;width:46px;object-fit:cover;border-radius:6px}
@media(max-width:890px){.workspace{grid-template-columns:1fr}.related{max-height:none}}
@media(min-width:891px) and (max-width:1000px){.plane{zoom:.84}}
</style>
