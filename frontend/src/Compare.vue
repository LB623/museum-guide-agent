<script setup lang="ts">
import {computed,ref,watch} from 'vue'
import {X, ExternalLink, ArrowLeftRight, Plus, Trash2} from 'lucide-vue-next'
import {useVisit,titleOf} from './visit'
import {useGallery,checked,type Detail,type Card} from './store'
import Dialogue from './Dialogue.vue'
const t=useVisit(),g=useGallery(),s=t.state
const details=ref<Detail[]>([]),error=ref(''),different=ref(false),retry=ref(0)
const available=computed(()=>g.cards.filter(a=>!s.compare.includes(a.id)))
const ids=computed(()=>s.compare.join())
const replacing=computed(()=>t.byId.get(t.replacing))
function choose(e:Event,index?:number){
  const el=e.target as HTMLSelectElement
  if(index==null)t.add(el.value)
  else s.compare.splice(index,1,el.value)
  el.value=''
}
function swap(index:number){
  const order=s.compare
  const other=index?index-1:1
  ;[order[index],order[other]]=[order[other],order[index]]
}
watch([ids,retry],async(_,__,cleanup)=>{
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
    <button class="icon" aria-label="关闭" @click="t.show('')"><X/></button>
  </header>
  <div class="notice" v-if="replacing" role="alert">
    已选三件，加入{{titleOf(replacing)}}要替换哪一件？
    <div class="flex flex-wrap gap-2 mt-3">
      <button class="small-btn" v-for="a in t.selected" :key="a.id" @click="replace(a)">替换{{titleOf(a)}}</button>
      <button class="small-btn" @click="t.replacing=''">取消</button>
    </div>
  </div>
  <div class="flex items-center flex-wrap gap-4 my-4">
    <label class="flex items-center gap-1"><Plus :size="16"/><select class="field" aria-label="添加文物" :disabled="!!replacing" @change="choose($event)">
      <option value="" selected disabled>添加文物</option>
      <option v-for="a in available" :key="a.id" :value="a.id">{{titleOf(a)}}</option>
    </select></label>
    <label v-if="t.selected.length>1"><input type="checkbox" v-model="different"> 只看差异</label>
    <button v-if="t.selected.length" class="link ml-auto" :disabled="!!replacing" @click="s.compare=[]"><Trash2 :size="14"/>清空</button>
  </div>
  <p v-if="s.compare.length<2" class="muted mb-4">选两到三件文物，逐项查看馆方档案和出处。</p>
  <p v-if="error" class="error" role="alert">{{error}} <button class="link" @click="retry++">重试</button></p>
  <div v-if="t.selected.length" class="matrix" role="region" aria-label="档案对照表" tabindex="0">
    <table>
      <thead><tr><th>文物</th>
        <th v-for="(a,i) in t.selected" :key="a.id">
          <div class="object"><img :src="a.cover" alt=""><span>{{a.name}}</span></div>
          <div class="flex gap-2 items-center mt-2">
            <select class="replace" :disabled="!!replacing" :aria-label="'替换'+titleOf(a)" @change="choose($event,i)">
              <option selected disabled value="">替换</option><option v-for="b in available" :key="b.id" :value="b.id">{{titleOf(b)}}</option>
            </select>
            <button v-if="s.compare.length>1" :disabled="!!replacing" :aria-label="'交换顺序'+titleOf(a)" @click="swap(i)"><ArrowLeftRight :size="15"/></button>
            <button :aria-label="'移除'+titleOf(a)" :disabled="!!replacing" @click="s.compare.splice(i,1)"><X :size="17"/></button>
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
        <tr v-for="m in bars" :key="m.type"><th>{{m.type}}</th><td v-for="(v,i) in m.values" :key="i">{{v.label}}<div class="bar" :style="{width:100*v.cm/m.max+'%'}"></div></td></tr>
        <tr><th scope="row">依据</th><td v-for="a in details" :key="a.id">
          <a v-for="src in a.sources" :key="src.url" :href="src.url" target="_blank" rel="noreferrer">{{src.title}} <ExternalLink :size="12"/></a>
        </td></tr>
      </tbody>
    </table>
  </div>
  <Dialogue v-if="details.length>1" :key="ids" :items="details"/>
</section>
</template>
<style scoped>
.compare{width:min(940px,94vw)}
.matrix{max-height:50dvh;overflow:auto;border:1px solid var(--line);border-radius:10px}
table{width:100%;font-size:14px;line-height:1.65;text-align:left;table-layout:fixed}
th,td{min-width:160px;padding:12px 16px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--pine);font-weight:500}
thead th{background:#e8efe7;position:sticky;top:0;z-index:2}
tr>th:first-child{width:85px;min-width:64px;left:0;position:sticky;background:#f2f3eb}
thead th:first-child{z-index:3}
td+td,th+th{border-left:1px solid var(--line)}
.object{display:flex;align-items:center;gap:12px;font:600 17px var(--serif)}
.object img{width:54px;height:62px;object-fit:cover;border-radius:6px}
.replace{font-size:12px;width:57px;border:1px solid #becfbf;border-radius:4px;background:white;padding:2px}
td a{display:block;color:#82612f;font-size:13px;margin-top:5px}
td a:hover{text-decoration:underline}
td a svg{display:inline-block}
.bar{height:6px;background:#479483;border-radius:4px;margin:8px 0}
.conversation{margin-top:16px;border-radius:12px;height:366px}
@media(max-width:790px){table{table-layout:auto}th,td{min-width:135px;padding:8px;font-size:13px}tr>th:first-child{width:50px;min-width:50px}.object{display:block;font-size:14px}.object img{margin-bottom:6px;width:43px;height:44px}.conversation{height:425px}}
</style>
