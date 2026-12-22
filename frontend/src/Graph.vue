<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {computed,ref,watch} from 'vue'
import {ArrowLeft, Network, List, Minus, Plus, Locate, ExternalLink, Columns2, X, Check, ChevronRight} from '@lucide/vue'
import {useGallery,type Card} from './store'
import {useVisit,titleOf} from './visit'
const emit=defineEmits<{open:[card:Card]}>()
const g=useGallery(), t=useVisit()
const center=computed(()=>t.byId.get(t.graphId)!)
const history=ref<{id:string,edge:string}[]>([])
const list=ref(matchMedia('(max-width:780px)').matches)
const plot=ref<HTMLElement>(),results=ref<HTMLElement>()
const compact=ref(false)
const zoom=ref(1),dx=ref(0),dy=ref(0),active=ref('')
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
  // Keep labels at reading size on phones by putting two-node graphs on a vertical axis.
  if(compact.value){
    const side=links.value.length>2&&i%2===1||links.value.length===3&&i===2
    return {...e,x:side?(i===1?110:-110):0,y:i===0?-124:!side?124:links.value.length===3?72:0}
  }
  const angle=(links.value.length===2?0:-Math.PI/2)+2*Math.PI*i/links.value.length
  return {...e,x:Math.cos(angle)*212,y:Math.sin(angle)*160}
}))
const related=computed(()=>g.cards.map(card=>({card,e:edges(card).find(edge=>key(edge)===key(focus.value))})).filter(r=>r.e&&r.card.id!==t.graphId))
function recenter(){
  if(!plot.value?.clientWidth)return
  compact.value=plot.value.clientWidth<500
  zoom.value=compact.value?Math.min(1,plot.value.clientWidth/300):Math.min(1,plot.value.clientWidth/580,plot.value.clientHeight/430)
  dx.value=dy.value=0
}
watch(plot,(el,_,cleanup)=>{
  if(!el)return
  recenter()
  const resize=new ResizeObserver(()=>{if(el.clientWidth)recenter()})
  resize.observe(el)
  cleanup(()=>resize.disconnect())
},{flush:'post'})
watch(focus,()=>results.value?.scrollTo(0,0))
function step(c:Card){
  history.value.push({id:t.graphId,edge:active.value})
  t.graphId=c.id;active.value='';recenter()
}
function back(){
  const last=history.value.pop()
  if(last){t.graphId=last.id;active.value=last.edge;recenter()}
  else t.show('')
}
const drag=ref<{x:number,y:number}>()
function start(e:PointerEvent){
  if((e.target as HTMLElement).closest('button'))return
  drag.value={x:e.clientX-dx.value,y:e.clientY-dy.value}
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}
function move(e:PointerEvent){
  if(drag.value){dx.value=e.clientX-drag.value.x;dy.value=e.clientY-drag.value.y}
}
</script>
<template>
<section class="tool-sheet graph">
  <header class="dialog-title">
    <div class="flex items-center gap-2"><Button variant="ghost" size="icon" aria-label="上一步" @click="back"><ArrowLeft :size="19"/></Button><h2>探索关联</h2></div>
    <div class="flex items-center gap-2">
      <Button variant="outline" size="sm" @click="list=!list"><Network v-if="list" :size="16"/><List v-else :size="16"/>{{list?'图谱':'关系列表'}}</Button>
      <Button variant="ghost" size="icon" aria-label="关闭" @click="t.show('')"><X/></Button>
    </div>
  </header>
  <div class="workspace">
    <div>
      <div v-if="!list" ref="plot" class="plot" :class="{compact}">
        <div class="pan" :class="{dragging:drag}" @pointerdown="start" @pointermove="move" @lostpointercapture="drag=undefined">
          <div class="plane" :style="{transform:'translate('+dx+'px,'+dy+'px) scale('+zoom+')'}">
            <svg width="600" height="430" viewBox="-300 -215 600 430" aria-hidden="true"><line v-for="n in nodes" :key="key(n)" :x2="n.x" :y2="n.y" :class="{selected:key(n)===key(focus)}"/></svg>
            <Button variant="plain" class="node core" :class="{wide:nodes.length===2}" @click="emit('open',center)"><img :key="center.id" :src="center.cover" alt="">{{titleOf(center)}}</Button>
            <template v-for="n in nodes" :key="key(n)">
              <Button variant="plain" class="node edge" :class="{side:n.x}" :aria-pressed="key(n)===key(focus)" @click="active=key(n)" :style="{left:n.x*.54+'px',top:n.y*.54+'px'}">{{n.relation}}</Button>
              <Button variant="plain" class="node entity" :class="{side:n.x}" :data-type="n.type" :aria-pressed="key(n)===key(focus)" @click="active=key(n)" :style="{left:n.x+'px',top:n.y+'px'}">
                <small><Check v-if="key(n)===key(focus)" :size="13"/>{{n.type}}</small>{{n.value}}
              </Button>
            </template>
          </div>
        </div>
        <div class="controls flex"><Button variant="ghost" size="icon" aria-label="缩小" :disabled="zoom<=.45" @click="zoom=Math.max(.45,zoom-.15)"><Minus :size="17"/></Button><Button variant="ghost" size="icon" aria-label="回到中心" @click="recenter"><Locate :size="17"/></Button><Button variant="ghost" size="icon" aria-label="放大" :disabled="zoom>=2" @click="zoom=Math.min(2,zoom+.15)"><Plus :size="17"/></Button></div>
      </div>
      <div class="list" v-else>
        <h3><img :src="center.cover" alt="">{{center.name}}</h3>
        <Button variant="plain" v-for="n in nodes" :key="key(n)" :aria-pressed="key(n)===key(focus)" @click="active=key(n)">
          <span>{{n.relation}}</span> {{n.value}}<Check v-if="key(n)===key(focus)" :size="17"/>
        </Button>
      </div>
      <div class="flex flex-wrap gap-2 mt-3 items-center">
        <Button variant="outline" size="sm" @click="emit('open',center)">{{titleOf(center)}} · 查看档案</Button>
        <Button variant="outline" size="sm" @click="t.add(center.id)">{{t.state.compare.includes(center.id)?'已加入':'加入对比'}}</Button>
        <Button variant="link" v-if="t.selected.length" @click="t.show('compare')"><Columns2 :size="15"/>查看对比 · {{t.selected.length}}</Button>
      </div>
    </div>
    <div ref="results" class="related">
      <h3>{{titleOf(center)}} · {{focus.relation}}</h3>
      <a :href="focus.url" target="_blank" rel="noreferrer">{{focus.evidence}} <ExternalLink :size="13"/></a>
      <p class="muted mt-4" aria-live="polite">{{focus.value}}　另有 {{related.length}} 件关联藏品</p>
      <div v-for="{card,e} in related" :key="card.id" class="row">
        <Button variant="plain" class="related-item" @click="step(card)">
          <img :src="card.cover" alt="" loading="lazy"><strong>{{titleOf(card)}}</strong>
          <span>展开<ChevronRight :size="15"/></span>
        </Button>
        <a :href="e!.url" target="_blank" rel="noreferrer">{{e!.evidence}} <ExternalLink :size="13"/></a>
        <div class="flex gap-4">
          <Button variant="link" @click="emit('open',card)">查看档案</Button>
          <Button variant="link" @click="t.add(card.id)">{{t.state.compare.includes(card.id)?'已加入':'加入对比'}}</Button>
        </div>
      </div>
      <Button variant="link" v-if="!related.length" class="mt-4" @click="back">暂无更多关联，返回上一步</Button>
    </div>
  </div>
