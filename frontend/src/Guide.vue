<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {Badge} from '@/components/ui/badge'
import {Spinner} from '@/components/ui/spinner'
import {computed, onMounted, onUnmounted, ref, shallowRef} from 'vue'
import {MessagesSquare,Camera,Check,ChevronRight,ExternalLink,Heart,ImagePlus,Info,RefreshCw,ScanLine,Network,Columns2,Route,X} from '@lucide/vue'
import {ApiError,checked,post,useGallery,type Card,type Candidate,type Result,type Selection,type Detail,type Part} from './store'
import Picture from './Picture.vue'
import Dialogue, {type PhotoDraft} from './Dialogue.vue'
import {useVisit} from './visit'
const t=useVisit(),s=t.state
const selection=ref<Selection>(),drawing=ref(false),sending=ref(false)
const draft=shallowRef<PhotoDraft>()
const photoExpired=ref(false)
const props=defineProps<{initial?:Card}>()
const emit=defineEmits(['close','browse'])
const gallery=useGallery()
type Example={name:string,path:string,preview:string,url:string,license:string,description:string,credit:string}
const examples=ref<Example[]>([])
const loadingSample=ref('')
let sampleRequest:AbortController|undefined
const input=ref<HTMLInputElement>(), photo=ref(''), file=ref<File>(), busy=ref(false), error=ref(''), dragging=ref(false)
const data=ref<Detail>(), result=ref<Result>(), token=ref('')
const controller=new AbortController(), signal=controller.signal
const part=ref<Part|null>(null)
const chat=ref<InstanceType<typeof Dialogue>>(),facts=ref<HTMLElement>()
function jump(target:HTMLElement|undefined,block:ScrollLogicalPosition){
  target?.focus({preventScroll:true})
  target?.scrollIntoView({block,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
}
function jumpToChat(){jump(chat.value?.$el,'end')}
const usesChat=computed(()=>gallery.status?.configured.chat)
const localOnly=ref(false),online=ref(false),visitor=ref(false),sharePhoto=ref(false)
const cloudPhoto=computed(()=>!localOnly.value&&!!gallery.status?.configured.embedding)
function chooseSource(isVisitor:boolean){
  visitor.value=isVisitor
  sharePhoto.value=false
}
const engineLabel=computed(()=>(result.value?.engine==='qwen'?'百炼 Qwen 识图':'本机识图')+
  (result.value?.adjudicated?' · 已尝试 Qwen3-VL-Plus 比对':''))
const match=computed(()=>result.value?.status==='matched'?result.value.candidates[0]:undefined)
const opening=computed(()=>props.initial??match.value)
function cancelSample(){
  sampleRequest?.abort()
  sampleRequest=undefined
  loadingSample.value=''
}
function releaseSession(){
  if(token.value) void checked('visits/'+token.value,{method:'DELETE',keepalive:true}).catch(()=>{})
  token.value=''
  result.value=undefined
}
function clearVisit(){
  cancelSample()
  if(data.value)draft.value=undefined
  releaseSession()
  data.value=undefined
  error.value=''
  part.value=null
  selection.value=undefined
  drawing.value=sending.value=false
  if(photo.value) URL.revokeObjectURL(photo.value)
  file.value=undefined
  photo.value=''
  chooseSource(false)
}
function recoverPhoto(pending:PhotoDraft){
  clearVisit()
  draft.value=pending
  photoExpired.value=true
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
const unreadable='无法读取照片。请先将图片保存到本机，再点“选择照片”。'
async function pick(f?:File){
  if(!f||busy.value) return
  clearVisit()
  if(!f.size){error.value=unreadable;return}
  if(f.size>10485760 || !['image/png','image/jpeg','image/webp'].includes(f.type)){
    error.value='请选择一张 10 MB 以内的 JPG、PNG 或 WebP 图片。'
    return
  }
  busy.value=true
  let url=''
  try{
    // Drag sources may remove their temporary file as soon as the drop ends.
    // Read it once, then preview and upload the same in-memory bytes.
    const bytes=await f.arrayBuffer()
    if(signal.aborted)return
    if(bytes.byteLength!==f.size){error.value=unreadable;return}
    const snapshot=new File([bytes],f.name,{type:f.type})
    url=URL.createObjectURL(snapshot)
    const preview=new Image()
    preview.src=url
    await preview.decode()
    if(signal.aborted)return
    file.value=snapshot
    photo.value=url
  }catch{
    error.value=url?'无法预览这张照片。请检查图片是否完整，或换一张 JPG、PNG 或 WebP 图片。':unreadable
  }finally{
    if(url&&photo.value!==url)URL.revokeObjectURL(url)
    busy.value=false
  }
}
function drop(e:DragEvent){
  dragging.value=false
  if(busy.value)return
  const files=e.dataTransfer?.files
  if(files?.length!==1){
    clearVisit()
    error.value=files?.length?'每次只能识别一张照片。':unreadable
    return
  }
  void pick(files[0])
}
async function recognize(){
  if(!file.value||busy.value)return
  error.value=''
  busy.value=true
  try {
    // Another tab can enable cloud comparison or finish the vector index.
    const allowed=cloudPhoto.value, indexed=gallery.status?.images
    await gallery.refreshStatus(signal)
    if(cloudPhoto.value&&(!allowed||(!indexed&&gallery.status?.images))){
      error.value='Qwen 识图方式已改变。照片尚未发送，请查看下方提示后再次提交。'
      return
    }
    const form=new FormData()
    form.append('file',file.value)
    form.append('allow_cloud',String(allowed&&cloudPhoto.value))
    const r:Result=await (await checked('recognitions',{method:'POST',body:form,signal})).json()
    result.value=r
    token.value=r.id||''
    if(r.status==='matched')await view(r.candidates[0])
  }catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
async function confirmChoice(card:Candidate,focus:Part|null){
  const pending=result.value
  if(busy.value||pending?.status!=='confirm')return
  busy.value=true
  error.value=''
  try{
    await checked('recognitions/'+pending.id+'/confirm',post({artifact_id:card.id,part_id:focus?.id??null},signal))
    if(signal.aborted)return
    result.value={...pending,status:'matched',notice:'已由你确认。',candidates:[{...card,part:focus}]}
    await view(card)
  }catch(e){
    if(e instanceof ApiError&&e.status===410){
      clearVisit()
      error.value='本次确认已过期，照片已释放。请选择照片后重新识别。'
    }else if(e instanceof ApiError&&e.status===409){
      releaseSession()
      error.value='本次确认已失效，请用这张照片重新识别。'
    }else error.value=(e as Error).message
  }finally{busy.value=false}
}
async function view(card:Card){
  busy.value=true
  error.value=''
  try{
    const detail:Detail=await (await checked('artifacts/'+card.id,{signal})).json()
    if(signal.aborted)return
    if(draft.value?.artifactId!==detail.id)draft.value=undefined
    online.value=!localOnly.value&&!!usesChat.value
    data.value=detail
    part.value=detail.parts.find(p=>p.id===match.value?.part?.id)??null
    t.viewed(detail.id)
  }catch(e){error.value=(e as Error).message}finally{busy.value=false}
}
</script>
<template>
<div class="panel upload" :class="{'opening-archive':opening}" v-if="!data">
  <div class="dialog-title"><h2>{{opening?'馆藏档案':'识图导览'}}</h2><Button variant="ghost" size="icon" aria-label="关闭" @click="emit('close')"><X/></Button></div>
  <template v-if="opening">
    <div v-if="error" class="empty">{{error}}<Button @click="view(opening)">重试</Button></div>
    <div v-else class="empty" role="status"><Spinner/>正在打开档案</div>
  </template>
  <template v-else-if="photoExpired&&draft">
    <p class="notice" role="alert">照片已过期。请重新识别同一件文物，继续上次的问题。</p>
    <p class="intro">待恢复的问题　{{draft.question}}</p>
    <Button @click="photoExpired=false"><ImagePlus :size="18"/>重新选择照片</Button>
  </template>
  <template v-else>
    <p v-if="!result" class="intro">拍摄全貌或局部，保留清晰的轮廓与纹样。</p>
    <p class="notice" v-if="draft">待恢复的问题　{{draft.question}} <Button variant="link" @click="draft=undefined">放弃草稿</Button></p>
    <input ref="input" type="file" accept="image/jpeg,image/png,image/webp" hidden @change="e=>{const el=e.target as HTMLInputElement;pick(el.files?.[0]);el.value=''}">
    <Button variant="plain" v-if="!result" class="drop" :class="{dragging}" @click="chooseFile" :disabled="busy" @dragover.prevent="dragging=true" @dragleave="dragging=false" @drop.prevent="drop">
      <template v-if="!photo">
        <ImagePlus :size="36"/><b>{{dragging?'松开即可预览':'选择照片或拖放至此'}}</b>
        <span>JPG、PNG、WebP · 最大 10 MB</span>
      </template>
      <template v-else><img :src="photo" alt="待识别照片"><b v-if="!busy">重新选择</b></template>
    </Button>
    <section v-if="result?.status==='confirm'" class="confirm-list" aria-label="核对相似藏品">
      <div class="confirm-head">
        <img :src="photo" alt="本次上传的照片">
        <div><h3>请确认文物</h3><p role="status">{{result.notice}}</p></div>
      </div>
      <article v-for="c in result.candidates" :key="c.id" class="candidate" :aria-label="c.name">
        <div class="candidate-info">
          <img :src="c.part?.image.url||c.cover" :alt="(c.part?.name||c.name)+'参考图'">
          <div><h4>{{c.name}}</h4><p>{{c.museum}} · {{c.dynasty}}</p><p>{{c.dimensions}}</p>
            <strong v-if="c.part">可能的部位 · {{c.part.name}}</strong>
          </div>
        </div>
        <p v-if="c.warning" class="candidate-note">{{c.warning}}</p>
        <div class="flex gap-2 mt-3 flex-wrap">
          <Button v-if="c.part" class="flex-1" :disabled="busy" @click="confirmChoice(c,c.part)">确认部位</Button>
          <Button class="flex-1" :variant="c.part?'outline':'default'" :disabled="busy" @click="confirmChoice(c,null)">{{c.part?'只看整件':'确认文物'}}</Button>
        </div>
      </article>
    </section>
    <div v-else-if="result" class="empty no-match" role="status">
      <ScanLine :size="42"/>
      <h3>暂时无法确定藏品，请补拍</h3>
      <p>{{result.notice||'请避开反光，拍下文物全貌，或让局部照片包含更多轮廓和独特纹样。'}}</p>
      <p class="engine"><b>{{engineLabel}}</b></p>
    </div>
    <Button variant="link" v-if="(photo||loadingSample)&&!result&&!busy" class="change" @click="clearVisit()">{{photo?'清除照片':'取消加载'}}</Button>
    <p class="error" role="alert" v-if="error">{{error}}</p>
    <label v-if="!result&&(usesChat||gallery.status?.configured.embedding)" class="flex items-center gap-2 my-2 min-h-11">
      <input type="checkbox" v-model="localOnly" :disabled="busy">本次仅本机
    </label>
    <p class="privacy flex gap-2" v-if="!result" id="photo-use" aria-live="polite">
      <Info :size="16"/><span>
        <strong v-if="cloudPhoto">
          <template v-if="gallery.status?.images">提交识别即同意将处理后的照片（含样例）发送至百炼 Qwen 计算图像向量。遇到相似藏品时，Qwen3-VL-Plus 还会将照片与馆藏图比对。</template>
          <template v-else>先在本机检索。提交识别即同意在难以区分藏品时，将处理后的照片（含样例）和馆藏图发送至百炼 Qwen3-VL-Plus 比对。向量库就绪后还会上传照片计算向量。</template>
          云端调用可能产生费用。
        </strong>
        <strong v-else>照片在本机识别。</strong>
        {{usesChat&&!localOnly?'在线提问将使用 DeepSeek，实拍图需另行勾选。':''}}请勿上传含隐私的照片。
      </span>
    </p>
    <div class="upload-actions flex gap-3">
      <Button v-if="!result" class="flex-1" :disabled="busy" aria-describedby="photo-use" @click="file?recognize():chooseFile()">
        <Spinner v-if="busy"/><Camera v-else :size="19"/>{{busy?(file?'正在检索馆藏…':'正在读取照片…'):file?'开始识别':'选择照片'}}
      </Button>
      <Button variant="outline" class="flex-1" v-else-if="result.status==='confirm'" @click="clearVisit()" :disabled="busy">都不是 / 无法判断</Button>
      <Button class="flex-1" v-else @click="clearVisit();chooseFile()" :disabled="busy"><RefreshCw :size="18"/>换张照片</Button>
      <Button variant="secondary" @click="emit('browse')">浏览馆藏</Button>
    </div>
    <div v-if="examples.length&&!result&&!photo" class="examples">
      <div class="flex items-center justify-between gap-2">
        <strong>图录样例</strong>
        <span>中国国家博物馆</span>
      </div>
      <div class="grid grid-cols-4 gap-3 mt-2">
        <div v-for="(item,i) in examples.slice(0,4)" :key="item.path" class="relative">
          <Button variant="plain" :disabled="loadingSample===item.path" :aria-label="'选择图录样例 '+(i+1)+' '+item.name" :title="item.name" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.preview" alt="">{{item.name.endsWith(' · 整体')?'整体':'局部'}}
            <span v-if="loadingSample===item.path" class="sample-progress"><Spinner :size="20"/></span>
          </Button>
          <a class="sample-source" :href="item.url" :aria-label="'图录样例出处 '+(i+1)" target="_blank" rel="noreferrer"><ExternalLink :size="12"/></a>
        </div>
      </div>
      <div v-if="examples.length>4" class="flex items-center justify-between gap-2 mt-5">
        <strong>展厅实拍</strong>
        <span>含相似馆藏与库外物品</span>
      </div>
      <div class="grid grid-cols-4 gap-3 mt-2">
        <div v-for="(item,i) in examples.slice(4)" :key="item.path" class="relative">
          <Button variant="plain" :disabled="loadingSample===item.path" :aria-label="'选择实拍样例 '+(i+1)" :aria-busy="loadingSample===item.path" @click="sample(item)">
            <img :src="item.preview" :alt="item.description">
            <span v-if="loadingSample===item.path" class="sample-progress"><Spinner :size="20"/></span>
          </Button>
          <p class="mt-1">{{item.description}}</p><a class="underline" target="_blank" rel="noreferrer" :href="item.license">{{item.credit}} · 许可</a>
          <a class="sample-source" :href="item.url" :aria-label="'实拍样例出处 '+(i+1)" target="_blank" rel="noreferrer"><ExternalLink :size="12"/></a>
        </div>
      </div>
    </div>
  </template>
</div>
<div class="panel reader" v-else>
  <div class="dialog-title">
    <div class="breadcrumb flex items-center gap-2 min-w-0"><span class="read-tag"><Check v-if="photo" :size="16"/>{{photo?match?.part?'局部匹配':'已匹配藏品':'馆藏档案'}}</span><ChevronRight :size="15"/><span class="truncate">{{data.name}}</span></div>
    <div class="reader-tools flex items-center gap-2 shrink-0">
      <Button variant="link" class="jump" @click="jumpToChat"><MessagesSquare :size="15"/>追问</Button>
      <Button variant="link" v-if="photo" :disabled="sending" @click="clearVisit">换图</Button>
      <Button variant="ghost" size="icon" :class="{saved:gallery.saved.includes(data.id)}" aria-label="收藏当前文物" :aria-pressed="gallery.saved.includes(data.id)" @click="gallery.toggle(data.id)"><Heart :size="20"/></Button>
      <Button variant="ghost" size="icon" @click="emit('close')" aria-label="关闭"><X :size="22"/></Button>
    </div>
  </div>
  <div class="reading">
    <div class="facts" ref="facts" tabindex="-1" role="region" :aria-label="data.name+'档案'">
      <p v-if="result" class="engine" role="status"><b>{{engineLabel}}</b><span v-if="result.notice">{{result.notice}}</span></p>
      <label v-if="photo&&online&&visitor" class="flex items-center gap-2 min-h-11">
        <input type="checkbox" v-model="sharePhoto" :disabled="sending">允许 DeepSeek 使用当前实拍图讲解
      </label>
      <Picture :online="online" :share-photo="sharePhoto" @visitor="chooseSource" :item="data" :photo="photo" :part="part" :selection="selection" @select="v=>selection=v" @drawing="v=>drawing=v" @part="v=>part=v"/>
      <div class="part-detail" v-if="part" :key="part.id" aria-live="polite">
        <h2>{{part.name}}</h2>
        <div class="tags"><Badge variant="secondary" v-for="tag in part.tags" :key="tag">{{tag}}</Badge></div>
        <p class="summary">{{part.text}}</p>
        <a class="external" :href="part.url" target="_blank" rel="noopener noreferrer">部位资料出处 <ExternalLink :size="14"/></a>
        <Button variant="link" class="jump" @click="jumpToChat"><MessagesSquare :size="15"/>追问这处细节</Button>
      </div>
      <h2>{{data.name}}</h2>
      <p class="period"><span>{{data.period}}</span><span>{{data.category}}</span><span>{{data.museum}}</span></p>
      <p class="summary">{{data.summary}}</p>
      <div class="actions flex flex-wrap gap-2">
        <Button variant="outline" size="sm" @click="t.show('graph',data.id)"><Network :size="16"/>探索关联</Button>
        <Button variant="outline" size="sm" @click="t.add(data.id)"><Columns2 :size="16"/>{{s.compare.includes(data.id)?'查看对比 · '+s.compare.length:'加入对比'}}</Button>
        <Button variant="outline" size="sm" @click="t.show('visit')"><Route :size="16"/>本次参观</Button>
        <Button variant="outline" size="sm" v-if="s.plan.stops.some(a=>a.id===data?.id)&&!s.done.includes(data.id)" @click="t.done(data.id)"><Check :size="16"/>已看完</Button>
      </div>
      <dl>
        <template v-if="data.aliases.length"><dt>别名</dt><dd>{{data.aliases.join('、')}}</dd></template>
        <dt>材质</dt><dd>{{data.material}}</dd>
        <dt>器型</dt><dd>{{data.form}}</dd>
        <dt>用途</dt><dd>{{data.usage}}</dd>
        <dt>工艺</dt><dd>{{data.craft}}</dd>
        <dt>纹饰</dt><dd>{{data.decoration}}</dd>
        <dt>规格</dt><dd>{{data.dimensions||'馆方未列明'}}
          <a v-for="m in data.measurements" :key="m.url" class="block underline" :href="m.url" target="_blank" rel="noreferrer">{{m.title}} · {{m.label}}{{m.value}}</a>
        </dd>
        <dt>出土/来源</dt><dd>{{data.origin||'馆方未列明'}}</dd>
        <dt>收藏单位</dt><dd>{{data.museum}}</dd>
      </dl>
      <div class="tags"><Badge variant="secondary" v-for="tag in data.tags" :key="tag">{{tag}}</Badge></div>
      <p class="notice" v-if="data.warning">{{data.warning}}</p>
      <details><summary>相关资料与出处</summary>
        <blockquote v-for="p in data.passages" :key="p.text">{{p.text}} <a class="underline" :href="p.url" target="_blank" rel="noreferrer">原文</a></blockquote>
      </details>
      <a v-for="s in data.sources" :key="s.url" class="external" :href="s.url" target="_blank" rel="noopener noreferrer">{{s.title}} <ExternalLink :size="14"/></a>
    </div>
    <Dialogue ref="chat" :local-only="!online" :use-photo="visitor&&sharePhoto" :part="part" @back="jump(facts,'start')" :items="[data]" :photo="photo" :visit-id="token" :selection="selection" :drawing="drawing" :draft="draft" @expired="recoverPhoto" @busy="v=>sending=v"/>
  </div>
</div>
</template>
