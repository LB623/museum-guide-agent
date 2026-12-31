<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {computed,nextTick,ref} from 'vue'
import {ArrowRight,Camera,ChevronDown,ChevronLeft,ChevronRight,Route} from '@lucide/vue'
import Backdrop from './Backdrop.vue'
import {type Card} from './store'
import {titleOf} from './visit'

const props=defineProps<{cards:Card[],scheduled:boolean}>()
const emit=defineEmits<{open:[card?:Card],plan:[],browse:[]}>()
const index=defineModel<number>({required:true})
const direction=ref(1)
const features=computed(()=>{
  const distinct:Card[]=[]
  const concise=props.cards.filter(c=>c.name.length<=10)
  for(const card of concise){
    if(!distinct.some(c=>c.category===card.category))distinct.push(card)
  }
  return [...new Set([...distinct,...concise,...props.cards])].slice(0,5)
})
const selected=computed(()=>features.value[index.value]??features.value[0])
// Short exhibition labels based on the catalog. The archive uses the full entry.
const labels:Record<string,string>={
  'nmc-247255':'方腹四足，重达 832.84 千克。鼎内的“后母戊”三字，记下了商王母亲的庙号。',
  'nmc-247248':'器口藏在鹰背，双翼紧贴身侧。鹰的两腿与垂尾，恰好组成了陶鼎的三个支点。',
  'nmc-247230':'四位乐人围坐演奏，一位舞者立在中央。工匠巧妙调整比例，把驼背变成了一方舞台。',
  'nmc-252409':'九条金龙与九只金凤盘绕在冠顶和冠身，115 块宝石与 4414 颗珍珠点缀其间。',
  'nmc-250793':'从吻端沿着长鬣向后看，龙身弯成一枚缺口的环。光素的弧面，衬出头部细密的刻线。'
}
const lead=computed(()=>labels[selected.value.id]||selected.value.summary.split('。')[0]+'。')
function slide(step:number){
  if(!features.value.length||!step)return
  direction.value=Math.sign(step)
  index.value=(index.value+step+features.value.length)%features.value.length
}
function stepWithKey(event:KeyboardEvent,step:number){
  const positions=(event.target as HTMLElement).closest('.position')
  slide(step)
  if(positions)nextTick(()=>positions.querySelector<HTMLButtonElement>('[aria-pressed=true]')?.focus({preventScroll:true}))
}
let start:Touch|undefined
function swipe(e:TouchEvent){
  const end=e.changedTouches[0]
  if(!start||!end)return
  const dx=end.clientX-start.clientX,dy=end.clientY-start.clientY
  if(Math.abs(dx)>48&&Math.abs(dx)>Math.abs(dy)*1.6)slide(dx<0?1:-1)
  start=undefined
}
</script>

