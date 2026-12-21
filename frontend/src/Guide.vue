<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref} from 'vue'
import {ArrowUp,Camera,Check,ChevronRight,ExternalLink,Heart,ImagePlus,Info,LoaderCircle,Maximize2,MessagesSquare,RefreshCw,ScanLine,Sparkles,X} from 'lucide-vue-next'
import {ApiError,ask,checked,post,useGallery,type Card,type Result,type Answer,type Detail,type Part} from './store'
const props=defineProps<{initial?:Card}>()
const emit=defineEmits(['close','browse'])
const gallery=useGallery()
type Example={name:string,path:string,url:string,license:string}
const examples=ref<Example[]>([])
const loadingSample=ref('')
let sampleRequest:AbortController|undefined
const input=ref<HTMLInputElement>(), photo=ref(''), file=ref<File>(), busy=ref(false), error=ref(''), dragging=ref(false)
const data=ref<Detail>(), result=ref<Result>(), token=ref(''), angle=ref(0), large=ref(false), question=ref(''), answers=ref<Answer[]>([])
const transcript=ref<HTMLElement>(), sending=ref(false), expiredQuestion=ref('')
const controller=new AbortController(), signal=controller.signal
const part=ref<Part|null>(null), locating=ref(false)
const chat=ref<HTMLElement>(), facts=ref<HTMLElement>()
const originalSize=ref({width:1,height:1})
const current=computed(()=>part.value?.image||data.value?.images[angle.value])
const original=computed(()=>part.value?'/'+part.value.image.original:'')
const crop=computed(()=>part.value?.image.crop)
const usesChat=computed(()=>gallery.status?.configured.chat)
const usesSearch=computed(()=>gallery.status?.configured.embedding&&gallery.status.passages)
const cloudPhoto=computed(()=>gallery.status?.configured.embedding&&gallery.status.images)
const engineLabel=computed(()=>result.value?.engine==='qwen'?'百炼 Qwen 识图':'本机识图')
const matchedPart=computed(()=>result.value?.candidates.find(c=>c.id===data.value?.id)?.part)
const prompts=computed(()=>{
  return part.value?['这处细节有什么特点？','这件文物用了什么工艺？','它有什么用途？']
    :['它有什么特别之处？','它有多大？','讲讲它的来历']
})
function selectPart(p:Part|null,n=0){
  part.value=p
  angle.value=n
  locating.value=false
  large.value=false
}
function readSize(event:Event){
  const img=event.target as HTMLImageElement
  originalSize.value={width:img.naturalWidth,height:img.naturalHeight}
}
function closePreview(e:KeyboardEvent){
  if(e.key==='Escape'&&large.value){e.preventDefault();large.value=false}
}
function cancelSample(){
  sampleRequest?.abort()
  sampleRequest=undefined
  loadingSample.value=''
}
function clearVisit(){
  cancelSample()
  if(token.value) void checked('visits/'+token.value,{method:'DELETE',keepalive:true}).catch(()=>{})
  token.value=''
  result.value=undefined
  data.value=undefined
  error.value=''
  selectPart(null)
  question.value=''
  expiredQuestion.value=''
  answers.value=[]
  if(photo.value) URL.revokeObjectURL(photo.value)
  file.value=undefined
  photo.value=''
}
onUnmounted(()=>{window.removeEventListener('keydown',closePreview);controller.abort(); clearVisit()})
onMounted(async()=>{
  window.addEventListener('keydown',closePreview)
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
    data.value=detail
    selectPart(detail.parts.find(p=>p.id===matchedPart.value?.id)??null)
  }catch(e){
    if(confirm&&e instanceof ApiError&&e.status===410){
      clearVisit()
      error.value='本次识别已过期，请重新选择照片。'
    }else error.value=(e as Error).message
  }finally{busy.value=false}
}
function bottom(){
  nextTick(()=>{if(transcript.value)transcript.value.scrollTop=transcript.value.scrollHeight})
}
async function send(value:string,context=part.value){
  const q=value.trim(), a=data.value
  if(!a||!q||sending.value||expiredQuestion.value)return
  // 实拍导览必须沿用识别时创建的会话，不能静默切换到无照片的档案问答。
  if(photo.value&&!token.value){expiredQuestion.value=q;return}
  sending.value=true;question.value=''
  answers.value.push({question:q,part:context,text:'',sources:[],passages:[],error:''})
  const answer=answers.value[answers.value.length-1]
  bottom()
  try{
    const selection={artifact_id:a.id,part_id:context?.id??null}
    if(!token.value)token.value=(await (await checked('visits',post(selection,signal))).json()).id
    await ask({...selection,id:token.value,question:q},answer,signal,bottom)
  }catch(e){
    if(e instanceof ApiError&&e.status===410){
      token.value=''
      expiredQuestion.value=q
    }else answer.error=(e as Error).message
  }
  finally{sending.value=false;bottom()}
}
function restartChat(){
  if(photo.value||sending.value||!expiredQuestion.value)return
  const retry=expiredQuestion.value
  const context=answers.value[answers.value.length-1].part
  answers.value=[]
  expiredQuestion.value=''
  void send(retry,context)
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
        <div v-for="(item,i) in examples" :key="item.path" class="relative">
          <button :disabled="loadingSample===item.path" :aria-label="'选择图录样例 '+(i+1)+' '+item.name" :title="item.name" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.path" alt="">{{item.name.endsWith(' · 整体')?'整体':'局部'}}
            <span v-if="loadingSample===item.path" class="sample-progress"><LoaderCircle class="animate-spin" :size="20"/></span>
          </button>
          <a class="sample-source" :href="item.url" :aria-label="'图录样例出处 '+(i+1)" target="_blank" rel="noreferrer"><ExternalLink :size="12"/></a>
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
      <button class="link jump" @click="chat?.scrollIntoView({block:'end'})"><MessagesSquare :size="15"/>追问</button>
      <button v-if="photo" class="link" :disabled="sending" @click="clearVisit">换图</button>
      <button class="icon" :class="{saved:gallery.saved.includes(data.id)}" aria-label="收藏当前文物" :aria-pressed="gallery.saved.includes(data.id)" @click="gallery.toggle(data.id)"><Heart :size="20"/></button>
      <button class="icon" @click="emit('close')" aria-label="关闭"><X :size="22"/></button>
    </div>
  </div>
  <div class="reading">
    <div class="facts" ref="facts">
      <p v-if="result" class="engine" role="status"><b>{{engineLabel}}</b><span v-if="result.notice">{{result.notice}}</span></p>
      <button class="viewer relative" @click="large=true" aria-label="放大文物图片">
        <img :src="locating?original:current?.url" :alt="locating?'部位在原图中的位置':part?.name||data.name" @load="readSize">
        <svg class="locator" v-if="locating&&crop" :viewBox="'0 0 '+originalSize.width+' '+originalSize.height" aria-hidden="true">
          <rect :x="crop[0]" :y="crop[1]" :width="crop[2]-crop[0]" :height="crop[3]-crop[1]" vector-effect="non-scaling-stroke"/>
        </svg>
        <Maximize2 class="enlarge" :size="18"/>
      </button>
      <div class="image-links flex justify-between items-center gap-2">
        <a class="caption" :href="current?.source" target="_blank" rel="noopener noreferrer">{{part?crop?'同件原图裁剪':'独立实物特写':current?.caption}} · 查看原图 <ExternalLink :size="12"/></a>
        <button v-if="crop" class="link" :aria-pressed="locating" @click="locating=!locating"><ScanLine :size="15"/>{{locating?'返回局部':'在原图中定位'}}</button>
      </div>
      <p v-if="locating&&crop" class="crop-info">原图上的裁剪范围（像素）　左上 ({{crop[0]}}, {{crop[1]}})　右下 ({{crop[2]}}, {{crop[3]}})</p>
      <div class="angles" aria-label="整体与部位">
        <button v-for="(im,n) in data.images" :key="im.url" :aria-pressed="!part&&angle===n" @click="selectPart(null,n)"><img :src="im.url" alt=""><span>{{n?im.caption:'整体'}}</span></button>
        <button v-for="p in data.parts" :key="p.id" :data-part="p.id" :aria-pressed="part?.id===p.id" @click="selectPart(p)">
          <img :src="p.image.url" alt=""><span>{{p.name}}</span>
        </button>
      </div>
      <div class="part-detail" v-if="part" aria-live="polite">
        <h2>{{part.name}}</h2>
        <div class="tags"><span v-for="tag in part.tags" :key="tag">{{tag}}</span></div>
        <p class="summary">{{part.text}}</p>
        <a class="external" :href="part.url" target="_blank" rel="noopener noreferrer">部位资料出处 <ExternalLink :size="14"/></a>
        <button class="link jump" @click="chat?.scrollIntoView({block:'end'})"><MessagesSquare :size="15"/>追问这处细节</button>
      </div>
      <h2>{{data.name}}</h2>
      <p class="period">{{data.period}}　·　{{data.category}}</p>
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
        <blockquote v-for="p in data.passages" :key="p.text">{{p.text}}</blockquote>
      </details>
      <a v-for="s in data.sources" :key="s.url" class="external" :href="s.url" target="_blank" rel="noopener noreferrer">{{s.title}} <ExternalLink :size="14"/></a>
    </div>
    <section class="conversation" ref="chat">
      <div class="talk-title flex items-center gap-2">
        <Sparkles :size="19"/>{{usesChat?'智能讲解员':'馆藏问答'}}
        <button class="link jump" @click="facts?.scrollIntoView({block:'start'})">返回档案 <ArrowUp :size="14"/></button>
      </div>
      <div class="transcript" ref="transcript" aria-live="polite">
        <div class="photo-context flex gap-3 items-center" v-if="photo&&!expiredQuestion">
          <img :src="photo" alt="本次导览照片">
          <span>本次匹配 · {{data.name}}<template v-if="matchedPart"> · {{matchedPart.name}}</template></span>
        </div>
        <div class="bubble" v-if="!answers.length">想了解{{part?'「'+part.name+'」':data.name}}的哪些细节？可以从这些问题开始。</div>
        <div class="prompts" v-if="!answers.length&&!expiredQuestion"><button v-for="p in prompts" :key="p" @click="send(p)">{{p}} <ArrowUp :size="14"/></button></div>
        <div class="turn" v-for="(a,n) in answers" :key="n">
          <div class="query"><small v-if="a.part">{{a.part.name}}</small>{{a.question}}</div>
          <div v-if="a.text" class="bubble">{{a.text}}</div>
          <div v-if="!a.text&&!a.error&&!expiredQuestion" class="working"><LoaderCircle class="animate-spin" :size="16"/>正在查阅馆藏资料…</div>
          <div v-if="a.error" class="error">{{a.error}} <button v-if="!sending&&!expiredQuestion" class="link" @click="send(a.question,a.part)">重试</button></div>
          <div v-if="a.sources.length" class="references">
            <details><summary>查阅依据 · {{a.passages.length}} 段</summary><blockquote v-for="p in a.passages" :key="p.text">{{p.text}}</blockquote></details>
            <a class="external" v-for="s in a.sources" :href="s.url" :key="s.url" target="_blank" rel="noopener noreferrer">{{s.title}} <ExternalLink :size="13"/></a>
          </div>
        </div>
      </div>
      <div v-if="expiredQuestion" class="expired">
        <p role="alert">导览会话已过期。{{photo?'原照片已失效，请重新选择照片并识别。':'新会话不会继承历史对话，将只重发最后一个问题。'}}</p>
        <button v-if="photo" class="btn primary" @click="clearVisit"><ImagePlus :size="18"/>重新选择照片</button>
        <button v-else class="btn primary" @click="restartChat"><RefreshCw :size="18"/>新建会话并重试</button>
      </div>
      <form v-else @submit.prevent="send(question)">
        <div class="talk-focus">正在询问 · {{part?.name||data.name}}</div>
        <div class="composer flex items-center gap-3">
          <MessagesSquare :size="19"/><input maxlength="500" :placeholder="part?'关于这处细节，问点什么…':'关于这件文物，问点什么…'" v-model="question" aria-label="向讲解员提问" class="flex-1 min-w-0">
          <button :disabled="sending||!question.trim()" aria-label="发送"><ArrowUp :size="20"/></button>
        </div>
        <p v-if="usesChat">AI 讲解仅供参考 · 提问将使用 {{usesSearch?'百炼与 ':''}}DeepSeek 云服务</p>
        <p v-else>本机检索 · 回答来自本件文物的档案和部位讲解</p>
      </form>
    </section>
  </div>
  <button class="lightbox" v-if="large" @click="large=false" aria-label="关闭放大图片"><X/>
    <img :src="locating?original:current?.url" :alt="part?.name||data.name">
    <svg class="locator" v-if="locating&&crop" :viewBox="'0 0 '+originalSize.width+' '+originalSize.height" aria-hidden="true">
      <rect :x="crop[0]" :y="crop[1]" :width="crop[2]-crop[0]" :height="crop[3]-crop[1]" vector-effect="non-scaling-stroke"/>
    </svg>
  </button>
</div>
</template>
