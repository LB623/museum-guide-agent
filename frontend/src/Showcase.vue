<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {computed,ref} from 'vue'
import {ArrowRight,Camera,ChevronLeft,ChevronRight,Route} from '@lucide/vue'
import Backdrop from './Backdrop.vue'
import {type Card} from './store'
import {titleOf} from './visit'

const props=defineProps<{cards:Card[],scheduled:boolean}>()
const emit=defineEmits<{open:[card?:Card],plan:[]}>()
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
  'nmc-247255':'方腹四足，重达 832.84 千克。鼎内壁铸有“后母戊”三字，记下了商王母亲的庙号。',
  'nmc-247248':'器口藏在鹰背，双翼紧贴身侧。鹰的两腿与垂尾，恰好组成了陶鼎的三个支点。',
  'nmc-247230':'四位乐人围坐演奏，一位舞者立在中央。工匠巧妙调整比例，把驼背变成了一方舞台。',
  'nmc-252409':'九条金龙与九只金凤盘绕在冠顶和冠身，115 块宝石与 4414 颗珍珠点缀其间。',
  'nmc-250793':'从吻端沿着长鬣向后看，龙身弯成一枚缺口的环。光素的弧面，衬出头部细密的刻线。'
}
const lead=computed(()=>labels[selected.value.id]||selected.value.summary.split('。')[0]+'。')
function slide(step:number){
  direction.value=step
  index.value=(index.value+step+features.value.length)%features.value.length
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
  <section v-if="selected" class="hero shell" aria-label="馆藏精选" aria-roledescription="轮播图"
    :style="{'--direction':direction}" @keydown.left.prevent="slide(-1)" @keydown.right.prevent="slide(1)"
    @touchstart.passive="start=$event.touches.length===1?$event.touches[0]:undefined" @touchend.passive="swipe">
    <Backdrop/>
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
    <div class="exhibit">
      <Button variant="plain" class="art" @click="emit('open',selected)" :aria-label="'查看'+selected.name">
        <Transition name="reveal" appear>
          <img :key="selected.id" :data-id="selected.id" :src="selected.cover" alt="" draggable="false" fetchpriority="high">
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
            <h1 :class="{long:titleOf(selected).length>6}">{{titleOf(selected)}}</h1>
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
    <div v-if="features.length>1" class="pager">
      <div class="position" aria-hidden="true">
        <span v-for="(_,i) in features" :key="i" :class="{current:i===index}"></span>
      </div>
      <Button variant="plain" aria-label="上一件精选" @click="slide(-1)"><ChevronLeft/></Button>
      <Button variant="plain" aria-label="下一件精选" @click="slide(1)"><ChevronRight/></Button>
    </div>
  </section>
</template>

<style scoped>
.hero{
  --gold:#efdbac;
  position:relative;isolation:isolate;overflow:hidden;border-radius:1.8rem;
  min-height:clamp(25rem,31vw,29rem);
  background:
    radial-gradient(ellipse at 71% 95%,#102e29,transparent 48%),
    radial-gradient(ellipse 32% 120% at 73% 38%,#92a589,#426958 43%,#17453e 70%,transparent),
    linear-gradient(115deg,#0b2f2c,#16423b 52%,#0b322e);
  color:#fff;display:grid;align-items:center;
}
.hero::before{
  content:"";position:absolute;inset:0;
  background:linear-gradient(120deg,transparent 40%,#ffecb91f 58%,transparent 70%);
}
.hero::after{
  content:"";position:absolute;inset:0;pointer-events:none;
  background:linear-gradient(0deg,#041c1acd,transparent 26%),linear-gradient(90deg,#05241f70,#0b312e52 32%,transparent 54%);
  z-index:0;
}
.hero :focus-visible{outline-color:var(--gold)}
.exhibit{
  position:absolute;z-index:1;left:72%;top:47%;transform:translate(-50%,-50%);
  height:86%;aspect-ratio:1;width:auto;max-width:40%;
}
.exhibit::before,.exhibit::after{
  position:absolute;content:"";pointer-events:none;
  bottom:-2%;height:20%;width:122%;left:-11%;
  background:radial-gradient(ellipse closest-side,#ced7ad29,transparent);
}
.exhibit::after{
  bottom:-.6%;height:17%;width:108%;left:-4%;
  background:radial-gradient(ellipse closest-side,#010907e6 12%,#061a16aa 52%,transparent);
}
.art{display:block;position:relative;z-index:1;width:100%;height:100%;border-radius:1.5rem}
.art img{
  width:100%;height:100%;object-fit:contain;position:absolute;inset:0;
  filter:url(#ceramic) drop-shadow(4px 12px 12px #01181547);
  transition:transform .72s var(--ease),opacity .4s ease;
}
/* Exclude the studio floor between the feet of these two square cover photos. */
.art img[data-id="nmc-247255"]{
  filter:url(#bronze);
  clip-path:polygon(0 0,100% 0,100% 78%,87% 78%,86.5% 92.3%,81% 93%,76.4% 92%,76% 81%,69.5% 80%,69.4% 86%,64% 86.8%,59.8% 86%,58.8% 80%,38% 80%,37.6% 95%,34% 96.3%,28% 96%,27.5% 83%,24% 83%,24% 89.7%,21% 91%,14% 91%,13% 82%,0 82%);
}
.art img[data-id="nmc-247248"]{
  clip-path:polygon(0 0,100% 0,100% 78%,77.1% 79%,78% 84.5%,74.4% 85.8%,71% 85%,67% 82%,64.4% 81.4%,62% 88.7%,57% 89.4%,50% 88.6%,46% 87.5%,45% 84%,49.5% 83%,50.5% 80%,44.5% 80%,43.3% 83.5%,34% 84.1%,29% 82.6%,29% 76%,0 76%);
}
.exhibit:has(img[data-id="nmc-247248"])::after{transform:translateY(-36%) scaleX(.72)}
.exhibit:has(img[data-id="nmc-250793"])::after{transform:translateY(-44%) scaleX(.6)}
.exhibit:has(img[data-id="nmc-252409"])::after{opacity:.48}
.exhibit::after{transition:transform .45s var(--ease),opacity .3s}
.art .reveal-enter-from{opacity:0;transform:translateX(calc(var(--direction) * 8%)) scale(.94)}
.art .reveal-leave-to{opacity:0;transform:translateX(calc(var(--direction) * -6%)) scale(.98)}
.art .reveal-leave-active{transition-duration:.26s}
@media(hover:hover){.art:hover img:not([class*="reveal"]){transform:scale(1.035)}}
.hero-text{position:relative;z-index:1;margin-left:6%;width:46%;padding:3rem 0}
.eyebrow{display:flex;align-items:center;color:var(--gold);font-size:.875rem;font-weight:500;letter-spacing:.25em;gap:.8rem}
.eyebrow svg{width:2.5rem}
.labels{display:grid}
.labels>div{grid-area:1/1}
.label-enter-active{transition:opacity .36s ease .06s,transform .5s var(--ease) .06s}
.label-leave-active{transition:opacity .15s ease,transform .25s var(--ease)}
.label-enter-from{opacity:0;transform:translateY(.7rem)}
.label-leave-to{opacity:0;transform:translateY(-.45rem)}
.hero h1{
  font:600 clamp(3.05rem,4.8vw,4.55rem)/1.25 var(--serif);letter-spacing:.085em;color:#fffdf6;
  margin:.85rem 0 .75rem;text-wrap:balance;
}
.hero h1.long{font-size:clamp(1.75rem,3.1vw,2.75rem);line-height:1.35;letter-spacing:.035em;min-height:clamp(3.81rem,6vw,5.69rem);display:flex;align-items:center}
.meta{display:flex;align-items:center;gap:.875rem;font-size:1rem;letter-spacing:.1em;color:#f2e9d3}
.meta i{height:.85em;width:1px;background:#efdbac80}
.hero-text p{font-size:.97rem;line-height:1.85;letter-spacing:.035em;color:#d3e2dc;max-width:25em;margin-top:1.05rem;text-wrap:balance}
.hero-actions,.plan,.pager,.position{display:flex;align-items:center}
.hero-actions{gap:.875rem;flex-wrap:wrap;margin-top:2rem}
.hero-actions .btn{min-height:2.875rem;padding:.5rem 1.4rem}
.gold{background:var(--gold);color:#162f29;font-weight:600}
.gold:hover{background:#fbe8bd}
.gold svg{transition:transform .32s var(--ease)}
.gold:hover svg{transform:translateX(3px)}
.outline-btn{border:1px solid #fafff780;background:#ffffff0a;color:#fff}
.outline-btn:hover,.pager button:hover{background:#ffffff26}
.plan{min-height:2.75rem;gap:.5rem;font-size:.91rem;color:#f4f5ef;padding-inline:.6rem}
.plan:hover{color:var(--gold)}
.pager{position:absolute;z-index:2;right:2rem;bottom:1.625rem;gap:.6rem}
.pager button{
  display:grid;place-items:center;border-radius:50%;width:2.5rem;height:2.5rem;
  background:#15322e66;border:1px solid #eef5e861;
}
.pager svg{width:1.15rem}
.position{gap:.42rem;margin-right:.75rem}
.position span{height:.375rem;width:.375rem;background:#ffffff66;border-radius:1rem;transition:width .45s var(--ease),background-color .35s}
.position .current{width:1.5rem;background:var(--gold)}
@container site (max-width:70rem){
  .hero-text{margin-left:4.5%;width:51%}
  .hero-actions{gap:.625rem}
  .hero-actions .btn{padding-inline:1.1rem}
  .hero-text p{max-width:24em}
  .exhibit{left:74%;height:min(84%,36vw)}
  .pager{right:1.5rem;bottom:1.2rem}
}
@container site (max-width:56rem){
  .hero{min-height:22rem}
  .hero-text{width:53%;padding:2rem 0}
  .hero h1{font-size:clamp(2.2rem,5vw,3.05rem)}
  .hero h1.long{min-height:clamp(2.75rem,6.25vw,3.81rem);font-size:max(1.6rem,3.3vw)}
  .eyebrow{font-size:.78rem}
  .meta,.hero-text p{font-size:.875rem}
  .hero-actions{margin-top:1.5rem;gap:.5rem}
  .hero-actions .btn,.plan{font-size:.83rem;gap:.35rem}
  .hero-actions .btn{padding-inline:.8rem}
  .plan{padding-inline:.25rem}
  .exhibit{left:77%;top:43%;height:min(33vw,75%)}
}
@container site (max-width:42rem){
  .hero{
    padding:1.35rem .85rem 1.5rem;grid-template-columns:minmax(0,1fr);grid-template-rows:auto auto;justify-items:center;border-radius:1.5rem;
    background:radial-gradient(ellipse 70% 55% at 50% 26%,#95a887,#2f5d50 51%,transparent),linear-gradient(#103d35,#0d302e);
  }
  .hero::after{background:linear-gradient(transparent 37%,#0d302e 65%)}
  .exhibit{position:relative;left:0;top:0;transform:none;max-width:75%;height:clamp(10rem,51vw,13.25rem)}
  .hero-text{display:contents}
  .eyebrow,.hero-text p{display:none}
  .labels{z-index:1;max-width:100%;text-align:center}
  .hero h1,.hero h1.long{font-size:clamp(1.8rem,8vw,2.35rem);margin:.8rem 0 .4rem;min-height:0;display:block}
  .hero h1.long{font-size:clamp(1.35rem,6vw,1.9rem);line-height:1.66}
  .meta{justify-content:center;gap:.65rem;font-size:.82rem;letter-spacing:.06em}
  .hero-actions{z-index:1;justify-content:center;margin-top:1.1rem}
  .hero-actions .btn{font-size:.84rem;min-height:2.75rem;padding-inline:.8rem}
  .plan{padding:0 .15rem}
  .hero-actions svg{width:1rem}
  .plan svg{display:none}
  .pager{display:contents}
  .pager button{position:absolute;z-index:2;top:clamp(5rem,25.5vw,6.625rem);width:2.75rem;height:2.75rem}
  .pager button:first-of-type{left:.65rem}
  .pager button:last-of-type{right:.65rem}
  .position{margin:1.15rem 0 0;z-index:2}
  .position span{height:.28rem;width:.28rem}
  .position .current{width:1.1rem}
}
@container site (max-width:23rem){
  .hero-actions .btn{padding-inline:.68rem}
  .gold svg{display:none}
  .hero-actions{gap:.4rem}
}
@container site (max-width:19rem){
  .hero{min-height:auto;padding:1rem .5rem}
  .exhibit{height:auto;width:calc(100% - 88px)}
  .pager button{top:calc(1rem + (100vw - 160px)/2);height:44px;width:44px}
  .pager button:first-of-type{left:4px}
  .pager button:last-of-type{right:4px}
  .meta{flex-wrap:wrap;gap:.4rem}
  .hero-actions{flex-direction:column;align-items:stretch;width:92%}
  .plan{justify-content:center}
  .hero h1{font-size:1.65rem}
  .hero h1.long{line-height:1.35}
}
</style>
