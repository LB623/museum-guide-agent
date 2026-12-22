<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {computed,ref,watchPostEffect,onUnmounted} from 'vue'
import {Download,X,Sparkles,ArrowLeft,Ticket,ChevronDown} from '@lucide/vue'
import {checked,post,useGallery,type Card} from './store'
import {useVisit,titleOf} from './visit'
const t=useVisit(),g=useGallery(),s=t.state
const emit=defineEmits(['browse'])
const canvas=ref<HTMLCanvasElement>(),busy=ref(false),fallback=ref(false),prose=ref('')
const controller=new AbortController()
onUnmounted(()=>controller.abort())
const day=new Date().toLocaleDateString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit'}).replaceAll('/',' . ')
const periods=computed(()=>[...new Set(t.visited.map(c=>c.dynasty))])
const top=computed(()=>{
  const freq=new Map<string,number>()
  for(const c of t.visited)freq.set(c.category,(freq.get(c.category)||0)+1)
  const order=[...freq.entries()].sort((a,b)=>b[1]-a[1])
  return t.visited.length>=2&&order[0][1]!==order[1]?.[1]?order[0][0]:''
})
const badge=computed(()=>(top.value.replace(/器$/,'')||'馆藏')+'探索者')
const recommendation=computed(()=>{
  const options=g.cards.filter(a=>!s.seen.includes(a.id)&&!s.skipped.includes(a.id))
  function relation(a:Card){
    const similar=t.visited.find(c=>c.category===a.category)
    const era=t.visited.find(c=>c.dynasty===a.dynasty)
    const tag=a.tags.find(v=>t.visited.some(c=>c.tags.includes(v)))
    if(similar)return {n:3,why:'同属'+a.category+'，看看它和'+titleOf(similar)+'的造型有何不同。'}
    if(era)return {n:2,why:'和'+titleOf(era)+'同属'+era.dynasty+'，看看当时的另一种工艺。'}
    if(tag)return {n:1,why:'沿着「'+tag+'」这个主题继续探索。'}
  }
  const next=options.map(c=>({c,r:relation(c)})).sort((a,b)=>(b.r?.n||0)-(a.r?.n||0))[0]
  return next?.r?'下一件  /  '+titleOf(next.c)+'　'+next.r.why:'旅程回顾  /  '+t.visited.slice(0,2).map(titleOf).join('、')+'，哪一个细节让你印象最深？'
})
const local=computed(()=>t.visited.slice(0,2).map(c=>titleOf(c)+'，'+(c.shape||c.summary).split('。')[0]+'。').join(''))
const summary=computed(()=>t.visited.length+' 件文物 · '+periods.value.length+' 个时期 · '+s.questions+' 个问题')
const extra=computed(()=>t.visited.length>3?'另看过 '+(t.visited.length-3)+' 件':'')
async function polish(){
  if(busy.value)return
  busy.value=true;fallback.value=false
  try{
    const res=await checked('souvenir',post({artifact_ids:s.seen.slice(0,3)},controller.signal))
    const {text}=await res.json()
    if(!text||!text.includes(t.visited[0].name)||text.length>64||/[0-9]|[零一二三四五六七八九十百两]+[个次件种年]/.test(text)||
      g.cards.some(c=>!s.seen.slice(0,3).includes(c.id)&&text.includes(c.name)))throw Error()
    prose.value=text
  }catch{fallback.value=true;prose.value=''}
  finally{busy.value=false}
}
function save(){
  if(!canvas.value)return
  const link=document.createElement('a')
  link.download='我的国博之旅.png';link.href=canvas.value.toDataURL('image/png')
  link.click()
}
watchPostEffect(()=>{
  if(!canvas.value||!t.visited.length)return
  const ctx=canvas.value.getContext('2d')!
  const pine='#153e36',ink='#203d36',gold='#dabc81',umber='#846232',ivory='#fcf6e8'
  const face='"Songti SC","Noto Serif SC",SimSun,serif'
  function rect(x:number,y:number,w:number,h:number,color:string){ctx.fillStyle=color;ctx.fillRect(x,y,w,h)}
  function line(text:string,x:number,y:number,size:number,color:string,width=880,bold=false){
    ctx.font=(bold?'bold ':'')+size+'px '+face;ctx.fillStyle=color
    ctx.fillText(text,x,y,width)
  }
  function paragraph(text:string,y:number,room:number,color:string){
    let size=34,rows:string[]=[]
    do{
      ctx.font=size+'px '+face
      let row=''
      rows=[]
      for(const char of text){
        if(ctx.measureText(row+char).width>854&&!/[。！？，、]/.test(char)){rows.push(row);row=''}
        row+=char
      }
      rows.push(row)
      if(rows.length*size*1.47<=room)break
      size--
    }while(size>13)
    rows.forEach((row,i)=>line(row,102,y+i*size*1.47,size,color))
  }
  rect(0,0,1080,1440,pine)
  ctx.save();ctx.translate(917,151)
  ctx.strokeStyle='#dabc813d';ctx.lineWidth=2.5
  for(const radius of [115,126,195,205,220,312]){
    ctx.beginPath();ctx.arc(0,0,radius,0,Math.PI*2);ctx.stroke()
  }
  for(let i=0;i<28;i++){
    ctx.rotate(Math.PI/14);ctx.beginPath()
    ctx.moveTo(0,132);ctx.lineTo(17,149);ctx.lineTo(17,178);ctx.lineTo(0,190)
    ctx.lineTo(-17,178);ctx.lineTo(-17,149);ctx.closePath();ctx.stroke()
    ctx.strokeRect(-7,151,14,20)
  }
  ctx.restore()
  rect(47,327,986,1066,ivory)
  ctx.strokeStyle=gold;ctx.lineWidth=2;ctx.strokeRect(34,34,1012,1372)
  line('参 观 纪 念     /     '+day,100,117,31,gold)
  line('我的中国国家博物馆之旅',94,244,74,ivory,899,true)
  const stats=[[t.visited.length,'件文物'],[periods.value.length,'个时期'],[s.questions,'个问题']] as const
  stats.forEach(([amount,label],i)=>{
    const x=102+i*301
    line(String(amount),x,470,100,pine,123)
    line(label,x+Math.min(127,amount>9?120:73),466,32,umber)
    if(i>0)rect(x-40,386,1,94,'#d9c9a9')
  })
  rect(102,533,874,2,'#ddcfb0')
  line('参 观 足 迹',102,605,32,umber)
  line(extra.value,735,605,29,umber,240)
  t.visited.slice(0,3).forEach((a,i)=>{
    const y=691+75*i
    line('0'+(i+1),102,y,34,umber)
    line(a.name,178,y,45,ink,598,true)
    line(a.dynasty,811,y,31,umber,165)
  })
  rect(102,897,874,2,'#ddcfb0')
  line('「'+badge.value+'」',82,987,50,pine,845,true)
  paragraph(prose.value||local.value,1059,148,ink)
  paragraph(recommendation.value,1220,104,umber)
  line('中国国家博物馆智能导览    ·    非官方课程设计',102,1342,27,umber)
})
</script>
<template>
<section class="tool-sheet report">
  <header class="dialog-title">
    <div class="flex items-center gap-2"><Button variant="ghost" size="icon" aria-label="返回本次参观" @click="t.show('visit')"><ArrowLeft :size="18"/></Button><h2>参观纪念卡</h2></div>
    <Button variant="ghost" size="icon" aria-label="关闭" @click="t.show('')"><X/></Button>
  </header>
  <div v-if="!t.visited.length" class="empty"><Ticket :size="38"/>还没有足迹，打开一件文物的档案再来留念吧。<Button @click="emit('browse')">探索馆藏</Button></div>
  <div v-else class="preview">
    <canvas ref="canvas" width="1080" height="1440" role="img" :aria-label="'我的中国国家博物馆之旅，'+summary"></canvas>
    <div class="review">
      <h3>{{badge}}</h3>
      <p class="stats">{{summary}}</p>
      <p class="muted">所涉时期　{{periods.join('、')}}</p>
      <p class="recap" aria-live="polite"><span :key="prose">{{prose||local}}</span></p>
      <p class="muted suggestion">{{recommendation}}</p>
      <details><summary>完整足迹 · {{t.visited.length}} 件 <ChevronDown :size="17"/></summary>
        <ol aria-label="完整足迹" tabindex="0"><li v-for="c in t.visited" :key="c.id">{{c.name}}</li></ol>
      </details>
      <Button class="w-full" @click="save"><Download :size="18"/>保存 PNG</Button>
      <Button variant="outline" size="sm" class="mt-3 w-full" v-if="g.status?.configured.chat" :disabled="busy" @click="polish"><Sparkles :size="15"/>{{busy?'正在润色…':'润色回顾文字'}}</Button>
      <p v-if="fallback" class="notice" role="alert">润色暂不可用或未通过核对，已使用本地文案。</p>
      <p class="muted mt-2">导出在本机完成，不含照片和对话。仅点击润色时将前三件藏品介绍发往 DeepSeek。</p>
    </div>
  </div>
