<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {NativeSelect} from '@/components/ui/native-select'
import {Spinner} from '@/components/ui/spinner'
import {computed,ref,watch} from 'vue'
import {X, ExternalLink, ArrowLeftRight, Plus, Trash2} from '@lucide/vue'
import {useVisit,titleOf} from './visit'
import {useGallery,checked,type Detail,type Card} from './store'
import Dialogue from './Dialogue.vue'
const t=useVisit(),g=useGallery(),s=t.state
const details=ref<Detail[]>([]),error=ref(''),different=ref(false),retry=ref(0)
const available=computed(()=>g.cards.filter(a=>!s.compare.includes(a.id)))
const ids=computed(()=>s.compare.join())
const replacing=computed(()=>t.byId.get(t.replacing))
const matrix=ref<HTMLElement>(),header=ref<HTMLTableSectionElement>(),pinnedHeight=ref(0)
// Long titles can wrap after a font, viewport or selection change. Leave at least
// a third of the scroll area for data, and keep keyboard focus below a pinned header.
watch([matrix,header],([box,head],_,cleanup)=>{
  if(!box||!head)return
  const observer=new ResizeObserver(()=>{
    const height=head.offsetHeight
    pinnedHeight.value=height<=box.clientHeight*2/3?height:0
  })
  observer.observe(box)
  observer.observe(head)
  cleanup(()=>observer.disconnect())
},{flush:'post'})
function swap(index:number){
  const order=s.compare
  const other=index?index-1:1
  ;[order[index],order[other]]=[order[other],order[index]]
}
watch([ids,retry],async(_,__,cleanup)=>{
  // Reorder already loaded columns in place, without collapsing a scrolled table.
  if(details.value.length>1&&details.value.length===s.compare.length){
    const loaded=new Map(details.value.map(a=>[a.id,a]))
    if(s.compare.every(id=>loaded.has(id))){
      details.value=s.compare.map(id=>loaded.get(id)!)
      return
    }
  }
  details.value=[];error.value=''
  const controller=new AbortController(),signal=controller.signal
  cleanup(()=>controller.abort())
  if(s.compare.length<2)return
  try{
    const items=await Promise.all(s.compare.map(async id=>(await checked('artifacts/'+id,{signal})).json()))
    if(!signal.aborted)details.value=items
  }catch(e){if(!signal.aborted)error.value=(e as Error).message}
},{immediate:true})
const fields=[
  ['period','时代'],['category','门类'],['shape','造型'],['dimensions','规格'],['origin','出土或来源'],['usage','用途']
] as const
const rows=computed(()=>fields.filter(([f])=>!different.value||new Set(details.value.map(a=>a[f])).size>1))
// Never compare different measurement types, conflicting sources or uncertain figures.
const bars=computed(()=>{
  if(details.value.length<2)return []
  const parse=(a:Detail)=>{
    if(['nmc-250991','nmc-247375'].includes(a.id)||/[约至～~—]|残高/.test(a.dimensions))return []
    return [...a.dimensions.matchAll(/(?:^|[，,、；;。\s])(通高|器身高|高|口径|器身长)\s*(\d+(?:\.\d+)?)\s*(厘米|毫米|米)/g)].map(m=>({
      type:m[1],label:m[2]+m[3],cm:Number(m[2])*(m[3]==='米'?100:m[3]==='毫米'?.1:1)
    }))
  }
  const records=details.value.map(parse)
  return records[0].flatMap(m=>{
    if(!records.every(group=>group.filter(v=>v.type===m.type).length===1))return []
    const values=records.map(group=>group.find(v=>v.type===m.type)!)
    const max=Math.max(...values.map(v=>v.cm))
    return max>0&&(!different.value||values.some(v=>v.cm!==max))?[{type:m.type,values,max}]:[]
  })
})
function replace(a:Card){s.compare.splice(s.compare.indexOf(a.id),1,t.replacing);t.replacing=''}
</script>
<template>
<section class="tool-sheet compare">
  <header class="dialog-title">
    <h2>文物对比 <small class="muted">{{s.compare.length}} / 3</small></h2>
    <Button variant="ghost" size="icon" aria-label="关闭" @click="t.show('')"><X/></Button>
  </header>
  <div class="notice" v-if="replacing" role="alert">
    已选三件，加入{{titleOf(replacing)}}要替换哪一件？
    <div class="flex flex-wrap gap-2 mt-3">
      <Button variant="outline" size="sm" v-for="a in t.selected" :key="a.id" @click="replace(a)">替换{{titleOf(a)}}</Button>
      <Button variant="outline" size="sm" @click="t.replacing=''">取消</Button>
    </div>
  </div>
  <div class="compare-tools">
    <label class="add"><Plus :size="16"/><NativeSelect aria-label="添加文物" :disabled="!!replacing" @pick="t.add($event)">
      <option value="" disabled>添加文物</option>
      <option v-for="a in available" :key="a.id" :value="a.id">{{titleOf(a)}}</option>
    </NativeSelect></label>
    <label v-if="t.selected.length>1" class="difference"><input type="checkbox" v-model="different"> 只看差异</label>
    <Button variant="link" v-if="t.selected.length" class="ml-auto" :disabled="!!replacing" @click="s.compare=[]"><Trash2 :size="16"/>清空</Button>
  </div>
  <p v-if="s.compare.length<2" class="muted mb-4">选两到三件文物，逐项查看馆方档案和出处。</p>
  <p v-if="error" class="error" role="alert">{{error}} <Button variant="link" @click="retry++">重试</Button></p>
  <div v-if="t.selected.length" ref="matrix" class="matrix" role="region" aria-label="档案对照表" tabindex="0"
    :class="{pinned:pinnedHeight}" :style="{'--header-height':pinnedHeight+'px'}">
    <table :style="{'--columns':t.selected.length}" aria-label="文物对比">
      <thead ref="header"><tr><th scope="col">文物</th>
        <th v-for="(a,i) in t.selected" :key="a.id" scope="col">
          <div class="object" :key="i"><img :src="a.cover" alt=""><span>{{a.name}}</span></div>
          <div class="column-actions">
            <NativeSelect variant="inline" class="replace" :disabled="!!replacing" :aria-label="'替换'+titleOf(a)" @pick="s.compare.splice(i,1,$event)">
              <option disabled value="">替换</option><option v-for="b in available" :key="b.id" :value="b.id">{{titleOf(b)}}</option>
            </NativeSelect>
            <Button variant="plain" v-if="s.compare.length>1" :disabled="!!replacing" title="交换顺序" :aria-label="'交换顺序'+titleOf(a)" @click="swap(i)"><ArrowLeftRight :size="16"/></Button>
            <Button variant="plain" :aria-label="'移除'+titleOf(a)" title="移除" :disabled="!!replacing" @click="s.compare.splice(i,1)"><X :size="17"/></Button>
          </div>
        </th>
      </tr></thead>
      <tbody v-if="details.length">
        <tr v-for="[field,label] in rows" :key="field">
          <th scope="row">{{label}}</th>
          <td v-for="a in details" :key="a.id">
            {{a[field]||'资料未载'}}
            <template v-if="field==='dimensions'">
              <template v-if="a.id==='nmc-247375'">
                <a href="https://www.chnmuseum.cn/portals/0/web/zt/202106dayuding/" target="_blank" rel="noreferrer">国博专题 · 通高 101.9 厘米 <ExternalLink :size="13"/></a>
                <a href="https://www.chnmuseum.cn/portals/0/web/zt/100n/guobao_content-1.html?id=23" target="_blank" rel="noreferrer">百年国博 · 高 102 厘米 <ExternalLink :size="13"/></a>
                <small>测量口径与取整方式未核准，不计算高度差。</small>
              </template>
              <a v-if="a.id==='nmc-250991'" :href="a.source" target="_blank" rel="noreferrer">国博馆藏 · 高 58.6 厘米 <ExternalLink :size="13"/></a>
              <a v-if="a.id==='nmc-250991'" href="https://www.chnmuseum.cn/portals/0/web/zt/100n/guobao_content-8.html?id=30" target="_blank" rel="noreferrer">国博导览 · 器身高 58.3 厘米 <ExternalLink :size="13"/></a>
            </template>
          </td>
        </tr>
        <tr v-for="m in bars" :key="m.type"><th scope="row">{{m.type}}</th><td v-for="(v,i) in m.values" :key="i">{{v.label}}<div class="track"><div class="bar" :style="{width:100*v.cm/m.max+'%'}"></div></div></td></tr>
        <tr><th scope="row">依据</th><td v-for="a in details" :key="a.id">
          <a v-for="src in a.sources" :key="src.url" :href="src.url" target="_blank" rel="noreferrer">{{src.title}} <ExternalLink :size="12"/></a>
        </td></tr>
      </tbody>
    </table>
    <p v-if="t.selected.length>1&&!details.length&&!error" role="status" class="muted loading"><Spinner :size="17"/>正在加载档案</p>
  </div>
  <Dialogue v-if="details.length>1" :key="ids" :items="details"/>
