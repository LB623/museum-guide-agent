<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref} from 'vue'
import {ArrowUp,Camera,Check,ChevronRight,ExternalLink,Heart,ImagePlus,Info,LoaderCircle,Maximize2,MessagesSquare,RefreshCw,ScanLine,Sparkles,X} from 'lucide-vue-next'
import {ApiError,ask,checked,post,useGallery,type Card,type Result,type Answer,type Detail} from './store'
const props=defineProps<{initial?:Card}>()
const emit=defineEmits(['close','browse'])
const gallery=useGallery()
type Example={path:string,url:string,license:string}
const examples=ref<Example[]>([])
const loadingSample=ref('')
let sampleRequest:AbortController|undefined
const input=ref<HTMLInputElement>(), photo=ref(''), file=ref<File>(), busy=ref(false), error=ref(''), dragging=ref(false)
const data=ref<Detail>(), result=ref<Result>(), token=ref(''), angle=ref(0), large=ref(false), question=ref(''), answers=ref<Answer[]>([])
const transcript=ref<HTMLElement>(), sending=ref(false), expiredQuestion=ref('')
const controller=new AbortController(), signal=controller.signal
const current=computed(()=>data.value?.images[angle.value])
const usesSearch=computed(()=>gallery.status?.configured.embedding&&gallery.status.passages&&(data.value?.passages.length??0)>3)
const prompts=computed(()=>{
  const item=data.value!
  const special:Record<string,string>={
    'lotus-hu':'壶顶是什么鸟？','owl-zun':'它为什么有三条腿？','ru-vase':'瓶腹刻了什么纹饰？',
    'jiahu-flute':'这支骨笛有多长？','cloud-jin':'“禁”是什么意思？','lotus-cup':'这只杯子怎么喝水？',
    'painted-horse':'马为什么回头？'
  }
  return [special[item.id]||'它有什么特别之处？',photo.value?'照片里有哪些细节？':'它有多大？','讲讲它的来历']
})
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
  angle.value=0
  question.value=''
  expiredQuestion.value=''
  answers.value=[]
  if(photo.value) URL.revokeObjectURL(photo.value)
  file.value=undefined
  photo.value=''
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
    data.value=detail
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
async function send(value:string){
  const q=value.trim(), a=data.value
  if(!a||!q||sending.value||expiredQuestion.value)return
  // 实拍导览必须沿用识别时创建的会话，不能静默切换到无照片的档案问答。
  if(photo.value&&!token.value){expiredQuestion.value=q;return}
  sending.value=true;question.value=''
  answers.value.push({question:q,text:'',sources:[],passages:[],error:''})
  const answer=answers.value[answers.value.length-1]
  bottom()
  try{
    if(!token.value)token.value=(await (await checked('visits',post({artifact_id:a.id},signal))).json()).id
    await ask({id:token.value,artifact_id:a.id,question:q},answer,signal,bottom)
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
  answers.value=[]
  expiredQuestion.value=''
  void send(retry)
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
    <input ref="input" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="e=>{const el=e.target as HTMLInputElement;pick(el.files?.[0]);el.value=''}">
    <button v-if="!result" class="drop" :class="{dragging}" @click="chooseFile" :disabled="busy" @dragover.prevent="dragging=true" @dragleave="dragging=false" @drop.prevent="drop">
      <template v-if="!photo"><ImagePlus :size="42"/><b>选择照片或拖放至此</b><span>JPG、PNG、WebP · 最大 10 MB</span></template>
      <template v-else><img :src="photo" alt="待识别照片"><b v-if="!busy">重新选择</b></template>
    </button>
    <div v-if="examples.length&&!result&&!photo" class="examples">
      <div class="flex items-center justify-between gap-2">
        <strong>试试展厅实拍</strong>
        <a :href="examples[0].license" rel="noreferrer" target="_blank">Windmemories · CC BY-SA 4.0</a>
      </div>
      <div class="grid grid-cols-4 gap-3 mt-2">
        <div v-for="(item,i) in examples" :key="item.path" class="relative">
          <button :disabled="loadingSample===item.path" :aria-label="'选择实拍样例 '+(i+1)" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.path" alt="">
            <span v-if="loadingSample===item.path" class="sample-progress"><LoaderCircle class="animate-spin" :size="20"/></span>
          </button>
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
      <button class="viewer relative" @click="large=true" aria-label="放大文物图片">
        <img :src="current?.url" :alt="data.name"><Maximize2 :size="18"/>
      </button>
      <div class="angles flex items-center gap-2" v-if="data.images.length>1">
        <button v-for="(im,n) in data.images" :key="im.url" :aria-label="im.caption" :class="{picked:n===angle}" @click="angle=n"><img :src="im.url" :alt="im.caption"></button>
      </div>
      <a class="caption" :href="current?.source" target="_blank" rel="noopener noreferrer">{{current?.caption}} <ExternalLink :size="12"/></a>
      <h2>{{data.name}}</h2>
      <p class="period">{{data.period}}　·　{{data.category}}</p>
      <p class="summary">{{data.summary}}</p>
      <dl><dt>规格</dt><dd>{{data.dimensions||'馆方未列明'}}</dd><dt>出土/来源</dt><dd>{{data.origin||'馆方未列明'}}</dd></dl>
      <p class="notice" v-if="data.warning">{{data.warning}}</p>
      <details><summary>馆方原文与出处</summary>
        <blockquote v-for="p in data.passages" :key="p.text">{{p.text}}</blockquote>
      </details>
      <a v-for="s in data.sources" :key="s.url" class="external" :href="s.url" target="_blank" rel="noopener noreferrer">{{s.title}} <ExternalLink :size="14"/></a>
    </div>
    <section class="conversation">
      <div class="talk-title flex items-center gap-2"><Sparkles :size="19"/>智能讲解员</div>
      <div class="transcript" ref="transcript" aria-live="polite">
        <div class="photo-context flex gap-3 items-center" v-if="photo&&!expiredQuestion"><img :src="photo" alt="本次导览照片">本次讲解将结合你的照片</div>
        <div class="bubble">想了解{{data.name}}的哪些细节？可以从这些问题开始。</div>
        <div class="prompts" v-if="!answers.length&&!expiredQuestion"><button v-for="p in prompts" :key="p" @click="send(p)">{{p}} <ArrowUp :size="14"/></button></div>
        <div class="turn" v-for="(a,n) in answers" :key="n">
          <div class="query">{{a.question}}</div>
          <div v-if="a.text" class="bubble">{{a.text}}</div>
          <div v-if="!a.text&&!a.error&&!expiredQuestion" class="working"><LoaderCircle class="animate-spin" :size="16"/>正在查阅馆藏资料…</div>
          <div v-if="a.error" class="error">{{a.error}} <button v-if="!sending&&!expiredQuestion" class="link" @click="send(a.question)">重试</button></div>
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
        <div class="composer flex items-center gap-3">
          <MessagesSquare :size="19"/><input maxlength="500" placeholder="关于这件文物，问点什么…" v-model="question" aria-label="向讲解员提问" class="flex-1 min-w-0">
          <button :disabled="sending||!question.trim()" aria-label="发送"><ArrowUp :size="20"/></button>
        </div>
        <p>AI 讲解仅供参考 · 提问将使用 {{usesSearch?'百炼与 ':''}}DeepSeek 云服务</p>
      </form>
    </section>
  </div>
  <button class="lightbox" v-if="large" @click="large=false" aria-label="关闭放大图片"><X/><img :src="current?.url" :alt="data.name"></button>
</div>
</template>
