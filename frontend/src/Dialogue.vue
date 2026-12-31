<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {Input} from '@/components/ui/input'
import {NativeSelect} from '@/components/ui/native-select'
import {Spinner} from '@/components/ui/spinner'
import {computed,nextTick,onUnmounted,ref,shallowRef,useId} from 'vue'
import {ArrowUp,ArrowUpRight,Square,AudioLines,Check,ChevronDown,ExternalLink,Focus,MessagesSquare,Sparkles} from '@lucide/vue'
import {checked,post,ask,ApiError,useGallery,type Answer,type Detail,type Part,type Selection} from './store'
import {useVisit,styles,promptFor,titleOf,wantsPreviousComparison,type Style} from './visit'

type Version=Answer & {style:Style,previousPhoto?:boolean}
type Turn={
  question:string,selection?:Selection,part?:Part|null,versions:Version[],active:number,automatic:boolean,
  usePhoto:boolean,serverTurn?:string,pendingStyle?:Style,failed?:string
}
type Attempt={turn:Turn,rewrite:boolean}
// Only the open guide holds this draft. Never carry a visitor image, preview or box across uploads.
export type PhotoDraft={
  artifactId:string,question:string,automatic:boolean,imageId?:string,
  versions:Version[],active:number,nextQuestion:string
}
const props=defineProps<{items:Detail[],localOnly?:boolean,usePhoto?:boolean,photo?:string,visitId?:string,selection?:Selection,part?:Part|null,drawing?:boolean,draft?:PhotoDraft}>()
const emit=defineEmits<{expired:[draft:PhotoDraft],busy:[value:boolean],back:[]}>()
const current=(a:Turn)=>a.versions[a.active]
// An earlier photo's answers remain readable but cannot answer a new crop.
const versionFor=(a:Turn,style:Style)=>a.versions.findIndex(v=>v.style===style&&!v.previousPhoto)
const gallery=useGallery(),visit=useVisit(),s=visit.state
const comparing=props.items.length>1
const item=props.items[0]
const token=ref(props.visitId||'')
const turns=ref<Turn[]>([]),sending=ref(false)
const transcript=ref<HTMLElement>()
const rewriteNotice=ref<HTMLElement[]>([])
const expired=shallowRef<Attempt>(),retryDraft=shallowRef<Turn>()
const recovery=shallowRef(props.draft)
const question=ref(props.draft?.nextQuestion||props.draft?.question||'')
let request:AbortController|undefined
let closed=false
const comparePrompt=ref(false)
const permitted=(turn:Turn)=>!turn.usePhoto||!!props.usePhoto
const prompts=computed(()=>comparing?['总结异同','它们的造型有什么不同？','哪件更高？']:
  props.part?['这处细节有什么特点？','这件文物用了什么工艺？','它有什么用途？']:[
  promptFor(item),props.usePhoto?'照片里有哪些细节？':'它有多大？','讲讲它的来历'])
const blank=computed(()=>props.drawing&&!props.selection)
const restoring=computed(()=>!!recovery.value&&!recovery.value.nextQuestion&&question.value.trim()===recovery.value.question)
const needsBox=computed(()=>!!recovery.value?.imageId&&recovery.value.imageId!==props.selection?.region.image_id)
const canSubmit=computed(()=>!sending.value&&!!question.value.trim()&&!blank.value&&
  !(restoring.value&&needsBox.value))
// Keep the disclosure and every request in this conversation on the same providers.
const online=!props.localOnly&&!!gallery.status?.configured.chat
const withSearch=online&&!comparing&&gallery.status?.configured.embedding&&gallery.status.passages
const chatMode=!online?'local':withSearch?'deepseek_with_search':'deepseek'
const provider=withSearch?'百炼与 DeepSeek':'DeepSeek'
function bottom(force=false){
  const pane=transcript.value
  // Don't pull a visitor back down while they're reading earlier answers.
  if(!pane||(!force&&pane.scrollHeight-pane.clientHeight-pane.scrollTop>52))return
  nextTick(()=>{pane.scrollTop=pane.scrollHeight})
}
function revealRewrite(){
  // Only one turn can be pending. Leave readers who moved away from it in place.
  const pane=transcript.value,notice=rewriteNotice.value[0]
  const row=notice?.parentElement
  if(!pane||!row)return
  const view=pane.getBoundingClientRect(),marker=notice.getBoundingClientRect()
  if(marker.bottom<=view.top||marker.top>=view.bottom)return
  nextTick(()=>{
    // A short replacement can end above the viewport without native scroll anchoring.
    const bubble=row.querySelector('.bubble')
    if(bubble)pane.scrollTop+=Math.min(0,bubble.getBoundingClientRect().top-view.top-14)
  })
}

