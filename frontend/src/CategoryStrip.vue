<script setup lang="ts">
import {onMounted,onUnmounted,ref,watch} from 'vue'
import {ChevronLeft,ChevronRight} from '@lucide/vue'
import {Button} from '@/components/ui/button'

defineProps<{categories:string[]}>()
const category=defineModel<string>({required:true})
const scroller=ref<HTMLDivElement>()
const row=ref<HTMLDivElement>()
const before=ref(false),after=ref(false)
const motion=matchMedia('(prefers-reduced-motion: reduce)')
const behavior=()=>motion.matches?'instant':'smooth'

function measure(){
  const el=scroller.value
  if(!el)return
  before.value=el.scrollLeft>1
  after.value=el.scrollWidth-el.clientWidth-el.scrollLeft>1
}
function page(direction:number){
  const el=scroller.value
  if(el)el.scrollBy({left:direction*el.clientWidth*.72,behavior:behavior()})
}
function reveal(mode:ScrollBehavior){
  const el=scroller.value
  const button=row.value?.querySelector<HTMLElement>('[aria-pressed=true]')
  if(!button||!el)return
  // Scroll the strip only. Selecting a category shouldn't move the whole page.
  const left=button.offsetLeft-el.scrollLeft
  const right=left+button.offsetWidth-el.clientWidth
  const edge=48
  if(left<edge)el.scrollBy({left:left-edge,behavior:mode})
  else if(right>-edge)el.scrollBy({left:right+edge,behavior:mode})
}
watch(category,()=>reveal(behavior()),{flush:'post'})
const observer=new ResizeObserver(()=>{
  reveal('instant')
  measure()
})
onMounted(()=>{
  observer.observe(scroller.value!)
  observer.observe(row.value!)
})
onUnmounted(()=>observer.disconnect())
defineExpose({reset:()=>scroller.value?.scrollTo({left:0,behavior:behavior()})})
</script>

<template>
  <div class="categories" :class="{before,after}">
    <div ref="scroller" class="chips" role="group" aria-label="按类别筛选" @scroll.passive="measure">
      <div ref="row" class="category-row">
        <Button variant="plain" v-for="c in ['',...categories]" :key="c"
          :aria-pressed="category===c" @click="category=c">{{c||'全部'}}</Button>
      </div>
    </div>
    <Button v-if="before" variant="plain" class="shift back" aria-label="向前浏览分类" @click="page(-1)"><ChevronLeft/></Button>
    <Button v-if="after" variant="plain" class="shift forward" aria-label="向后浏览分类" @click="page(1)"><ChevronRight/></Button>
  </div>
</template>

<style scoped>
.categories{position:relative;margin:1rem 0 1.125rem;--edge:3px;--end:3px}
.before{--edge:46px}
.after{--end:46px}
.chips{
  overflow-x:auto;overscroll-behavior-inline:contain;scrollbar-width:none;
  scroll-padding-inline:3rem;position:relative;
  mask-image:linear-gradient(to right,transparent 0,#000 var(--edge),#000 calc(100% - var(--end)),transparent);
}
.category-row{display:flex;align-items:center;width:max-content;gap:clamp(.25rem,.45vw,.6rem);padding:3px}
.chips button{
  position:relative;isolation:isolate;white-space:nowrap;font-size:.94rem;
  min-height:2.5rem;min-width:4rem;padding:0 clamp(.825rem,1.15vw,1.2rem);
  color:var(--muted);border-radius:2rem;
}
.chips button::before{
  position:absolute;inset:0;z-index:-1;content:"";border-radius:inherit;
  transition:background-color .24s,transform .38s var(--settle);transform:scale(.93);
}
.chips button:focus-visible{outline-offset:0}
.chips button:hover{color:var(--pine)}
.chips button:hover::before{background:color-mix(in srgb,var(--pine) 7%,var(--paper));transform:none}
.chips button[aria-pressed=true]{color:var(--on-accent);font-weight:600}
.chips button[aria-pressed=true]::before{background:var(--accent);transform:none}
.shift{
  display:grid;place-items:center;position:absolute;top:calc(50% - 22px);
  width:44px;height:44px;border-radius:50%;background:var(--paper);color:var(--pine);
  animation:appear .2s var(--ease);
}
.shift::before{
  position:absolute;content:"";inset:6px;border-radius:inherit;background:var(--surface);
  box-shadow:0 1px 4px #1235261f;transition:background-color .2s;
}
.shift svg{position:relative;width:18px}
.shift:hover::before{background:var(--soft)}
.back{left:0}
.forward{right:0}
@container site (max-width:56rem){
  .categories{margin:.8rem 0}
}
@container site (max-width:45rem){
  .categories{margin:.65rem 0}
  .category-row{gap:.25rem}
  .chips button{min-height:44px;font-size:.89rem;min-width:3.5rem}
}
@media(forced-colors:active){
  .chips button[aria-pressed=true]{outline:2px solid currentColor;outline-offset:-3px}
}
</style>
