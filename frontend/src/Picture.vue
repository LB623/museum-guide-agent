<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {ChevronLeft, ChevronRight, Crop, Maximize2, Minimize2, X, ExternalLink, ScanLine} from '@lucide/vue'
import type {Detail, Part, Selection} from './store'

const props=defineProps<{item:Detail, photo:string,online:boolean,sharePhoto:boolean, selection?:Selection,part:Part|null}>()
const emit=defineEmits<{visitor:[value:boolean],select:[selection?:Selection],drawing:[enabled:boolean],part:[value:Part|null]}>()
const chosen=ref(props.part?.id??props.item.images[0].id)
const image=ref<HTMLImageElement>()
const area=ref<HTMLElement>(),zoom=ref<HTMLButtonElement>(),angles=ref<HTMLElement>()
const expanded=ref(false), editing=ref(false), feedback=ref(''),locating=ref(false)
const reduced=matchMedia('(prefers-reduced-motion: reduce)')
const size=ref({width:1,height:1})
const crop=computed(()=>props.part?.image.crop)
const original=computed(()=>props.part?'/'+props.part.image.original:'')
const sources=computed(()=>[
  ...props.item.images.map((im,n)=>({...im,label:n?im.caption:'整体',part:null})),
  ...props.item.parts.map(part=>({...part.image,id:part.id,label:part.name,part})),
  ...(props.photo?[{id:'visitor',url:props.photo,caption:'我的照片',source:'',label:'我的照片',part:null}]:[])
])
const current=computed(()=>sources.value.find(i=>i.id===chosen.value)!)
const position=computed(()=>sources.value.indexOf(current.value))
const hotspots=computed(()=>chosen.value==='nmc-250991/i/0'?
  props.item.parts.filter(part=>part.image.crop&&['羊首与卷角','肩部盘龙'].includes(part.name)):[])
