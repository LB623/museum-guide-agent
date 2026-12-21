<script setup lang="ts">
import {computed, onMounted, onUnmounted, ref, watch} from 'vue'
import {Crop, Maximize2, Minimize2, X, ExternalLink} from 'lucide-vue-next'
import type {Detail, Part, Selection} from './store'

const props=defineProps<{item:Detail, photo:string, selection?:Selection,part:Part|null}>()
const emit=defineEmits<{select:[selection?:Selection],drawing:[enabled:boolean],part:[value:Part|null]}>()
const chosen=ref(props.part?.id??props.item.images[0].id)
const image=ref<HTMLImageElement>()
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
  if(e.key==='Escape'&&expanded.value){e.preventDefault();expanded.value=false}
}
onMounted(()=>window.addEventListener('keydown',closePreview))
onUnmounted(()=>window.removeEventListener('keydown',closePreview))
type Rect={x:number,y:number,w:number,h:number}
const draft=ref<Rect>()
let drag:{x:number,y:number,from?:Rect,id:number}|undefined
const bounds=computed(()=>draft.value||props.selection?.region)
const outline=computed(()=>{
  const r=bounds.value
  return r?{left:r.x*100+'%',top:r.y*100+'%',width:r.w*100+'%',height:r.h*100+'%'}:{}
})
function clear(){
  drag=undefined;draft.value=undefined;feedback.value=''
  emit('select')
}
function cancel(){clear();editing.value=false}
watch(editing,v=>emit('drawing',v))
watch(chosen,()=>{
  cancel()
  expanded.value=locating.value=false
  emit('part',current.value.part)
})
function xy(e:PointerEvent){
  const b=image.value!.getBoundingClientRect()
  const clamp=(v:number)=>Math.min(1,Math.max(0,v))
  return {x:clamp((e.clientX-b.left)/b.width),y:clamp((e.clientY-b.top)/b.height)}
}
function start(e:PointerEvent){
  if(!editing.value||!e.isPrimary||e.button!==0||!image.value?.naturalWidth)return
  const p=xy(e),r=props.selection?.region
  const inside=r&&p.x>=r.x&&p.x<=r.x+r.w&&p.y>=r.y&&p.y<=r.y+r.h
  drag={...p,id:e.pointerId,from:inside?r:undefined}
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  if(!inside)emit('select')
  feedback.value=''
}
function move(e:PointerEvent){
  if(!drag||drag.id!==e.pointerId)return
  const p=xy(e),{x,y,from}=drag
  draft.value=from?
    {w:from.w,h:from.h,x:Math.min(1-from.w,Math.max(0,from.x+p.x-x)),y:Math.min(1-from.h,Math.max(0,from.y+p.y-y))}:
    {x:Math.min(x,p.x),y:Math.min(y,p.y),w:Math.abs(x-p.x),h:Math.abs(y-p.y)}
}
function finish(e:PointerEvent){
  if(!drag||drag.id!==e.pointerId)return
  move(e)
  const r=draft.value!
  drag=undefined;draft.value=undefined
  select(r)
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
  emit('select',{region:{image_id:chosen.value,x,y,w,h},preview:canvas.toDataURL('image/jpeg'),caption:current.value.caption})
}
</script>
<template>
<div class="photo-study" :class="{expanded}">
  <div class="photo-stage viewer" :class="{lightbox:expanded}">
    <div class="photo-bounds" :class="{drawing:editing}" @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="clear">
      <img :key="chosen" ref="image" :src="locating?original:current.url" :alt="locating?'部位在原图中的位置':item.name+' '+current.caption" draggable="false" @load="readSize" @click="!editing&&(expanded=!expanded)">
      <svg class="locator" v-if="locating&&crop" :viewBox="'0 0 '+size.width+' '+size.height" aria-hidden="true">
        <rect :x="crop[0]" :y="crop[1]" :width="crop[2]-crop[0]" :height="crop[3]-crop[1]" vector-effect="non-scaling-stroke"/>
      </svg>
      <div v-if="bounds" :style="outline" class="box"></div>
    </div>
    <button class="icon zoom" :aria-label="expanded?'退出放大':'放大文物图片'" @click="expanded=!expanded"><Minimize2 v-if="expanded"/><Maximize2 v-else/></button>
  </div>
  <div v-if="current.source" class="image-links flex justify-between items-center gap-2">
    <a class="caption" :href="current.source" target="_blank" rel="noopener noreferrer">{{part?crop?'同件原图裁剪':'独立实物特写':current.caption}} · 查看原图 <ExternalLink :size="12"/></a>
    <button v-if="crop" class="link" :aria-pressed="locating" @click="cancel();locating=!locating">{{locating?'返回局部':'在原图中定位'}}</button>
  </div>
  <p v-if="locating&&crop" class="crop-info">原图上的裁剪范围（像素）　左上 ({{crop[0]}}, {{crop[1]}})　右下 ({{crop[2]}}, {{crop[3]}})</p>
  <div class="flex items-center flex-wrap gap-2 my-2">
    <button v-if="!locating" class="small-btn" :aria-pressed="editing" @click="editing?cancel():editing=true">
      <X v-if="editing" :size="15"/><Crop v-else :size="15"/>{{editing?'取消圈选':'圈选提问'}}
    </button>
    <button v-if="selection" class="small-btn" @click="clear">重画</button>
    <button class="small-btn" v-for="h in hotspots" :key="h.id" @click="highlight(h)">{{h.name==='羊首与卷角'?'卷角羊头':h.name}}</button>
    <button v-if="expanded" class="small-btn" @click="expanded=false">{{selection?'带选区提问':'返回讲解'}}</button>
  </div>
  <p v-if="editing" role="status" class="mt-2 muted">{{feedback||(selection?'可拖动选框，或在框外重新画框。':'在图片上按住拖动，框出想了解的部分。')}}</p>
  <div class="angles" aria-label="整体与部位" v-if="!expanded">
    <button v-for="im in sources" :key="im.id" :aria-label="im.label" :data-part="im.part?.id" :aria-pressed="chosen===im.id" @click="chosen=im.id"><img :src="im.url" alt=""><span>{{im.label}}</span></button>
  </div>
</div>
</template>
<style scoped>
.photo-stage{position:relative;display:flex;align-items:center;justify-content:center;background:#eae8df;border-radius:10px;overflow:hidden;min-height:235px}
.photo-bounds{position:relative;max-width:100%;overflow:hidden;cursor:zoom-in;user-select:none;-webkit-user-select:none}
.photo-bounds img{max-height:clamp(218px,33vh,330px);width:auto;height:auto;position:static;display:block}
.photo-stage.lightbox{position:relative;inset:auto;display:flex;color:var(--ink)}
.photo-bounds .locator{inset:0;width:100%;height:100%;pointer-events:none}
.drawing{cursor:crosshair;touch-action:none}
.box{position:absolute;border:2px solid #fff8d6;outline:1px solid #163a32;background:#e9cf7221;box-shadow:0 0 0 100vw #00130e66;pointer-events:none}
.zoom{position:absolute;right:10px;top:10px;background:#fffdf3ed}
.photo-study .zoom svg{position:static;width:17px}
.expanded{position:absolute;inset:0;z-index:5;background:var(--paper);padding:16px;overflow:auto}
.expanded .photo-stage{height:calc(min(90dvh,810px) - 226px);background:#0b1f1c}
.expanded .photo-bounds img{max-height:calc(min(90dvh,810px) - 226px)}
</style>
