<script setup lang="ts">
import {computed, onMounted, onUnmounted, ref, shallowRef} from 'vue'
import {MessagesSquare,Camera,Check,ChevronRight,ExternalLink,Heart,ImagePlus,Info,LoaderCircle,RefreshCw,ScanLine,Network,Columns2,Route,X} from 'lucide-vue-next'
import {ApiError,checked,post,useGallery,type Card,type Result,type Selection,type Detail,type Part} from './store'
import Picture from './Picture.vue'
import Dialogue, {type PhotoDraft} from './Dialogue.vue'
import {useVisit} from './visit'
const t=useVisit(),s=t.state
const selection=ref<Selection>(),drawing=ref(false),sending=ref(false)
const draft=shallowRef<PhotoDraft>()
const props=defineProps<{initial?:Card}>()
const emit=defineEmits(['close','browse'])
const gallery=useGallery()
type Example={name:string,path:string,url:string,license:string,description:string,credit:string}
const examples=ref<Example[]>([])
const loadingSample=ref('')
let sampleRequest:AbortController|undefined
const input=ref<HTMLInputElement>(), photo=ref(''), file=ref<File>(), busy=ref(false), error=ref(''), dragging=ref(false)
const data=ref<Detail>(), result=ref<Result>(), token=ref('')
const controller=new AbortController(), signal=controller.signal
const part=ref<Part|null>(null)
const chat=ref<InstanceType<typeof Dialogue>>(),facts=ref<HTMLElement>()
function jumpToChat(){chat.value?.$el.scrollIntoView({block:'end'})}
const usesChat=computed(()=>gallery.status?.configured.chat)
const cloudPhoto=computed(()=>gallery.status?.configured.embedding&&gallery.status.images)
const engineLabel=computed(()=>result.value?.engine==='qwen'?'百炼 Qwen 识图':'本机识图')
const matchedPart=computed(()=>result.value?.candidates.find(c=>c.id===data.value?.id)?.part)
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
  part.value=null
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
  void gallery.refreshStatus(signal).catch(()=>{/* Check again on submission. */})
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
    // The index may finish in another tab while a photo is being selected.
    const allowed=!!cloudPhoto.value
    await gallery.refreshStatus(signal)
    if(!allowed&&cloudPhoto.value){
      error.value='Qwen 图像索引刚刚就绪。照片尚未发送，请查看下方提示后再次提交。'
      return
    }
    const form=new FormData()
    form.append('file',file.value)
    form.append('allow_cloud',String(allowed&&!!cloudPhoto.value))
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
    const detail:Detail=await (await checked('artifacts/'+card.id,{signal})).json()
    if(confirm)await checked('recognitions/'+token.value+'/confirm',post({artifact_id:card.id},signal))
    if(signal.aborted)return
    if(draft.value?.artifactId!==detail.id)draft.value=undefined
    data.value=detail
    part.value=detail.parts.find(p=>p.id===matchedPart.value?.id)??null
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
    <p v-if="!result" class="intro">拍下文物全貌或一处细节。拍局部时，尽量保留轮廓和独特纹样。</p>
    <p class="notice" v-if="draft">待恢复的问题　{{draft.question}} <button class="link" @click="draft=undefined">放弃草稿</button></p>
    <input ref="input" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="e=>{const el=e.target as HTMLInputElement;pick(el.files?.[0]);el.value=''}">
    <button v-if="!result" class="drop" :class="{dragging}" @click="chooseFile" :disabled="busy" @dragover.prevent="dragging=true" @dragleave="dragging=false" @drop.prevent="drop">
      <template v-if="!photo"><ImagePlus :size="42"/><b>选择照片或拖放至此</b><span>JPG、PNG、WebP · 最大 10 MB</span></template>
      <template v-else><img :src="photo" alt="待识别照片"><b v-if="!busy">重新选择</b></template>
    </button>
    <div v-if="examples.length&&!result&&!photo" class="examples">
      <div class="flex items-center justify-between gap-2">
        <strong>试试图录中的整体和局部</strong>
        <span>中国国家博物馆</span>
      </div>
      <div class="grid grid-cols-4 gap-3 mt-2">
        <div v-for="(item,i) in examples.slice(0,4)" :key="item.path" class="relative">
          <button :disabled="loadingSample===item.path" :aria-label="'选择图录样例 '+(i+1)+' '+item.name" :title="item.name" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.path" alt="">{{item.name.endsWith(' · 整体')?'整体':'局部'}}
            <span v-if="loadingSample===item.path" class="sample-progress"><LoaderCircle class="animate-spin" :size="20"/></span>
          </button>
          <a class="sample-source" :href="item.url" :aria-label="'图录样例出处 '+(i+1)" target="_blank" rel="noreferrer"><ExternalLink :size="12"/></a>
        </div>
      </div>
      <div v-if="examples.length>4" class="flex items-center justify-between gap-2 mt-3">
        <strong>试试展厅实拍</strong>
        <span>含相似馆藏与库外物品</span>
      </div>
      <div class="grid grid-cols-4 gap-3 mt-2">
        <div v-for="(item,i) in examples.slice(4)" :key="item.path" class="relative">
          <button :disabled="loadingSample===item.path" :aria-label="'选择实拍样例 '+(i+1)" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.path" :alt="item.description">
            <span v-if="loadingSample===item.path" class="sample-progress"><LoaderCircle class="animate-spin" :size="20"/></span>
          </button>
          <p class="mt-1">{{item.description}}</p><a class="underline" target="_blank" rel="noreferrer" :href="item.license">{{item.credit}} · 许可</a>
          <a class="sample-source" :href="item.url" :aria-label="'实拍样例出处 '+(i+1)" target="_blank" rel="noreferrer"><ExternalLink :size="12"/></a>
        </div>
      </div>
    </div>
    <p v-if="result" class="engine" role="status"><b>{{engineLabel}}</b><span v-if="result.notice">{{result.notice}}</span></p>
    <div v-if="result?.status==='unmatched'" class="empty no-match"><ScanLine :size="42"/><h3>未找到匹配的馆藏</h3><p>本册收录 {{gallery.cards.length}} 件（套）文物。请试着拍入更多边缘或纹样，避开反光，或在图录中查找。</p></div>
    <template v-else-if="result">
      <div class="confirm-head flex items-center gap-4">
        <img :src="photo" alt="本次上传">
        <div><h3>请核对这件文物</h3><p>其他博物馆可能收藏相似或成对的器物，请比对展签上的收藏单位和规格。</p></div>
      </div>
      <button v-for="c in result.candidates" class="candidate w-full" :key="c.id" @click="view(c,result.status==='confirm')" :disabled="busy">
        <img :src="c.part?.image.url||c.cover" :alt="c.part?.name||c.name">
        <div>
          <h3>{{c.name}}</h3>
          <p class="museum" v-if="c.part">可能的部位 · {{c.part.name}}</p>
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
    <p class="privacy flex gap-2" v-if="!result" id="photo-use" aria-live="polite">
      <Info :size="16"/><span><strong v-if="cloudPhoto">每次识别都会将处理后的照片（含样例）发送至百炼 Qwen 计算图像向量，可能产生费用。</strong><strong v-else>照片在本机识别。</strong>{{usesChat?'提问时，照片和相关对话资料将发往 DeepSeek。':''}}请勿上传含隐私的照片。</span>
    </p>
    <div class="flex gap-3">
      <button v-if="!result" class="btn primary flex-1" :disabled="busy" aria-describedby="photo-use" @click="file?recognize():chooseFile()">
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
    <div class="flex items-center gap-2 min-w-0"><span class="read-tag"><Check v-if="photo" :size="16"/>{{photo?matchedPart?'局部匹配':'已选定藏品':'馆藏档案'}}</span><span class="thin">/</span><span class="truncate">{{data.name}}</span></div>
    <div class="flex items-center gap-2 shrink-0">
      <button class="link jump" @click="jumpToChat"><MessagesSquare :size="15"/>追问</button>
      <button v-if="photo" class="link" :disabled="sending" @click="clearVisit">换图</button>
      <button class="icon" :class="{saved:gallery.saved.includes(data.id)}" aria-label="收藏当前文物" :aria-pressed="gallery.saved.includes(data.id)" @click="gallery.toggle(data.id)"><Heart :size="20"/></button>
      <button class="icon" @click="emit('close')" aria-label="关闭"><X :size="22"/></button>
    </div>
  </div>
  <div class="reading">
    <div class="facts" ref="facts">
      <p v-if="result" class="engine" role="status"><b>{{engineLabel}}</b><span v-if="result.notice">{{result.notice}}</span></p>
      <Picture :item="data" :photo="photo" :part="part" :selection="selection" @select="v=>selection=v" @drawing="v=>drawing=v" @part="v=>part=v"/>
      <div class="part-detail" v-if="part" aria-live="polite">
        <h2>{{part.name}}</h2>
        <div class="tags"><span v-for="tag in part.tags" :key="tag">{{tag}}</span></div>
        <p class="summary">{{part.text}}</p>
        <a class="external" :href="part.url" target="_blank" rel="noopener noreferrer">部位资料出处 <ExternalLink :size="14"/></a>
        <button class="link jump" @click="jumpToChat"><MessagesSquare :size="15"/>追问这处细节</button>
      </div>
      <div class="actions flex flex-wrap gap-2 mt-3">
        <button class="small-btn" @click="t.show('graph',data.id)"><Network :size="16"/>探索关联</button>
        <button class="small-btn" @click="t.add(data.id)"><Columns2 :size="16"/>{{s.compare.includes(data.id)?'查看对比 · '+s.compare.length:'加入对比'}}</button>
        <button class="small-btn" @click="t.show('visit')"><Route :size="16"/>本次参观</button>
        <button class="small-btn" v-if="s.plan.stops.some(a=>a.id===data?.id)&&!s.done.includes(data.id)" @click="t.done(data.id)"><Check :size="16"/>已看完</button>
      </div>
      <h2>{{data.name}}</h2>
      <p class="period">{{data.period}}　·　{{data.category}}　·　{{data.museum}}</p>
      <p class="summary">{{data.summary}}</p>
      <dl>
        <template v-if="data.aliases.length"><dt>别名</dt><dd>{{data.aliases.join('、')}}</dd></template>
        <dt>材质</dt><dd>{{data.material}}</dd>
        <dt>器型</dt><dd>{{data.form}}</dd>
        <dt>用途</dt><dd>{{data.usage}}</dd>
        <dt>工艺</dt><dd>{{data.craft}}</dd>
        <dt>纹饰</dt><dd>{{data.decoration}}</dd>
        <dt>规格</dt><dd>{{data.dimensions||'馆方未列明'}}</dd>
        <dt>出土/来源</dt><dd>{{data.origin||'馆方未列明'}}</dd>
        <dt>收藏单位</dt><dd>{{data.museum}}</dd>
      </dl>
      <div class="tags"><span v-for="tag in data.tags" :key="tag">{{tag}}</span></div>
      <p class="notice" v-if="data.warning">{{data.warning}}</p>
      <details><summary>相关资料与出处</summary>
        <blockquote v-for="p in data.passages" :key="p.text">{{p.text}} <a class="underline" :href="p.url" target="_blank" rel="noreferrer">原文</a></blockquote>
      </details>
      <a v-for="s in data.sources" :key="s.url" class="external" :href="s.url" target="_blank" rel="noopener noreferrer">{{s.title}} <ExternalLink :size="14"/></a>
    </div>
    <Dialogue ref="chat" :part="part" @back="facts?.scrollIntoView({block:'start'})" :items="[data]" :photo="photo" :visit-id="token" :selection="selection" :drawing="drawing" :draft="draft" @expired="recoverPhoto" @busy="v=>sending=v"/>
  </div>
</div>
</template>
