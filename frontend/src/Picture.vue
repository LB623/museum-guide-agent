<script setup lang="ts">
import {computed, ref, watch} from 'vue'
import {Crop, Maximize2, Minimize2, X, ExternalLink} from 'lucide-vue-next'
import type {Detail, Selection} from './store'

const props=defineProps<{item:Detail, photo:string, selection?:Selection}>()
const emit=defineEmits<{select:[selection?:Selection],drawing:[enabled:boolean]}>()
const chosen=ref(props.photo?'visitor':props.item.images[0].id)
const image=ref<HTMLImageElement>()
const expanded=ref(false), editing=ref(false), feedback=ref('')
const sources=computed(()=>[
  ...(props.photo?[{id:'visitor',url:props.photo,caption:'我的照片',source:'',credit:'',license:''}]:[]),
  ...props.item.images
])
const current=computed(()=>sources.value.find(i=>i.id===chosen.value)!)
const hotspots=computed(()=>chosen.value==='nmc-siyang/i/0'?[
  {label:'卷角羊头',x:.55,y:.43,w:.28,h:.17},
  {label:'肩部盘龙',x:.39,y:.435,w:.145,h:.13}
]:[])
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
watch(chosen, cancel)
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
  <div class="photo-stage">
    <div class="photo-bounds" :class="{drawing:editing}" @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="clear">
      <img :key="chosen" ref="image" :src="current.url" :alt="item.name+' '+current.caption" draggable="false" @click="!editing&&(expanded=!expanded)">
      <div v-if="bounds" :style="outline" class="box"></div>
    </div>
    <button class="icon zoom" :aria-label="expanded?'退出放大':'放大文物图片'" @click="expanded=!expanded"><Minimize2 v-if="expanded"/><Maximize2 v-else/></button>
  </div>
  <div class="flex items-center flex-wrap gap-2 mt-3">
    <button class="small-btn" :aria-pressed="editing" @click="editing?cancel():editing=true">
      <X v-if="editing" :size="15"/><Crop v-else :size="15"/>{{editing?'取消圈选':'圈选提问'}}
    </button>
    <button v-if="selection" class="small-btn" @click="clear">重画</button>
    <button class="small-btn" v-for="h in hotspots" :key="h.label" @click="select(h)">{{h.label}}</button>
    <button v-if="expanded" class="small-btn" @click="expanded=false">{{selection?'带选区提问':'返回讲解'}}</button>
  </div>
  <p v-if="editing" role="status" class="mt-2 muted">{{feedback||(selection?'可拖动选框，或在框外重新画框。':'在图片上按住拖动，框出想了解的部分。')}}</p>
  <div class="angles flex items-center gap-2">
    <button v-for="im in sources" :key="im.id" :aria-label="im.caption" :class="{picked:chosen===im.id}" :aria-pressed="chosen===im.id" @click="chosen=im.id"><img :src="im.url" :alt="im.caption"></button>
    <span class="muted">{{chosen==='visitor'?'我的照片':'馆藏参考图'}}</span>
  </div>
  <div v-if="current.source" class="muted"><a class="caption" :href="current.source" target="_blank" rel="noopener noreferrer">{{current.caption}} <ExternalLink :size="12"/></a>　<a :href="current.license" target="_blank" rel="noopener noreferrer">{{current.credit}}</a></div>
</div>
</template>
<style scoped>
.photo-stage{position:relative;display:flex;align-items:center;justify-content:center;background:#eae8df;border-radius:10px;overflow:hidden;min-height:235px}
.photo-bounds{position:relative;max-width:100%;overflow:hidden;cursor:zoom-in;user-select:none;-webkit-user-select:none}
.photo-bounds img{max-height:clamp(245px,36vh,370px);width:auto;display:block}
.drawing{cursor:crosshair;touch-action:none}
.box{position:absolute;border:2px solid #fff8d6;outline:1px solid #163a32;background:#e9cf7221;box-shadow:0 0 0 100vw #00130e66;pointer-events:none}
.zoom{position:absolute;right:10px;top:10px;background:#fffdf3ed}
.zoom svg{width:17px}
.expanded{position:absolute;inset:0;z-index:5;background:var(--paper);padding:16px;overflow:auto}
.expanded .photo-stage{height:calc(min(90dvh,810px) - 226px);background:#0b1f1c}
.expanded .photo-bounds img{max-height:calc(min(90dvh,810px) - 226px)}
</style>
