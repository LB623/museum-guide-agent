<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {Crop, Maximize2, Minimize2, X, ExternalLink} from '@lucide/vue'
import type {Detail, Part, Selection} from './store'

const props=defineProps<{item:Detail, photo:string, selection?:Selection,part:Part|null}>()
const emit=defineEmits<{select:[selection?:Selection],drawing:[enabled:boolean],part:[value:Part|null]}>()
const chosen=ref(props.part?.id??props.item.images[0].id)
const image=ref<HTMLImageElement>()
const area=ref<HTMLElement>(),zoom=ref<HTMLButtonElement>()
const expanded=ref(false), editing=ref(false), feedback=ref(''),locating=ref(false)
const size=ref({width:1,height:1})
const crop=computed(()=>props.part?.image.crop)
const original=computed(()=>props.part?'/'+props.part.image.original:'')
const sources=computed(()=>[
  ...props.item.images.map((im,n)=>({...im,label:n?im.caption:'整体',part:null})),
  ...props.item.parts.map(part=>({...part.image,id:part.id,label:part.name,part})),
  ...(props.photo?[{id:'visitor',url:props.photo,caption:'我的照片',source:'',label:'我的照片',part:null}]:[])
])
const current=computed(()=>sources.value.find(i=>i.id===chosen.value)!)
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
function closePreview(e:KeyboardEvent){
  if(e.key!=='Escape')return
  if(expanded.value){e.preventDefault();expanded.value=false}
  else if(editing.value&&document.activeElement===area.value){e.preventDefault();cancel();zoom.value?.focus()}
}
onMounted(()=>window.addEventListener('keydown',closePreview))
onUnmounted(()=>window.removeEventListener('keydown',closePreview))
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
watch(expanded,()=>nextTick(()=>zoom.value?.focus({preventScroll:true})))
watch(editing,v=>emit('drawing',v))
watch(chosen,()=>{
  cancel()
  expanded.value=locating.value=false
  emit('part',current.value.part)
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
    <Button variant="link" v-if="crop" :aria-pressed="locating" @click="cancel();locating=!locating">{{locating?'返回局部':'在原图中定位'}}</Button>
    <Button variant="outline" size="sm" v-if="!locating" :aria-pressed="editing" @click="editing?cancel():edit()">
      <X v-if="editing" :size="15"/><Crop v-else :size="15"/>{{editing?'取消圈选':'圈选提问'}}
    </Button>
    <Button variant="outline" size="sm" v-if="selection||anchor" @click="clear();edit()">重画</Button>
    <Button variant="outline" size="sm" v-for="h in hotspots" :key="h.id" @click="highlight(h)">{{h.name==='羊首与卷角'?'卷角羊头':h.name}}</Button>
    <Button variant="outline" size="sm" v-if="expanded" @click="expanded=false">{{selection?'带选区提问':'返回讲解'}}</Button>
  </div>
  <p v-if="locating&&crop" class="crop-info">原图上的裁剪范围（像素）　左上 ({{crop[0]}}, {{crop[1]}})　右下 ({{crop[2]}}, {{crop[3]}})</p>
  <p v-if="editing" role="status" class="crop-info">{{feedback||(selection?'拖动选框调整位置，或在框外重新选择。':anchor?'再选一个对角，完成圈选。':'拖动或点选两个对角。也可用方向键移动，回车确认。')}}</p>
  <div class="angles" aria-label="整体与部位" v-if="!expanded">
    <Button variant="plain" v-for="im in sources" :key="im.id" :aria-label="im.label" :data-part="im.part?.id" :aria-pressed="chosen===im.id" @click="chosen=im.id"><img :src="im.url" alt=""><span>{{im.label}}</span></Button>
  </div>
</div>
</template>
<style scoped>
.photo-study{container:study / inline-size}
.photo-stage{
  --view-height:clamp(232px,34dvh,348px);
  position:relative;display:flex;align-items:center;justify-content:center;overflow:hidden;
  height:var(--view-height);border-radius:18px;background:#fff
}
.photo-stage:after{content:'';position:absolute;inset:0;pointer-events:none;border:1px solid #13291f14;border-radius:inherit}
.photo-bounds{position:relative;max-width:100%;overflow:hidden;cursor:zoom-in;user-select:none;-webkit-user-select:none}
.photo-bounds:focus-visible{outline:2px solid #125749;outline-offset:-2px}
.photo-bounds img{max-height:var(--view-height);max-width:100%;display:block;object-fit:contain;animation:reveal-photo .28s var(--ease)}
@keyframes reveal-photo{from{opacity:.4}}
.locator{
  position:absolute;inset:0;width:100%;height:100%;pointer-events:none;
  fill:transparent;stroke:#ffe087;stroke-width:2.5px;filter:drop-shadow(0 1px 2px #241c0f)
}
.drawing{cursor:crosshair;touch-action:none}
.box{position:absolute;border:2px solid #fff;outline:1px solid #163a32;box-shadow:0 0 0 100vw #00130e66;pointer-events:none}
.corner{position:absolute;width:12px;height:12px;border-radius:50%;border:2px solid white;background:#125749;transform:translate(-50%,-50%);box-shadow:0 0 0 1px #163a32;pointer-events:none}
.aim{width:16px;height:16px;background:#fff3}
.photo-stage .zoom{position:absolute;right:10px;top:10px;background:#f3f6f4;color:#18352c;box-shadow:0 1px 5px #10231912}
.photo-stage .zoom:hover{background:#dce9e3}
.photo-stage .zoom svg{width:17px}
.expanded{position:absolute;inset:0;z-index:5;background:var(--surface);padding:16px;overflow:auto;overscroll-behavior:contain;animation:reveal-photo .24s var(--ease)}
.expanded .photo-stage{--view-height:max(224px,calc(var(--reader-height) - 164px));background:#101513}
.image-links{padding-block:9px;min-height:3.25rem}
.image-links .link{white-space:nowrap;word-break:normal}
.caption{display:inline-flex;align-items:center;gap:4px;color:var(--muted);font-size:.8125rem;margin-right:auto}
.caption:hover{color:var(--pine);text-decoration:underline}
.crop-info{font-size:.8125rem;line-height:1.7;color:var(--muted);margin-bottom:12px}
.angles{display:grid;grid-auto-columns:minmax(0,1fr);grid-auto-flow:column;gap:8px}
.angles button{
  display:flex;flex-direction:column;align-items:center;min-width:0;overflow:hidden;gap:6px;
  font-size:.8125rem;line-height:1.4;color:var(--muted);text-wrap:balance;border-radius:12px
}
.angles img{
  width:100%;height:62px;object-fit:contain;background:white;border-radius:12px;
  border:1px solid var(--line);transition:border-color .2s,box-shadow .2s
}
.angles span{margin-block:auto}
.angles button[aria-pressed=false]:hover img{border-color:var(--muted)}
.angles [aria-pressed=true]{color:var(--pine);font-weight:600}
.angles [aria-pressed=true] img{border:2px solid var(--pine);padding:2px}
@container study (width < 36rem){
  .angles{gap:6px}.angles button{font-size:.75rem}
  .angles img{height:54px}
}
@container study (width < 28rem){
  .angles{grid-template-columns:repeat(3,minmax(0,1fr));grid-auto-flow:row;row-gap:12px}
  .angles:has(button:nth-child(7)):not(:has(button:nth-child(9))){grid-template-columns:repeat(4,minmax(0,1fr))}
  .angles img{height:52px}
  .caption{font-size:.75rem;gap:3px}
  .image-links .link{font-size:.8125rem}
  .image-links{gap:6px}
}
@container study (width < 22rem){
  .image-links:has(.link) .caption span{display:none}
}
@container study (width < 16rem){
  .photo-stage .zoom{width:44px;height:44px;min-width:44px;min-height:44px}
  .angles,.angles:has(button:nth-child(7)):not(:has(button:nth-child(9))){grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media(pointer:coarse){
  .image-links :is(a,button){min-height:44px}
}
</style>