function highlight(part:Part){
  const el=image.value
  if(!el?.naturalWidth||!part.image.crop)return
  const [left,top,right,bottom]=part.image.crop
  select({x:left/el.naturalWidth,y:top/el.naturalHeight,w:(right-left)/el.naturalWidth,h:(bottom-top)/el.naturalHeight})
}
function readSize(){
  const el=image.value!
  size.value={width:el.naturalWidth,height:el.naturalHeight}
}
function shift(step:number){
  const n=sources.value.length
  chosen.value=sources.value[(position.value+step+n)%n].id
}
function moveTo(e:KeyboardEvent){
  const rail=angles.value
  if(!rail||e.altKey||e.ctrlKey||e.metaKey||!(e.target instanceof HTMLButtonElement))return
  const buttons=Array.from(rail.querySelectorAll('button'))
  const index=buttons.indexOf(e.target),n=buttons.length
  const target={ArrowRight:(index+1)%n,ArrowLeft:(index+n-1)%n,Home:0,End:n-1}[e.key]
  if(target===undefined)return
  e.preventDefault()
  buttons[target].focus({preventScroll:true})
  if(chosen.value===sources.value[target].id)revealAngle()
  else chosen.value=sources.value[target].id
}
function revealAngle(){
  const rail=angles.value
  const target=rail?.querySelector<HTMLElement>('[aria-pressed=true]')
  if(!rail||!target||rail.scrollWidth<=rail.clientWidth)return
  // Scroll only this strip, keeping the visitor's place in the archive.
  const delta=target.offsetLeft-rail.scrollLeft
  if(delta<5||delta+target.offsetWidth>rail.clientWidth-5){
    rail.scrollBy({left:delta+(target.offsetWidth-rail.clientWidth)/2,behavior:reduced.matches?'instant':'smooth'})
  }
}
function closePreview(e:KeyboardEvent){
  if(e.key!=='Escape')return
  if(expanded.value){e.preventDefault();expanded.value=false}
  else if(editing.value&&document.activeElement===area.value){e.preventDefault();cancel();zoom.value?.focus()}
}
let magnify:Animation|undefined
function finishZoom(){magnify?.cancel()}
onMounted(()=>{
  window.addEventListener('keydown',closePreview)
  window.addEventListener('resize',revealAngle)
  reduced.addEventListener('change',finishZoom)
  revealAngle()
})
onUnmounted(()=>{
  window.removeEventListener('keydown',closePreview)
  window.removeEventListener('resize',revealAngle)
  reduced.removeEventListener('change',finishZoom)
  finishZoom()
})
type Point={x:number,y:number}
type Rect=Point & {w:number,h:number}
const draft=ref<Rect>()
const anchor=ref<Point>(),aim=ref<Point>()
let drag:(Point & {from?:Rect,id:number})|undefined
const bounds=computed(()=>draft.value||props.selection?.region)
const outline=computed(()=>{
  const r=bounds.value
  return r?{left:r.x*100+'%',top:r.y*100+'%',width:r.w*100+'%',height:r.h*100+'%'}:{}
})
function clear(){
  drag=undefined;draft.value=anchor.value=aim.value=undefined;feedback.value=''
  emit('select')
}
function cancel(){clear();editing.value=false}
function edit(){
  editing.value=true
  nextTick(()=>area.value?.focus())
}
// The same bounds carry the image, crop marker and selected region in both views.
// Animate that unit rather than scaling a bitmap independently of its coordinates.
watch(expanded,async opened=>{
  const before=area.value?.getBoundingClientRect()
  finishZoom()
  await nextTick()
  zoom.value?.focus({preventScroll:true})
  if(!opened)revealAngle()
  const el=area.value
  if(!el||!before?.width||reduced.matches||editing.value)return
  const after=el.getBoundingClientRect()
  if(!after.width)return
  const x=before.left-after.left+(before.width-after.width)/2
  const y=before.top-after.top+(before.height-after.height)/2
  magnify=el.animate([
    {transform:`translate(${x}px,${y}px) scale(${before.width/after.width})`},
    {transform:'none'}
  ],{duration:opened?420:300,easing:getComputedStyle(el).getPropertyValue('--ease').trim()})
})
watch(editing,v=>{if(v)finishZoom();emit('drawing',v)})
watch(()=>props.sharePhoto,allowed=>{if(!allowed&&chosen.value==='visitor')cancel()})
watch(chosen,()=>{
  emit('visitor',chosen.value==='visitor')
  cancel()
  expanded.value=locating.value=false
  emit('part',current.value.part)
  nextTick(revealAngle)
})
const clamp=(v:number)=>Math.min(1,Math.max(0,v))
function xy(e:PointerEvent){
  const b=image.value!.getBoundingClientRect()
  return {x:clamp((e.clientX-b.left)/b.width),y:clamp((e.clientY-b.top)/b.height)}
}
function between(a:Point,b:Point):Rect{
  return {x:Math.min(a.x,b.x),y:Math.min(a.y,b.y),w:Math.abs(a.x-b.x),h:Math.abs(a.y-b.y)}
}
// The same two corners can be chosen with taps or the keyboard, without holding a button.
function corner(p:Point){
  if(anchor.value){
    select(between(anchor.value,p))
  }else{
    emit('select')
    anchor.value=p
    feedback.value=''
  }
}
function key(e:KeyboardEvent){
  if(!editing.value||drag||!image.value?.naturalWidth)return
  const p=aim.value||anchor.value||{x:.5,y:.5}
  if(e.key==='Enter'||e.key===' '){
    e.preventDefault()
    if(!e.repeat)corner(p)
    return
  }
  const step=e.shiftKey ? .01 : .05
  const dx=e.key==='ArrowLeft'?-step:e.key==='ArrowRight'?step:0
  const dy=e.key==='ArrowUp'?-step:e.key==='ArrowDown'?step:0
  if(!dx&&!dy)return
  e.preventDefault()
  aim.value={x:clamp(p.x+dx),y:clamp(p.y+dy)}
  if(anchor.value)draft.value=between(anchor.value,aim.value)
  feedback.value=''
}
function start(e:PointerEvent){
  if(!editing.value||!e.isPrimary||e.button!==0||!image.value?.naturalWidth)return
  const p=xy(e),r=props.selection?.region
  const inside=r&&p.x>=r.x&&p.x<=r.x+r.w&&p.y>=r.y&&p.y<=r.y+r.h
  drag={...p,id:e.pointerId,from:inside?r:undefined}
  aim.value=undefined
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  if(!inside)emit('select')
  feedback.value=''
}
function move(e:PointerEvent){
  if(!drag||drag.id!==e.pointerId)return
  const p=xy(e),{x,y,from}=drag
  draft.value=from?
    {w:from.w,h:from.h,x:Math.min(1-from.w,Math.max(0,from.x+p.x-x)),y:Math.min(1-from.h,Math.max(0,from.y+p.y-y))}:
    between(anchor.value||drag,p)
}
function finish(e:PointerEvent){
  if(!drag||drag.id!==e.pointerId)return
  move(e)
  const r=draft.value!
  const p=xy(e),el=image.value!
  const tap=!drag.from&&Math.hypot((drag.x-p.x)*el.width,(drag.y-p.y)*el.height)<6
  drag=undefined;draft.value=undefined
  if(tap)corner(p)
  else select(r)
}
function select(r:Rect){
  const el=image.value!
  if(!el?.naturalWidth||r.w*el.width<6||r.h*el.height<6){feedback.value='请在图片内框选稍大一点的范围。';return}
  const {x,y,w,h}=r
  const canvas=document.createElement('canvas'),width=w*el.naturalWidth,height=h*el.naturalHeight
  const scale=180/Math.max(width,height)
  canvas.width=Math.max(1,Math.round(width*scale));canvas.height=Math.max(1,Math.round(height*scale))
  canvas.getContext('2d')!.drawImage(el,x*el.naturalWidth,y*el.naturalHeight,width,height,0,0,canvas.width,canvas.height)
  editing.value=true;feedback.value=''
  draft.value=anchor.value=aim.value=undefined
  emit('select',{region:{image_id:chosen.value,x,y,w,h},preview:canvas.toDataURL('image/jpeg'),caption:current.value.caption})
}
</script>
<template>
<div class="photo-study" :class="{expanded}">
  <div class="photo-stage viewer" :class="{lightbox:expanded}">
    <div ref="area" class="photo-bounds" :class="{drawing:editing}" :tabindex="editing?0:undefined"
         :role="editing?'button':undefined" :aria-label="editing?'圈选区域，用方向键移动光标，按两次回车选择对角':undefined"
         @keydown="key" @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="clear">
      <img :key="locating?original:chosen" ref="image" :src="locating?original:current.url" :alt="locating?'部位在原图中的位置':item.name+' '+current.caption" draggable="false" @load="readSize" @click="!editing&&(expanded=!expanded)">
      <svg class="locator" v-if="locating&&crop" :viewBox="'0 0 '+size.width+' '+size.height" aria-hidden="true">
        <rect :x="crop[0]" :y="crop[1]" :width="crop[2]-crop[0]" :height="crop[3]-crop[1]" vector-effect="non-scaling-stroke"/>
      </svg>
      <div v-if="bounds" :style="outline" class="box"></div>
      <span v-if="anchor" class="corner" :style="{left:anchor.x*100+'%',top:anchor.y*100+'%'}"></span>
      <span v-if="aim" class="corner aim" :style="{left:aim.x*100+'%',top:aim.y*100+'%'}"></span>
    </div>
    <Button as-child variant="ghost" size="icon"><button ref="zoom" type="button" class="zoom" :aria-label="expanded?'退出放大':'放大文物图片'" @click="expanded=!expanded"><Minimize2 v-if="expanded"/><Maximize2 v-else/></button></Button>
  </div>
  <div class="image-links flex flex-wrap items-center gap-2">
    <a v-if="current.source" class="caption" :href="current.source" target="_blank" rel="noopener noreferrer"><span>{{part?crop?'同件原图裁剪':'独立实物特写':'国博实物图'}} · </span>查看原图 <ExternalLink :size="12"/></a>
    <Button variant="link" v-if="crop" :aria-pressed="locating" @click="cancel();locating=!locating"><ScanLine :size="16"/>{{locating?'返回局部':'在原图中定位'}}</Button>
    <Button variant="outline" size="sm" v-if="!locating&&online&&(chosen!=='visitor'||sharePhoto)" :aria-pressed="editing" @click="editing?cancel():edit()">
      <X v-if="editing" :size="15"/><Crop v-else :size="15"/>{{editing?'取消圈选':'圈选提问'}}
    </Button>
    <Button variant="outline" size="sm" v-if="selection||anchor" @click="clear();edit()">重画</Button>
    <Button variant="outline" size="sm" v-for="h in hotspots" :key="h.id" @click="online?highlight(h):chosen=h.id">{{h.name==='羊首与卷角'?'卷角羊头':h.name}}</Button>
    <Button variant="outline" size="sm" v-if="expanded" @click="expanded=false">{{selection?'带选区提问':'返回讲解'}}</Button>
  </div>
  <p v-if="!online" class="crop-info">本机可切换下方部位阅读档案，圈选提问需启用 DeepSeek。</p>
  <p v-if="locating&&crop" class="crop-info">原图上的裁剪范围（像素）　左上 ({{crop[0]}}, {{crop[1]}})　右下 ({{crop[2]}}, {{crop[3]}})</p>
  <p v-if="editing" role="status" class="crop-info">{{feedback||(selection?'拖动选框调整位置，或在框外重新选择。':anchor?'再选一个对角，完成圈选。':'拖动或点选两个对角。也可用方向键移动，回车确认。')}}</p>
  <div class="angle-strip" v-if="!expanded">
    <Button variant="plain" class="step" aria-label="上一张图片" @click="shift(-1)"><ChevronLeft :size="20"/></Button>
    <div class="angles" ref="angles" role="group" aria-label="整体与部位" @keydown="moveTo">
      <Button variant="plain" v-for="im in sources" :key="im.id" :aria-label="im.label" :data-part="im.part?.id" :aria-pressed="chosen===im.id" @click="chosen=im.id"><img :src="im.url" alt=""><span>{{im.label}}</span></Button>
    </div>
    <Button variant="plain" class="step" aria-label="下一张图片" @click="shift(1)"><ChevronRight :size="20"/></Button>
  </div>