<template>
  <section class="hero" aria-label="馆藏精选" aria-roledescription="轮播图"
    :style="{'--direction':direction}" @keydown.left.prevent="stepWithKey($event,-1)" @keydown.right.prevent="stepWithKey($event,1)"
    @touchstart.passive="start=$event.touches.length===1?$event.touches[0]:undefined" @touchend.passive="swipe"
    @touchcancel.passive="start=undefined">
    <Backdrop :index="index"/>
    <div class="shell stage" v-if="selected">
      <!-- The five featured catalog photos have neutral studio backdrops. These
           display filters are limited to the stage, never the archive or uploads. -->
      <svg class="absolute size-0" aria-hidden="true">
        <defs>
          <filter id="bronze" color-interpolation-filters="sRGB">
            <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -3 -3 -3 7.48 0"/>
          </filter>
          <filter id="ceramic" color-interpolation-filters="sRGB">
            <feColorMatrix values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  -3 -3 -3 8.24 0"/>
          </filter>
        </defs>
      </svg>
      <div class="exhibit" :data-id="selected.id">
        <Button variant="plain" class="art" @click="emit('open',selected)" :aria-label="'查看'+selected.name">
          <Transition name="reveal" appear>
            <span class="relic" :key="selected.id">
              <img :data-id="selected.id" :src="selected.preview" :srcset="selected.preview+' 420w, '+selected.stage+' 960w'" sizes="(max-width: 640px) 82vw, 720px" alt="" draggable="false" fetchpriority="high" @load="($event.target as HTMLImageElement).classList.add('ready')">
            </span>
          </Transition>
        </Button>
      </div>
      <div class="hero-text">
        <div class="eyebrow">
          <svg viewBox="0 0 42 14" aria-hidden="true" fill="none" stroke="currentColor">
            <path d="M0 7h22l6-6 6 6-6 6-6-6m12 0h8"/><path d="m28 4 3 3-3 3-3-3Z" fill="currentColor" stroke="none"/>
          </svg>
          中国国家博物馆馆藏
        </div>
        <div class="labels" aria-live="polite" aria-atomic="true">
          <Transition name="label" appear>
            <div :key="selected.id">
              <div class="nameplate">
                <h1 :class="{long:titleOf(selected).length>6}">{{titleOf(selected)}}</h1>
                <span class="seal">精选</span>
              </div>
              <div class="meta"><span>{{selected.period.length>18?selected.dynasty:selected.period}}</span><i></i>{{selected.category}}</div>
              <p>{{lead}}</p>
            </div>
          </Transition>
        </div>
        <div class="hero-actions">
          <Button variant="secondary" class="gold" @click="emit('open',selected)">查看档案<ArrowRight :size="18"/></Button>
          <Button variant="secondary" class="outline-btn" @click="emit('open')"><Camera :size="19"/>拍照识宝</Button>
          <Button variant="plain" class="plan" @click="emit('plan')"><Route :size="17"/>{{scheduled?'继续导览':'帮我规划'}}</Button>
        </div>
      </div>
      <div v-if="features.length>1" class="pager" role="group" aria-label="切换精选藏品">
        <Button variant="plain" aria-label="上一件精选" @click="slide(-1)"><ChevronLeft/></Button>
        <div class="position">
          <Button variant="plain" v-for="(item,i) in features" :key="item.id"
            :aria-label="'第'+(i+1)+'件，'+titleOf(item)" :aria-pressed="i===index" :tabindex="i===index?0:-1"
            @click="slide(i-index)"><span></span></Button>
        </div>
        <Button variant="plain" aria-label="下一件精选" @click="slide(1)"><ChevronRight/></Button>
      </div>
      <Button variant="plain" class="explore" @click="emit('browse')" aria-label="浏览馆藏图录">
        <span>向下探索</span><ChevronDown :size="19"/>
      </Button>
    </div>
  </section>
</template>