</section>
</template>
<style scoped>
.compare{width:min(1024px,94vw)}
.compare h2 small{display:inline-block;white-space:nowrap;font-variant-numeric:tabular-nums}
.compare-tools{display:flex;align-items:center;gap:8px 20px;flex-wrap:wrap;margin:18px 0}
.add{position:relative;min-width:0}
.add svg{position:absolute;top:50%;left:14px;translate:0 -50%;color:var(--pine);pointer-events:none}
.add .field{width:100%;max-width:18rem;padding-left:36px}
.difference{display:flex;align-items:center;gap:9px;cursor:pointer;font-size:.9rem}
.difference input{cursor:pointer;width:18px;height:18px}
@media(forced-colors:none){
  .difference input{
    appearance:none;width:2.2rem;height:1.35rem;padding:3px;display:flex;align-items:center;
    background:color-mix(in srgb,var(--muted) 70%,var(--soft));border-radius:999px;
    transition:background-color .22s;
  }
  .difference input::before{
    content:'';width:calc(1.35rem - 6px);aspect-ratio:1;background:var(--surface);
    box-shadow:0 1px 3px #021b1233;border-radius:50%;transition:transform .28s var(--settle),background-color .2s;
  }
  .difference input:checked{background:var(--accent)}
  .difference input:checked::before{transform:translateX(.85rem);background:var(--on-accent)}
}
.difference,.compare-tools .link{min-height:40px}
.compare-tools .link:hover:enabled{color:var(--heart)}
.matrix{
  --label:108px;--column:max(188px,9rem);
  max-height:max(300px,53dvh);overflow:auto;scrollbar-width:thin;border-radius:20px;
  box-shadow:0 0 0 1px var(--line);scroll-padding-left:var(--label);
}
table{width:100%;min-width:calc(var(--label) + var(--columns) * var(--column));font-size:.9rem;line-height:1.75;text-align:left;table-layout:fixed;border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums}
th,td{padding:14px 16px;vertical-align:top;overflow-wrap:anywhere;transition:background-color .18s}
th{color:var(--muted);font-weight:550}
thead th{background:var(--soft);vertical-align:bottom;border-bottom:1px solid var(--line)}
@media(min-height:491px){
  .pinned{scroll-padding-top:var(--header-height)}
  .pinned thead th{position:sticky;top:0;z-index:1}
}
tr>th:first-child{width:var(--label);left:0;position:sticky}
thead th:first-child{z-index:2;vertical-align:middle}
tbody th{background:var(--paper)}
@media(hover:hover){tbody tr:hover>*{background:var(--soft)}}
tbody tr:focus-within>*{background:var(--soft)}
tbody tr+tr>*{border-top:1px solid var(--line)}
.object{display:flex;align-items:center;gap:14px;font:700 1.15rem/1.45 var(--serif);color:var(--ink);text-wrap:balance;animation:place-art .32s var(--ease)}
@keyframes place-art{from{opacity:.4;transform:translateY(4px)}}
.object img{flex:none;width:68px;height:68px;object-fit:contain;background:#fff;padding:5px;border-radius:14px;box-shadow:var(--photo-shadow)}
.column-actions{display:flex;align-items:center;gap:4px;margin-top:10px;color:var(--pine)}
.column-actions button{display:grid;place-items:center;width:36px;min-height:36px;border-radius:50%}
.column-actions button:hover{background:var(--surface)}
.replace{font-size:.8125rem;width:64px;min-width:3.25em;min-height:36px;background:var(--surface);border-radius:10px;padding:3px 5px}
.replace:hover{box-shadow:0 0 0 1px var(--pine)}
td a{display:block;color:var(--pine);font-size:.8125rem;margin-top:5px}
td a:hover{text-decoration:underline}
td a svg{display:inline-block}
td small{display:block;color:var(--muted);font-size:.77rem;margin-top:4px}
.track{background:var(--soft);border-radius:5px;margin:8px 0}
.bar{height:6px;background:var(--accent);border-radius:inherit;transform-origin:left;animation:measure .48s var(--ease);transition:width .32s var(--ease)}
@keyframes measure{from{transform:scaleX(0)}}
.loading{display:flex;align-items:center;gap:10px;padding:20px}
.conversation{margin-top:20px;border-radius:18px;min-height:380px;overflow:hidden;border:0}
/* Let the dialog grow with wrapped controls while the transcript scrolls independently. */
.conversation :deep(.transcript){flex:1 0 10rem}
.conversation :deep(.talk-title label){max-width:100%;flex-wrap:wrap}
.conversation :deep(.talk-title select){max-width:100%}
@media(max-width:790px){
  .matrix{--column:max(138px,5.5rem);--label:56px}
  th,td{padding:10px 8px;font-size:.84rem}
  .object{display:block;font-size:.92rem}
  .object span{display:block;min-height:2lh}
  .object img{margin-bottom:8px;width:54px;height:54px}
  .column-actions{gap:0}
  .column-actions button{width:34px;min-height:40px}
  .replace{width:54px;min-height:40px;padding-inline:2px}
  .conversation{min-height:425px}
}
@media(max-width:540px){
  .compare-tools{margin:12px 0;column-gap:9px}
  .add{flex:1 1 8rem}
  .add svg{left:10px}
  .add .field{max-width:none;padding-inline:29px 6px;font-size:.9rem}
  .matrix{--column:max(132px,5.5rem);--label:52px}
  th,td{padding-inline:6px}
  .column-actions button{width:33px}
}
@container site (max-width:24rem){
  .add{flex-basis:100%}
}
@media(max-width:370px){
  .matrix{--label:44px;--column:max(110px,5.5rem)}
  .column-actions{margin-inline:-5px}
  .column-actions button{width:30px}
  .replace{width:48px;font-size:.78rem}
}
</style>