</section>
</template>
<style scoped>
.graph{width:min(1000px,94vw)}
.workspace{margin-top:22px;display:grid;grid-template-columns:minmax(0,1.85fr) minmax(260px,1fr);gap:24px}
.plot,.list{position:relative;border-radius:20px;background:var(--soft)}
.list{padding:12px}
.list h3{display:flex;align-items:center;gap:12px;margin:2px 4px 14px;font:700 1.125rem/1.45 var(--serif)}
.list button{display:flex;gap:18px;align-items:center;text-align:left;padding:10px 14px;border-radius:12px;width:100%;min-height:46px}
.list button span{min-width:4em;color:var(--muted)}
.list button svg{margin-left:auto}
.list button[aria-pressed=true]{background:var(--surface);color:var(--pine);font-weight:600}
.list button:hover{color:var(--pine)}
.plot{height:clamp(320px,54dvh,436px);background-image:radial-gradient(color-mix(in srgb,var(--pine) 14%,transparent) 1px,transparent 1px);background-size:19px 19px}
.pan{position:absolute;inset:0;overflow:hidden;touch-action:none;cursor:grab;user-select:none}
.pan.dragging{cursor:grabbing}
.plane{position:absolute;top:50%;left:50%;transition:transform .28s var(--ease)}
.dragging .plane{transition:none}
.plane>svg{position:absolute;left:-300px;top:-215px}
.plane line{stroke:var(--muted);opacity:.5;stroke-dasharray:4 4;transition:opacity .2s}
.plane .selected{stroke:var(--pine);stroke-width:2;stroke-dasharray:none;opacity:1}
.node{position:absolute;translate:-50% -50%;background:var(--surface);white-space:nowrap;color:var(--ink)}
.core,.entity,.controls{box-shadow:0 2px 8px #0b201510}
.core{width:126px;min-height:114px;white-space:normal;padding:10px 5px;border-radius:24px;font-weight:650;line-height:1.35;text-wrap:balance}
.core img,.row img,.list img{object-fit:contain;background:#fff;border-radius:12px;padding:3px}
.core img{width:64px;height:64px;margin:0 auto 6px;animation:reveal .25s var(--ease)}
@keyframes reveal{from{opacity:.3;transform:scale(.93)}}
.edge{font-size:13px;background:var(--soft);border-radius:10px;color:var(--muted);padding:6px}
.edge[aria-pressed=true]{color:var(--pine);font-weight:600}
.edge:hover{text-decoration:underline}
.entity{font-size:16px;min-width:88px;padding:9px 14px;border-radius:17px;font-weight:600}
.entity small{display:flex;justify-content:center;align-items:center;gap:3px;font-size:12px;font-weight:450}
.entity[data-type="时代"]{border-radius:50%}
.entity[data-type="人物"]{border-radius:44px 44px 9px 9px}
.entity[data-type="用途"]{border-radius:99px}
.entity[data-type="地点"]{border-radius:5px}
.entity[aria-pressed=true]{background:var(--accent);color:var(--on-accent)}
.core:hover,.entity:hover{box-shadow:0 0 0 2px var(--pine)}
.controls{position:absolute;bottom:12px;right:12px;background:var(--surface);border-radius:99px;padding:3px}
.plot.compact{height:398px}
.compact .pan{bottom:62px}
.compact .core{width:88px;min-height:84px;font-size:13px;padding:7px 3px;border-radius:16px}
.compact .core.wide{width:152px}
.compact .core img{width:48px;height:48px;margin-bottom:3px}
.compact .edge{font-size:12px;line-height:1.3;padding:5px 3px}
.compact .edge.side{writing-mode:vertical-rl}
.compact .entity{font-size:14px;min-width:74px;padding:6px}
.compact .entity.side{width:74px;white-space:normal}
.related{max-height:calc(clamp(320px,54dvh,436px) + 56px);overflow:auto;padding:4px 10px 4px 4px;scrollbar-width:thin}
.related h3{font-size:1.2rem;line-height:1.5}
.related a{display:inline-block;font-size:.8125rem;color:var(--muted);line-height:2.2}
.related a:hover{color:var(--pine);text-decoration:underline}
.related a svg{display:inline-block}
.row{border-top:1px solid var(--line);padding:14px 0 8px}
.row:first-of-type{margin-top:12px}
.row img,.list img{width:52px;height:52px;flex:none}
.row .link{min-height:32px}
.related-item{display:flex;width:100%;align-items:center;gap:12px;text-align:left;border-radius:10px}
.related-item:hover{color:var(--pine)}
.related-item strong{font:700 1.03rem/1.55 var(--serif)}
.related-item span{display:flex;align-items:center;white-space:nowrap;margin-left:auto;color:var(--pine);font-size:.8125rem}
@media(max-width:890px){
  .workspace{grid-template-columns:minmax(0,1fr);margin-top:16px}
  .related{max-height:none;padding-inline:4px}
  .row .link{min-height:42px}
}
@media(max-width:460px){
  .dialog-title>div{gap:2px}
  .dialog-title>div:last-child{flex:none}
  .dialog-title .small-btn{padding-inline:9px}
  .dialog-title .small-btn svg{display:none}
}
@media(max-width:360px){.graph .dialog-title h2{font-size:1.125rem}}
</style>