const choosing=shallowRef<Turn>()
const chooserId=useId()
let styleTrigger:HTMLButtonElement|undefined
async function toggleStyles(turn:Turn,event:MouseEvent){
  styleTrigger=event.currentTarget as HTMLButtonElement
  choosing.value=choosing.value===turn?undefined:turn
  await nextTick()
  document.getElementById(chooserId)?.scrollIntoView({block:'nearest'})
}
function dismissStyles(event:KeyboardEvent){
  if(!choosing.value)return
  event.preventDefault()
  event.stopPropagation()
  choosing.value=undefined
  styleTrigger?.focus()
}
function start(q:string,automatic=false,draft?:PhotoDraft){
  q=q.trim()
  if(!q||expired.value||sending.value||blank.value||(draft&&needsBox.value))return
  turns.value.push({question:q,selection:props.selection,usePhoto:!!props.usePhoto,part:props.part,versions:draft?.versions||[],active:draft?.active||0,automatic})
  const turn=turns.value[turns.value.length-1]
  void send(turn,!!draft?.versions.length)
}
function resumePhoto(){
  const draft=recovery.value
  if(!draft||needsBox.value||blank.value||sending.value)return
  if(restoring.value)question.value=''
  start(draft.question,draft.automatic,draft)
  recovery.value=undefined
}
function submit(){
  if(!canSubmit.value)return
  if(restoring.value)return resumePhoto()
  const text=question.value.trim()
  if(!comparing&&wantsPreviousComparison(text)){
    comparePrompt.value=true
    return
  }
  // The composer always uses the current selection. Only reuse the failed row if nothing changed.
  const failed=retryDraft.value
  retryDraft.value=undefined
  if(failed&&failed.question===text&&failed.part?.id===props.part?.id&&
     failed.selection===props.selection&&failed.usePhoto===!!props.usePhoto){
    question.value=''
    void send(failed)
    return
  }
  question.value=''
  start(text)
}
function retry(turn:Turn){
  if(turn===retryDraft.value){
    question.value=''
    retryDraft.value=undefined
  }
  void send(turn)
}
async function send(turn:Turn,rewrite=false){
  if(expired.value||sending.value||!permitted(turn))return
  const style=s.style
  const cached=rewrite?versionFor(turn,style):-1
  turn.failed=undefined
  if(cached>=0){
    turn.active=cached
    if(choosing.value===turn)styleTrigger?.focus()
    choosing.value=undefined
    return
  }
  choosing.value=undefined
  const q=turn.question
  const version:Version={question:q,text:'',sources:[],passages:[],error:'',style}
  if(rewrite)turn.pendingStyle=style
  else turn.versions[turn.active]=version
  const answer=rewrite?version:current(turn)
  const follow=!rewrite&&turn===turns.value.at(-1)?bottom:undefined
  sending.value=true
  emit('busy',true)
  follow?.(true)
  request=new AbortController()
  const {signal}=request
  const limit=window.setTimeout(()=>request?.abort('timeout'),65000)
  try{
    if(!token.value){
      if(props.photo)throw new ApiError(410,'请重新识别照片。')
      const r=comparing?await checked('comparisons',post({artifact_ids:props.items.map(i=>i.id)},signal)):
        await checked('visits',post({artifact_id:item.id,part_id:turn.part?.id??null},signal))
      token.value=(await r.json()).id
    }
    await ask({id:token.value,chat_mode:chatMode,use_photo:turn.usePhoto,artifact_id:item.id,part_id:turn.part?.id??null,question:q,style,region:turn.selection?.region,
               rewrite_of:rewrite?turn.serverTurn:undefined},answer,signal,follow)
    signal.throwIfAborted()
    turn.serverTurn=answer.turn_id
    if(rewrite){
      turn.versions.push(answer)
      turn.active=turn.versions.length-1
      revealRewrite()
    }
    else if(!turn.automatic)s.questions++
  }catch(e){
    if(closed)return
    const message=signal.aborted?(signal.reason==='timeout'?'本轮讲解超时，请重试。':'已停止回答。'):(e as Error).message
    if(e instanceof ApiError&&e.status===410){
      token.value=''
      if(props.photo){
        // Release the upload and previews now. Recovery only needs text and the source to reframe.
        emit('expired',{artifactId:item.id,question:q,automatic:turn.automatic,
          imageId:turn.selection?.region.image_id,nextQuestion:question.value,active:turn.active,
          versions:rewrite?turn.versions.map(v=>({...v,previousPhoto:true})):[]})
        return
      }
      // A server turn belongs to one session. Keep the displayed answers and their sources.
      for(const a of turns.value)a.serverTurn=undefined
      expired.value={turn,rewrite}
    }else if(rewrite)turn.failed=message
    else{
      answer.text=''
      answer.error=message
      if(!question.value){
        question.value=q
        retryDraft.value=turn
      }
    }
  }finally{
    window.clearTimeout(limit)
    request=undefined
    turn.pendingStyle=undefined
    sending.value=false
    emit('busy',false)
    follow?.()
  }
}
function retryExpired(){
  if(!expired.value)return
  const {turn,rewrite}=expired.value
  expired.value=undefined
  void send(turn,rewrite)
}
onUnmounted(()=>{
  closed=true
  request?.abort()
  if(token.value&&!props.visitId)void checked('visits/'+token.value,{method:'DELETE',keepalive:true}).catch(()=>{})
})
</script>
<template>
<section class="conversation" tabindex="-1" :aria-label="comparing?'对比讲解':online?'智能讲解员':'馆藏问答'">
  <div class="talk-title flex items-center justify-between gap-2">
    <span class="flex items-center gap-2"><Sparkles v-if="online" :size="20"/><MessagesSquare v-else :size="20"/>{{comparing?'对比讲解':online?'智能讲解员':'馆藏问答'}}</span>
    <label v-if="online" class="muted flex items-center gap-2">讲解风格<NativeSelect v-model="s.style" :disabled="sending" aria-label="讲解风格"><option v-for="k in styles" :key="k">{{k}}</option></NativeSelect></label>
    <Button variant="link" v-if="!comparing" class="jump" @click="emit('back')">返回档案 <ArrowUp :size="14"/></Button>
  </div>
  <div class="transcript" ref="transcript" aria-live="polite">
    <div v-if="photo&&!expired&&(!online||usePhoto)" class="photo-context flex gap-3 items-center"><img :src="photo" alt="本次导览照片">{{online?'本次讲解将结合你的照片':'本次匹配 · '+item.name}}</div>
    <p class="muted mb-3" v-if="!online&&(comparing||selection)">圈选和对比问答需先在设置中配置 DeepSeek。</p>
    <div class="inquiry" v-if="!turns.length&&!expired&&!recovery">
      <svg v-if="!comparing" class="cloud-mark" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round" viewBox="0 0 136 44" aria-hidden="true">
        <g v-for="side in [1,-1]" :key="side" :transform="side===1?'':'translate(136 0) scale(-1 1)'">
          <path d="M3 26h25c8 0 9-11 2-11-5 0-5 7-1 7M19 30h9c12 0 16-19 27-19 9 0 10 13 1 13-6 0-6-8-1-8"/>
          <path d="M35 33c7-2 10-10 11-13 0 6 4 9 10 9M17 22h5" opacity=".6"/>
        </g>
        <path d="M68 20c0 7 3 10 8 11-4 0-8 4-8 9 0-5-4-9-8-9 5-1 8-4 8-11Z" fill="currentColor" stroke="none"/>
        <circle cx="68" cy="10" r="3.8" fill="var(--gilt)" stroke="none"/>
      </svg>
      <p class="intro-question" :key="part?.id">{{comparing?'只对比当前所选文物，可逐件核对依据。':part?'细看「'+part.name+'」':'想从哪里看起？'}}</p>
      <div class="prompts">
        <Button variant="plain" v-for="p in prompts" :key="p" @click="start(p,comparing&&p==='总结异同')" :disabled="blank">{{p}} <ArrowUpRight :size="17"/></Button>
      </div>
    </div>
    <div class="turn" v-for="(a,n) in turns" :key="n">
      <div class="query">
        <small class="block" v-if="current(a).previousPhoto">上次识别的照片</small>
        <template v-else-if="a.selection">
          <small class="block">{{a.selection.caption}} · 圈选</small>
          <img :src="a.selection.preview" :alt="a.selection.caption+'局部'" class="mb-1 rounded max-h-18">
        </template>
        <small v-else-if="a.part">{{a.part.name}}</small>
        {{a.question}}
      </div>
      <div v-if="current(a).text" class="bubble" :key="a.active">{{current(a).text}}</div>
      <div v-else-if="!current(a).error&&!expired" class="working"><Spinner :size="16"/>正在查阅馆藏资料…</div>
      <div v-if="current(a).error" class="error">
        {{current(a).error}}
        <span v-if="!permitted(a)">请切回“我的照片”并允许使用实拍图后重试。</span>
        <template v-else-if="!sending&&!expired">
          <span>按原{{a.selection?'选框 · '+a.selection.caption:a.usePhoto?'实拍图':a.part?.name||'整件档案'}}</span>
          <Button variant="link" @click="retry(a)">重试</Button>
        </template>
      </div>
      <div v-if="current(a).turn_id&&online" class="answer-tools" @keydown.esc="dismissStyles">
        <div class="answer-bar">
          <span v-if="a.versions.length===1" class="answer-style"><AudioLines :size="15"/>{{current(a).style}}</span>
          <div v-else class="versions" role="group" aria-label="回答版本">
            <Button variant="plain" v-for="(v,j) in a.versions" :key="j" :disabled="sending" :aria-pressed="a.active===j"
              @click="a.active=j;choosing=undefined">{{j===0?'原答 · ':v.previousPhoto?'上次照片 · ':''}}{{v.style}}</Button>
          </div>
          <Button v-if="!expired" variant="plain" class="rewrite" :disabled="sending||!permitted(a)" :aria-expanded="choosing===a"
            :aria-controls="choosing===a?chooserId:undefined" @click="toggleStyles(a,$event)">
            换个讲法<ChevronDown :size="15"/>
          </Button>
        </div>
        <div v-if="choosing===a&&permitted(a)" :id="chooserId" class="style-choices" role="group" aria-label="改讲风格">
          <Button variant="plain" v-for="k in styles" :key="k" :aria-current="versionFor(a,k)===a.active?'true':undefined"
            :title="versionFor(a,k)>=0?'查看已有回答':'生成新回答'" @click="s.style=k;send(a,true)">
            <Check v-if="versionFor(a,k)===a.active" :size="14"/>{{k}}
          </Button>
        </div>
      </div>
      <div v-if="a.pendingStyle" ref="rewriteNotice" class="working"><Spinner :size="16"/>正在用{{a.pendingStyle}}风格改讲…</div>
      <div v-if="a.failed" class="error" role="alert">{{a.failed}} <Button variant="link" :disabled="sending||!!expired||!permitted(a)" @click="send(a,true)">重试改讲</Button></div>
      <div v-if="current(a).sources.length" class="references">
        <details><summary>查阅依据 · {{current(a).passages.length}} 段</summary>
          <blockquote v-for="(p,j) in current(a).passages" :key="j"><strong v-if="p.artifact_name">{{p.artifact_name}}　</strong>{{p.text}} <a class="underline" target="_blank" rel="noreferrer" :href="p.url">原文</a></blockquote></details>
        <a v-for="v in current(a).sources" :key="v.url" class="external" :href="v.url" target="_blank" rel="noreferrer">{{v.title}}<ExternalLink :size="12"/></a>
      </div>
    </div>
  </div>
  <div v-if="expired" class="expired">
    <p role="alert">导览会话已过期。新会话将按原问题{{expired.turn.selection?'和原选区':''}}重新生成讲解。</p>
    <p>问题草稿　{{expired.turn.question}} · {{s.style}}</p>
    <Button @click="retryExpired">新建会话并重试</Button>
  </div>
  <form v-else @submit.prevent="submit">
    <div v-if="recovery" class="notice mb-2">
      <div>已恢复{{recovery.versions.length?'改讲':'问题'}}草稿 · {{s.style}}</div>
      <div v-if="needsBox" role="status">请在{{recovery.imageId==='visitor'?'新照片':'原馆藏参考图'}}上重新圈选后发送。</div>
      <details v-if="recovery.versions.length"><summary>查看上次回答</summary>{{recovery.versions[recovery.active].text}}</details>
      <Button variant="link" v-if="!restoring" type="button" :disabled="needsBox||blank||sending" @click="resumePhoto">按当前画面继续提问「{{recovery.question}}」</Button>
      <Button variant="link" type="button" :disabled="sending" @click="recovery=undefined">作为新问题提问</Button>
    </div>
    <div v-if="comparePrompt" class="notice mb-2" role="status">
      <template v-if="visit.previous">
        上一件是{{titleOf(visit.previous)}}。{{s.compare.length?'确认将替换当前对比选择。':''}}
        <Button variant="link" type="button" @click="visit.comparePrevious();comparePrompt=false;question=''">对比{{titleOf(visit.previous)}}</Button>
      </template>
      <span v-else>还没有上一件。可先打开另一件档案，或手动加入对比。</span>
      <Button type="button" variant="link" @click="comparePrompt=false">取消</Button>
    </div>
    <div v-if="selection" class="question-preview flex items-center gap-3 mb-2">
      <img :src="selection.preview" alt="局部预览" class="rounded max-w-18 max-h-14">
      <Button variant="outline" size="sm" type="button" :disabled="sending" @click="restoring&&question.trim()==='讲讲这里'?resumePhoto():start('讲讲这里')">讲讲这里</Button>
    </div>
    <div v-if="!comparing" class="talk-focus"><Focus :size="15"/><span :key="selection?.caption||part?.id">正在询问 · {{selection?.caption||(usePhoto?'我的照片':part?.name||item.name)}}</span></div>
    <div class="composer flex items-center gap-3">
      <Input variant="inline" maxlength="500" :placeholder="blank?'请先框选或取消圈选':comparing?'想比较什么？':'关于这件文物，问点什么…'" v-model="question" @input="retryDraft=undefined;comparePrompt=false" aria-label="向讲解员提问" class="flex-1 min-w-0"/>
      <Button v-if="sending" type="button" size="icon" aria-label="停止回答" title="停止回答" @click="request?.abort()"><Square :size="16" fill="currentColor"/></Button>
      <Button v-else type="submit" size="icon" :disabled="!canSubmit" aria-label="发送"><ArrowUp :size="20"/></Button>
    </div>
    <p v-if="online">提问及相关资料{{selection?'、整图与选区':usePhoto?'及实拍图':''}}将发往 {{provider}} · AI 讲解仅供参考</p>
    <p v-else>{{comparing||selection?'圈选和对比问答需要 DeepSeek':'本机检索 · 回答来自本件文物的档案和部位讲解'}}</p>
  </form>