<style scoped>
.hero{
  --gold:#f4dfae;
  position:var(--stage-position,relative);top:0;isolation:isolate;overflow:clip;
  color:#fff;background:#092d2a;
  padding-block:var(--bar-height) var(--lip);
  min-height:calc(var(--bar-height) + var(--stage-height) + var(--lip));
  --available:calc(100svh - var(--bar-height) - var(--lip));
  --stage-height:max(27rem,var(--available));
}
.stage{
  position:relative;display:grid;align-items:center;
  min-height:var(--stage-height);padding-block:2.5rem 5rem;
  container-type:inline-size;
}
.hero :focus-visible{outline-color:var(--gold)}
.exhibit{
  position:absolute;left:73%;top:45%;transform:translate(-50%,-50%);
  height:min(84%,46cqw);aspect-ratio:1;transform-origin:0 0;
  --to-center:-23cqw;
}
.exhibit::before,.exhibit::after{
  position:absolute;content:"";pointer-events:none;bottom:-1.5%;height:18%;width:130%;left:-15%;
  background:radial-gradient(ellipse closest-side,#fae1a947,transparent);
}
.exhibit::after{
  height:14%;bottom:.4%;width:112%;left:-6%;
  background:radial-gradient(ellipse closest-side,#031410e6 9%,#02140ed4 32%,transparent);
  transition:transform .5s var(--settle),opacity .4s;
}
.exhibit[data-id="nmc-247248"]::after{transform:scaleX(.72)}
.exhibit[data-id="nmc-250793"]::after{transform:scaleX(.65)}
.exhibit[data-id="nmc-252409"]::after{opacity:.46}
.art{display:block;position:relative;z-index:1;width:100%;height:100%;border-radius:1.5rem}
.relic,.art img{position:absolute;inset:0;width:100%;height:100%}
.relic{filter:drop-shadow(2px 9px 10px #031c1838)}
.relic:has(img[data-id="nmc-247248"],img[data-id="nmc-250793"]){top:6%}
@container site (width > max(42rem,min(96svh,70rem))){
  .relic:has(img[data-id="nmc-247255"],img[data-id="nmc-247230"]){
    -webkit-box-reflect:below -8% linear-gradient(to top,#0006,transparent 18%);
  }
  .relic:has(img[data-id="nmc-247248"],img[data-id="nmc-250793"]){
    -webkit-box-reflect:below -21% linear-gradient(to top,#0008,transparent 24%);
  }
}
.art img{
  object-fit:contain;filter:url(#ceramic);
  transform-origin:50% 94%;transition:transform .68s var(--settle);
}
.art img.ready{animation:light-up .3s ease-out}
@keyframes light-up{from{opacity:0}}
/* Exclude the studio floor between the feet of these two square cover photos. */
.art img[data-id="nmc-247255"]{
  filter:url(#bronze);
  clip-path:polygon(0 0,100% 0,100% 78%,87% 78%,86.5% 92.3%,81% 93%,76.4% 92%,76% 81%,69.5% 80%,69.4% 86%,64% 86.8%,59.8% 86%,58.8% 80%,38% 80%,37.6% 95%,34% 96.3%,28% 96%,27.5% 83%,24% 83%,24% 89.7%,21% 91%,14% 91%,13% 82%,0 82%);
}
.art img[data-id="nmc-247248"]{
  clip-path:polygon(0 0,100% 0,100% 78%,77.1% 79%,78% 84.5%,74.4% 85.8%,71% 85%,67% 82%,64.4% 81.4%,62% 88.7%,57% 89.4%,50% 88.6%,46% 87.5%,45% 84%,49.5% 83%,50.5% 80%,44.5% 80%,43.3% 83.5%,34% 84.1%,29% 82.6%,29% 76%,0 76%);
}
.reveal-enter-active{transition:transform .8s var(--settle),opacity .42s ease .06s}
.reveal-leave-active{transition:transform .44s cubic-bezier(.3,0,.5,1),opacity .29s;pointer-events:none}
.reveal-enter-from{opacity:0;transform:translateX(calc(var(--direction) * 14%)) scale(.91)}
.reveal-leave-to{opacity:0;transform:translateX(calc(var(--direction) * -12%)) scale(.97)}
@media(hover:hover) and (prefers-reduced-motion:no-preference){
  .art:hover img{transform:scale(1.035)}
}
.hero-text{position:relative;width:51%;padding-left:2.2%}
.eyebrow{display:flex;align-items:center;color:var(--gold);font-size:.875rem;font-weight:500;letter-spacing:.23em;gap:.85rem}
.eyebrow svg{width:2.65rem}
.labels{display:grid}
.labels>div{grid-area:1/1}
.nameplate{display:flex;align-items:center;margin:.92rem 0 .84rem;gap:1rem;min-height:clamp(3.9rem,6.7vw,6rem)}
.hero h1{
  font:600 clamp(3.25rem,5.9vw,5.65rem)/1.2 var(--serif);letter-spacing:.06em;color:#fffdf4;
  text-wrap:balance;text-shadow:0 2px 20px #092b2830;
}
.hero h1.long{font-size:clamp(1.875rem,3.35vw,3rem);line-height:1.35;letter-spacing:.04em}
.seal{
  flex:none;writing-mode:vertical-rl;padding:.26em .18em;margin-top:.38em;
  background:#a63726;color:#fff3d5;box-shadow:0 0 0 2px #a63726;
  border:1px solid #ffdcb999;border-radius:.22em;
  font:600 clamp(.78rem,1vw,1rem)/1.05 var(--serif);letter-spacing:.1em;
}
.meta{display:flex;align-items:center;gap:.95rem;font-size:1.03rem;letter-spacing:.12em;color:#f8eacb}
.meta i{height:.85em;width:1px;background:#efdbac85}
.hero-text p{font-size:1.025rem;line-height:1.85;letter-spacing:.025em;color:#e3ece6;max-width:min(24em,88%);margin-top:1.1rem;text-wrap:balance}
.label-enter-active{transition:opacity .54s ease}
.label-enter-from{opacity:0}
.label-enter-active .nameplate,.label-enter-active .meta,.label-enter-active p{
  transition:transform .5s var(--settle),opacity .3s;
  transition-delay:var(--delay,.07s);
}
.label-enter-active .meta{--delay:.12s}
.label-enter-active p{--delay:.16s}
.label-enter-from :is(.nameplate,.meta,p){opacity:0;transform:translateY(.9rem)}
.label-leave-active{transition:opacity .16s,transform .26s var(--ease);pointer-events:none}
.label-leave-to{opacity:0;transform:translateY(-.45rem)}
.hero-actions,.plan,.pager,.position,.position button{display:flex;align-items:center}
.hero-actions{gap:1rem;flex-wrap:wrap;margin-top:2.15rem}
.hero-actions .btn{min-height:3rem;padding:.5rem 1.5rem;font-size:.965rem}
.gold{background:var(--gold);color:#152e29;font-weight:600}
.gold:hover{background:#fff0cd;box-shadow:0 4px 24px #ecc68225}
.gold svg{transition:transform .32s var(--ease)}
.gold:hover svg{transform:translateX(3px)}
.outline-btn{border:1px solid #fafff791;background:#ffffff0d;color:#fff}
.outline-btn:hover{background:#ffffff26;border-color:#fafff7}
.plan{min-height:2.75rem;gap:.5rem;font-size:.94rem;color:#f5f6f1;padding-inline:.65rem;border-radius:2rem}
.plan:hover{color:var(--gold)}
.pager{position:absolute;right:0;bottom:1.7rem;gap:.6rem;color:white}
.explore{
  position:absolute;left:50%;transform:translateX(-50%);bottom:1.7rem;display:flex;flex-direction:column;
  align-items:center;justify-content:center;gap:.25rem;min-height:2.75rem;padding-inline:1rem;
  font-size:.79rem;letter-spacing:.18em;color:#fff6de;line-height:1.4;
}
.explore svg{color:var(--gold);transition:transform .45s var(--settle)}
.explore:hover svg{transform:translateY(4px)}
.pager>button{
  display:grid;place-items:center;border-radius:50%;width:2.75rem;height:2.75rem;
  background:#0b2b297a;border:1px solid #fff9de70;
}
.pager>button:hover{background:#ffffffed;color:#163b33}
.pager svg{width:1.25rem}
.position button{height:2.75rem;width:1.75rem;justify-content:center;border-radius:2rem}
.position button[aria-pressed=true]{width:2.5rem}
.position span{width:.4rem;height:.4rem;border-radius:2rem;background:#ffffffa6}
.position button[aria-pressed=true] span{width:1.75rem;background:var(--gold)}
.position button:hover span{background:#fff}
.position button,.position span{transition:width .45s var(--settle),background-color .24s}
@media(pointer:coarse){
  .position button,.position button[aria-pressed=true]{width:44px}
}
@media(prefers-reduced-motion:no-preference){
  .eyebrow{animation:settle-in .65s var(--settle) backwards}
  .hero-actions>button,.position button,.pager>button svg,.explore span{animation:light-up .5s ease .16s backwards}
}
@container site (max-width:70rem){
  .hero-text{width:54%;padding-left:1.5%}
  .hero-actions{gap:.625rem}
  .hero-actions .btn{padding-inline:1.1rem}
  .hero-text p{font-size:.96rem}
  .exhibit{left:75%;height:min(80%,43cqw);--to-center:-25cqw}
  .pager,.explore{bottom:1.15rem}
}
@container site (max-width:56rem){
  .hero{--stage-height:max(24rem,var(--available))}
  .stage{padding-block:2rem 4.5rem}
  .hero-text{width:56%}
  .hero h1{font-size:clamp(2.4rem,6vw,3.25rem)}
  .hero h1.long{font-size:max(1.6rem,3.45vw)}
  .nameplate{gap:.65rem;min-height:3.75rem;margin-block:.5rem}
  .eyebrow{font-size:.78rem}
  .meta,.hero-text p{font-size:.88rem}
  .hero-actions{margin-top:1.4rem;gap:.5rem}
  .hero-actions .btn,.plan{font-size:.85rem;gap:.35rem}
  .hero-actions .btn{padding-inline:.78rem;min-height:2.75rem}
  .plan{padding-inline:.25rem}
  .exhibit{left:76%;top:44%;height:min(42cqw,76%);--to-center:-26cqw}
  .pager{right:3%;bottom:.8rem}
  .explore{left:3%;transform:none;bottom:.8rem;flex-direction:row;padding:0}
}
@container site (width <= max(42rem,min(96svh,70rem))){
  .hero{
    --side:min(85cqw,43svh,25rem,max(var(--min-art,12rem),var(--available) - 14rem));
    --top-gap:clamp(.25rem,2svh,1.75rem);
    --stage-height:max(var(--available),var(--side) + 13.5rem);
    --horizon:calc(var(--bar-height) + var(--top-gap) + var(--side) + 2rem);
  }
  .stage{
    grid-template-columns:minmax(0,1fr);justify-items:center;align-content:space-evenly;
    padding-block:var(--top-gap) 1rem;
  }
  .exhibit{position:relative;left:0;top:0;transform:none;height:auto;width:var(--side);transform-origin:center}
  .hero-text{display:contents}
  .eyebrow,.hero-text p{display:none}
  .labels{z-index:1;max-width:100%;text-align:center}
  .nameplate{justify-content:center;gap:.55rem;margin:.65rem 0 .25rem;min-height:2.88rem}
  .hero h1{font-size:clamp(2.1rem,10vw,3.1rem)}
  .hero h1.long{font-size:clamp(1.3rem,6.5vw,2rem)}
  .seal{font-size:.675rem;margin:0}
  .meta{justify-content:center;gap:.7rem;font-size:.875rem;letter-spacing:.065em}
  .hero-actions{z-index:1;justify-content:center;margin-top:1.3rem;gap:.65rem}
  .hero-actions .btn{font-size:.88rem;padding-inline:.9rem}
  .plan{padding:0 .2rem}
  .hero-actions svg{width:1rem}
  .plan svg{display:none}
  .pager{display:contents}
  .pager>button{
    position:absolute;z-index:2;grid-row:1/2;top:calc(50% - 22px);
    width:44px;height:44px;background:#092622ad;
  }
  .pager>button:hover{color:white;background:#092622dc}
  .pager>button:first-of-type{left:0}
  .pager>button:last-of-type{right:0}
  .explore{display:none}
  .position{margin-top:.25rem;z-index:2}
  .position button,.position button[aria-pressed=true]{width:2.75rem}
  .position span{height:.32rem;width:.32rem}
  .position button[aria-pressed=true] span{width:1.45rem}
}
@container site (42rem < width <= min(96svh,70rem)){
  .hero{--side:min(48svh,34rem);--top-gap:.5rem}
  .hero h1{font-size:3.5rem}
  .hero h1.long{font-size:2.5rem}
  .seal{font-size:.9rem}
  .meta{font-size:1rem}
  .hero-actions .btn,.plan{font-size:1rem;padding-inline:1.4rem;min-height:3rem}
  .pager>button:first-of-type{left:9%}
  .pager>button:last-of-type{right:9%}
}
@container site (max-width:23rem){
  .hero-actions .btn{padding-inline:.7rem;font-size:.83rem}
  .gold svg{display:none}
  .hero-actions{gap:.4rem}
  .hero{--top-gap:1rem}
}
@container site (max-width:19rem){
  .hero{--side:calc(100cqw - 1.25rem - 92px);--top-gap:.5rem}
  .stage{padding-bottom:.5rem}
  .pager>button:first-of-type{left:0}
  .pager>button:last-of-type{right:0}
  .position button,.position button[aria-pressed=true]{width:44px}
  .meta{flex-wrap:wrap;gap:.4rem}
  .meta i{display:none}
  .hero-actions{flex-direction:column;align-items:stretch;width:92%}
  .plan{justify-content:center}
  .hero h1{font-size:1.6rem}
  .hero h1.long{font-size:1.1rem}
  .seal{display:none}
}
</style>
