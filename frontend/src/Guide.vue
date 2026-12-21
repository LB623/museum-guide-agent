<script setup lang="ts">
import {onMounted, onUnmounted, ref, shallowRef} from 'vue'
import {Camera,Check,ChevronRight,ExternalLink,Heart,ImagePlus,Info,LoaderCircle,RefreshCw,ScanLine,Network,Columns2,Route,X} from 'lucide-vue-next'
import {ApiError,checked,post,useGallery,type Card,type Result,type Selection,type Detail} from './store'
import Picture from './Picture.vue'
import Dialogue, {type PhotoDraft} from './Dialogue.vue'
import {useVisit} from './visit'
const t=useVisit(),s=t.state
const selection=ref<Selection>(),drawing=ref(false),sending=ref(false)
const draft=shallowRef<PhotoDraft>()
const props=defineProps<{initial?:Card}>()
const emit=defineEmits(['close','browse'])
const gallery=useGallery()
type Example={path:string,url:string,license:string,description:string,credit:string}
const examples=ref<Example[]>([])
const loadingSample=ref('')
let sampleRequest:AbortController|undefined
const input=ref<HTMLInputElement>(), photo=ref(''), file=ref<File>(), busy=ref(false), error=ref(''), dragging=ref(false)
const data=ref<Detail>(), result=ref<Result>(), token=ref('')
const controller=new AbortController(), signal=controller.signal
function cancelSample(){
  sampleRequest?.abort()
  sampleRequest=undefined
  loadingSample.value=''
}
function clearVisit(){
  cancelSample()
  if(data.value)draft.value=undefined
  if(token.value) void checked('visits/'+token.value,{method:'DELETE',keepalive:true}).catch(()=>{})
  token.value=''
  result.value=undefined
  data.value=undefined
  error.value=''
  selection.value=undefined
  drawing.value=sending.value=false
  if(photo.value) URL.revokeObjectURL(photo.value)
  file.value=undefined
  photo.value=''
}
function recoverPhoto(pending:PhotoDraft){
  clearVisit()
  draft.value=pending
  error.value='照片已过期。请重新识别同一件文物，继续上次的问题。'
}
onUnmounted(()=>{controller.abort(); clearVisit()})
onMounted(async()=>{
  if(props.initial){void view(props.initial);return}
  try{examples.value=await (await checked('examples',{signal})).json()}catch{/* browser upload is independent */}
})
async function sample(item:Example){
  if(busy.value)return
  cancelSample()
  const request=new AbortController()
  sampleRequest=request
  loadingSample.value=item.path
  error.value=''
  try{
    const response=await fetch(item.path,{signal:request.signal})
    if(!response.ok) throw Error()
    const blob=await response.blob()
    if(sampleRequest===request) pick(new File([blob],'example.jpg',{type:blob.type}))
  }catch{
    if(sampleRequest===request) error.value='暂时无法加载这张示例照片，请换一张。'
  }finally{
    if(sampleRequest===request) cancelSample()
  }
}
function chooseFile(){
  cancelSample()
  input.value?.click()
}
function pick(f?:File){
  if(!f||busy.value) return
  clearVisit()
  if(f.size>10485760 || !['image/png','image/jpeg','image/webp'].includes(f.type)){
    error.value='请选择一张 10 MB 以内的 JPG、PNG 或 WebP 图片。'
    return
  }
  file.value=f
  photo.value=URL.createObjectURL(f)
}
function drop(e:DragEvent){
  dragging.value=false
  cancelSample()
  if(e.dataTransfer?.files.length!==1){error.value='每次只能识别一张照片。';return}
  pick(e.dataTransfer.files[0])
}
async function recognize(){
  if(!file.value||busy.value)return
  error.value=''
  busy.value=true
  try {
    const form=new FormData()
    form.append('file',file.value)
    const r:Result=await (await checked('recognitions',{method:'POST',body:form,signal})).json()
    result.value=r
    token.value=r.id||''
    if(r.status==='matched')await view(r.candidates[0])
  }catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
async function view(card:Card,confirm=false){
  busy.value=true
  error.value=''
  try{
    const detail=await (await checked('artifacts/'+card.id,{signal})).json()
    if(confirm)await checked('recognitions/'+token.value+'/confirm',post({artifact_id:card.id},signal))
    if(signal.aborted)return
    if(draft.value?.artifactId!==detail.id)draft.value=undefined
    data.value=detail
    t.viewed(detail.id)
  }catch(e){
    if(confirm&&e instanceof ApiError&&e.status===410){
      clearVisit()
      error.value='本次识别已过期，请重新选择照片。'
    }else error.value=(e as Error).message
  }finally{busy.value=false}
}
</script>
<template>
<div class="panel upload" v-if="!data">
  <div class="dialog-title"><h2>识图导览</h2><button class="icon" aria-label="关闭" @click="emit('close')"><X/></button></div>
  <template v-if="initial">
    <div v-if="error" class="empty">{{error}}<button class="btn primary" @click="view(initial)">重试</button></div>
    <div v-else class="empty"><LoaderCircle class="animate-spin"/>正在打开档案</div>
  </template>
  <template v-else>
    <p v-if="!result" class="intro">让一件文物占据画面中央，尽量拍全轮廓，避开展柜反光。</p>
    <p v-if="!gallery.status?.configured.embedding||!gallery.status.images" class="notice">识图需要百炼和本地图片索引。当前不可用，可先浏览馆藏。</p>
    <p class="notice" v-if="draft">待恢复的问题　{{draft.question}} <button class="link" @click="draft=undefined">放弃草稿</button></p>
    <input ref="input" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="e=>{const el=e.target as HTMLInputElement;pick(el.files?.[0]);el.value=''}">
    <button v-if="!result" class="drop" :class="{dragging}" @click="chooseFile" :disabled="busy" @dragover.prevent="dragging=true" @dragleave="dragging=false" @drop.prevent="drop">
      <template v-if="!photo"><ImagePlus :size="42"/><b>选择照片或拖放至此</b><span>JPG、PNG、WebP · 最大 10 MB</span></template>
      <template v-else><img :src="photo" alt="待识别照片"><b v-if="!busy">重新选择</b></template>
    </button>
    <div v-if="examples.length&&!result&&!photo" class="examples">
      <div class="flex items-center justify-between gap-2">
        <strong>试试展厅实拍</strong>
        <span>含相似馆藏与库外物品</span>
      </div>
      <div class="grid grid-cols-4 gap-3 mt-2">
        <div v-for="(item,i) in examples" :key="item.path" class="relative">
          <button :disabled="loadingSample===item.path" :aria-label="'选择实拍样例 '+(i+1)" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.path" :alt="item.description">
            <span v-if="loadingSample===item.path" class="sample-progress"><LoaderCircle class="animate-spin" :size="20"/></span>
          </button>
          <p class="mt-1">{{item.description}}</p><a class="underline" target="_blank" rel="noreferrer" :href="item.license">{{item.credit}} · 许可</a>
          <a class="sample-source" :href="item.url" :aria-label="'实拍样例出处 '+(i+1)" target="_blank" rel="noreferrer"><ExternalLink :size="12"/></a>
        </div>
      </div>
    </div>
    <div v-if="result?.status==='unmatched'" class="empty no-match"><ScanLine :size="42"/><h3>未找到匹配的馆藏</h3><p>本册只收录 {{gallery.cards.length}} 件文物。请靠近主体换个角度再拍，或在图录中查找。</p></div>
    <template v-else-if="result">
      <div class="confirm-head flex items-center gap-4">
        <img :src="photo" alt="本次上传">
        <div><h3>请核对这件文物</h3><p>其他博物馆可能收藏相似或成对的器物，请比对展签上的收藏单位和规格。</p></div>
      </div>
      <button v-for="c in result.candidates" class="candidate w-full" :key="c.id" @click="view(c,result.status==='confirm')" :disabled="busy">
        <img :src="c.cover" alt="">
        <div>
          <h3>{{c.name}}</h3>
          <p>{{c.period}} · {{c.category}}</p>
          <p class="museum">收藏单位　{{c.museum||'未标明'}}</p>
          <p v-if="c.dimensions">规格　{{c.dimensions}}</p>
          <p v-if="c.origin">出土/来源　{{c.origin}}</p>
        </div>
        <span class="flex items-center">确认<ChevronRight :size="18"/></span>
        <p class="notice" v-if="c.warning">{{c.warning}}</p>
      </button>
    </template>
    <button v-if="(photo||loadingSample)&&!result&&!busy" class="link change" @click="clearVisit()">清除照片，重新选择</button>
    <p class="error" role="alert" v-if="error">{{error}}</p>
    <p class="privacy flex gap-2" v-if="!result"><Info :size="15"/>点击识别后，照片将发往阿里云百炼。确认藏品并提问时，照片和相关对话资料会发往 DeepSeek。请勿上传含隐私的照片。</p>
    <div class="flex gap-3">
      <button v-if="!result" class="btn primary flex-1" :disabled="busy" @click="file?recognize():chooseFile()">
        <LoaderCircle class="animate-spin" v-if="busy"/><Camera v-else :size="19"/>{{busy?'正在检索馆藏…':file?'开始识别':'选择照片'}}
      </button>
      <button v-else-if="result.status==='confirm'" class="btn outline flex-1 reject" @click="clearVisit()" :disabled="busy">都不是 / 无法判断</button>
      <button class="btn primary flex-1" v-else @click="clearVisit();chooseFile()" :disabled="busy"><RefreshCw :size="18"/>换张照片</button>
      <button class="btn outline" @click="emit('browse')">浏览馆藏</button>
    </div>
  </template>
</div>
<div class="panel reader" v-else>
  <div class="dialog-title">
    <div class="flex items-center gap-2"><span class="read-tag"><Check v-if="photo" :size="16"/>{{photo?'已选定藏品':'馆藏档案'}}</span><span class="thin">/</span>{{data.name}}</div>
    <div class="flex items-center gap-2">
      <button v-if="photo" class="link" :disabled="sending" @click="clearVisit">换图</button>
      <button class="icon" :class="{saved:gallery.saved.includes(data.id)}" aria-label="收藏当前文物" :aria-pressed="gallery.saved.includes(data.id)" @click="gallery.toggle(data.id)"><Heart :size="20"/></button>
      <button class="icon" @click="emit('close')" aria-label="关闭"><X :size="22"/></button>
    </div>
  </div>
  <div class="reading">
    <div class="facts">
      <Picture :item="data" :photo="photo" :selection="selection" @select="v=>selection=v" @drawing="v=>drawing=v"/>
      <div class="actions flex flex-wrap gap-2 mt-3">
        <button class="small-btn" @click="t.show('graph',data.id)"><Network :size="16"/>探索关联</button>
        <button class="small-btn" @click="t.add(data.id)"><Columns2 :size="16"/>{{s.compare.includes(data.id)?'查看对比 · '+s.compare.length:'加入对比'}}</button>
        <button class="small-btn" @click="t.show('visit')"><Route :size="16"/>本次参观</button>
        <button class="small-btn" v-if="s.plan.stops.some(a=>a.id===data?.id)&&!s.done.includes(data.id)" @click="t.done(data.id)"><Check :size="16"/>已看完</button>
      </div>
      <h2>{{data.name}}</h2>
      <p class="period">{{data.period}}　·　{{data.category}}　·　{{data.museum}}</p>
      <p class="summary">{{data.summary}}</p>
      <dl><dt>规格</dt><dd>{{data.dimensions||'馆方未列明'}}</dd><dt>出土/来源</dt><dd>{{data.origin||'馆方未列明'}}</dd></dl>
      <p class="notice" v-if="data.warning">{{data.warning}}</p>
      <details><summary>馆方原文与出处</summary>
        <blockquote v-for="p in data.passages" :key="p.text">{{p.text}} <a class="underline" :href="p.url" target="_blank" rel="noreferrer">原文</a></blockquote>
      </details>
      <a v-for="s in data.sources" :key="s.url" class="external" :href="s.url" target="_blank" rel="noopener noreferrer">{{s.title}} <ExternalLink :size="14"/></a>
    </div>
    <Dialogue :items="[data]" :photo="photo" :visit-id="token" :selection="selection" :drawing="drawing" :draft="draft" @expired="recoverPhoto" @busy="v=>sending=v"/>
  </div>
</div>
</template>