</div>
</template>
<style scoped>
.photo-study{container:study / inline-size}
.photo-stage{
  --view-height:clamp(232px,36dvh,382px);
  position:relative;display:flex;align-items:center;justify-content:center;overflow:hidden;
  isolation:isolate;height:var(--view-height);border-radius:22px;
  background:radial-gradient(ellipse 56% 96%,#fff 70%,#f5f7f6)
}
.photo-stage:after{content:'';position:absolute;inset:0;pointer-events:none;border:1px solid #13291f0d;border-radius:inherit}
.photo-bounds{position:relative;max-width:100%;overflow:hidden;cursor:zoom-in;user-select:none;-webkit-user-select:none}
.photo-bounds:focus-visible{outline:2px solid #125749;outline-offset:-2px}
.photo-bounds img{max-height:var(--view-height);max-width:100%;display:block;object-fit:contain;animation:reveal-photo .46s var(--ease)}
.drawing img,.photo-bounds:has(.locator) img{animation:none}
@keyframes reveal-photo{from{opacity:.38;transform:scale(1.035)}}
.locator{
  position:absolute;inset:0;width:100%;height:100%;pointer-events:none;
  fill:transparent;stroke:#ffe087;stroke-width:2.5px;filter:drop-shadow(0 1px 2px #241c0f)
}
.locator rect{transform-box:fill-box;transform-origin:center;animation:locate .36s var(--ease)}
@keyframes locate{from{opacity:0;transform:scale(1.17)}}
.drawing{cursor:crosshair;touch-action:none}
.box{position:absolute;border:2px solid #fff;outline:1px solid #163a32;box-shadow:0 0 0 100vw #00130e66;pointer-events:none}
.corner{position:absolute;width:12px;height:12px;border-radius:50%;border:2px solid white;background:#125749;transform:translate(-50%,-50%);box-shadow:0 0 0 1px #163a32;pointer-events:none}
.aim{width:16px;height:16px;background:#fff3}
.photo-stage .zoom{
  position:absolute;right:12px;top:12px;background:#edf2ef;color:#18352c;width:44px;height:44px;
  box-shadow:inset 0 0 0 1px #1428200a,0 2px 6px #1023190a
}
.photo-stage .zoom:hover{background:#dce9e3}
.photo-stage .zoom svg{width:17px;transition:transform .35s var(--ease)}
.photo-stage .zoom:hover svg{transform:scale(1.12)}
.expanded{position:absolute;inset:0;z-index:5;background:var(--surface);padding:16px;overflow:auto;overscroll-behavior:contain}
.expanded .photo-stage{--view-height:max(224px,calc(var(--reader-height) - 164px));background:#fff}
.expanded .photo-bounds:not(.drawing){cursor:zoom-out}
.image-links{padding-block:10px 14px;min-height:3.25rem}
.image-links .link{word-break:normal;gap:6px;min-height:36px}
.caption{display:inline-flex;align-items:center;gap:4px;color:var(--muted);font-size:.8125rem;margin-right:auto}
.caption:hover{color:var(--pine);text-decoration:underline}
.crop-info{font-size:.8125rem;line-height:1.7;color:var(--pine);padding:10px 14px;background:var(--soft);border-radius:12px;margin-bottom:12px}
.step{display:none}
.angles{position:relative;display:grid;grid-auto-columns:minmax(0,1fr);grid-auto-flow:column;gap:8px}
.angles button{
  display:flex;flex-direction:column;align-items:center;min-width:0;gap:7px;
  font-size:.8125rem;line-height:1.45;color:var(--muted);text-wrap:balance;border-radius:13px
}
.angles img{
  width:100%;height:62px;object-fit:contain;background:white;border-radius:13px;padding:3px;
  box-shadow:inset 0 0 0 1px var(--line);transition:transform .36s var(--ease),box-shadow .25s
}
.angles span{max-width:100%}
@media(hover:hover) and (prefers-reduced-motion:no-preference){
  .angles button[aria-pressed=false]:hover img{transform:translateY(-2px);box-shadow:inset 0 0 0 1px var(--muted),0 4px 9px #1631280a}
}
.angles [aria-pressed=true]{color:var(--pine);font-weight:600}
.angles [aria-pressed=true] img{box-shadow:inset 0 0 0 2px currentColor}
@media(prefers-color-scheme:dark){
  .angles [aria-pressed=true] img{box-shadow:inset 0 0 0 3px #278262,0 0 0 1px var(--pine)}
}
@container study (width < 36rem){
  .angles{gap:6px}.angles button{font-size:.78rem}
  .angles img{height:54px}
}
@container study (width < 31rem){
  .photo-stage{--view-height:clamp(212px,34dvh,324px);border-radius:18px}
  .angle-strip{display:grid;grid-template-columns:44px minmax(0,1fr) 44px;gap:4px;margin-inline:-10px}
  .step{
    display:grid;place-items:center;color:var(--pine);border-radius:50%;height:44px;margin-top:6px;
    background:radial-gradient(circle closest-side,var(--soft) 72%,transparent 74%)
  }
  .step:hover{background-color:var(--soft)}
  .angles{
    grid-auto-columns:calc((100% - 18px)/3);gap:9px;
    overflow-x:auto;overscroll-behavior-inline:contain;scroll-snap-type:x proximity;
    scrollbar-width:thin;scrollbar-color:var(--line) transparent;scroll-padding:6px;padding:6px;margin:-6px
  }
  .angles button{scroll-snap-align:start}
  .angles img{height:56px}
  .caption{font-size:.75rem;gap:3px}
  .image-links .link{font-size:.8125rem}
  .image-links{gap:6px}
}
@container study (width < 25rem){
  .image-links:has(.link) .caption span{display:none}
  .image-links:has(.link) .small-btn{padding-inline:.55rem}
}
@container study (width < 18rem){.angles{grid-auto-columns:calc((100% - 9px)/2)}}
@container study (width < 14rem){.angles{grid-auto-columns:100%}}
@media(pointer:coarse){
  .image-links :is(a,button){min-height:44px}
  .angles{scrollbar-width:none}
}
</style>