</section>
</template>
<style scoped>
.report{width:min(900px,94vw)}
.empty svg{color:var(--pine)}
.preview{display:grid;grid-template-columns:minmax(0,1.06fr) minmax(0,1fr);gap:clamp(24px,4vw,44px);align-items:start;line-height:1.8}
canvas{
  width:100%;height:auto;margin-block:auto;border-radius:14px;
  box-shadow:0 18px 32px -12px #0d292342,0 3px 8px #10241a10;
  animation:print-in .54s var(--settle);
}
@keyframes print-in{from{transform:translateY(12px) scale(.97);opacity:.4}}
.review{align-self:center}
h3{font:700 1.9rem/1.4 var(--serif);color:var(--pine);letter-spacing:.035em}
.stats{font-weight:550;margin:10px 0 2px;font-variant-numeric:tabular-nums}
.recap{margin:1rem 0}
.recap span{display:block;animation:show-recap .3s var(--ease)}
@keyframes show-recap{from{opacity:.25;transform:translateY(3px)}}
.suggestion{padding-left:1em;border-left:2px solid color-mix(in srgb,var(--pine) 32%,var(--soft))}
details{margin:18px 0;border-block:1px solid var(--line)}
summary{color:var(--pine);display:flex;align-items:center;justify-content:space-between;min-height:46px;list-style:none}
summary::-webkit-details-marker{display:none}
summary svg{transition:transform .24s var(--ease)}
details[open] summary svg{transform:rotate(180deg)}
@supports (interpolate-size:allow-keywords){
  details::details-content{
    interpolate-size:allow-keywords;
    overflow:clip;block-size:0;opacity:0;
    transition:block-size .3s var(--ease),opacity .24s,content-visibility .3s allow-discrete;
  }
  details[open]::details-content{block-size:auto;opacity:1}
  @media(prefers-reduced-motion:reduce){
    details::details-content{transition:none}
  }
}
ol{color:var(--ink);font-size:.875rem;max-height:152px;overflow:auto;scrollbar-width:thin;padding:4px 10px 4px 2rem;list-style:decimal;margin:0 0 12px}
li{padding-left:6px}
li::marker{color:var(--muted);font-variant-numeric:tabular-nums}
@media(max-width:700px){
  .preview{grid-template-columns:minmax(0,1fr);gap:24px;margin-top:20px}
  canvas{width:min(100%,312px);margin-inline:auto}
  h3{font-size:1.5rem}
}
</style>