</section>
</template>
<style scoped>
.answer-tools{margin-top:8px;font-size:.83rem;line-height:1.5}
.answer-bar,.versions,.answer-style,.rewrite,.style-choices button{display:flex;align-items:center;gap:6px}
.answer-bar,.versions{flex-wrap:wrap}
.answer-bar{gap:6px 12px}
.answer-style{color:var(--muted);padding-left:2px}
.answer-tools button{min-height:34px;padding:5px 10px;border-radius:10px;max-width:100%;color:var(--pine)}
.answer-tools button:focus-visible{outline-width:2px;outline-offset:1px}
.answer-tools button:enabled:hover,.rewrite[aria-expanded=true]{background:var(--soft)}
.rewrite{flex:none;justify-content:center}
.rewrite svg{transition:transform .2s var(--ease)}
.rewrite[aria-expanded=true] svg{transform:rotate(180deg)}
.versions button{color:var(--muted);border:1px solid var(--line)}
.versions button[aria-pressed=true],.style-choices button[aria-current]{
  color:var(--pine);font-weight:600;border-color:transparent;
  background:color-mix(in srgb,var(--pine) 12%,var(--surface))
}
.style-choices{
  display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,max(6.4rem,30%)),1fr));
  gap:6px;padding:6px;margin:6px 0 12px;border:1px solid var(--line);border-radius:16px;
  background:var(--surface);scroll-margin-block:6px
}
.style-choices button{justify-content:center;color:var(--ink);min-height:38px;padding-inline:6px}
.talk-title .field{min-height:36px;max-width:8rem}
.talk-title{flex-wrap:wrap}
@media(pointer:coarse){.answer-tools button,.talk-title .field{min-height:44px}}
</style>
