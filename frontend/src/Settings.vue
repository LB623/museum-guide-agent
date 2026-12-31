<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {Input} from '@/components/ui/input'
import {Spinner} from '@/components/ui/spinner'
import {computed, nextTick, onMounted, onUnmounted, reactive, ref} from 'vue'
import {ArrowLeft, CheckCircle2, CircleAlert, CircleX, Database, ExternalLink, KeyRound, MessagesSquare, ScanSearch, ShieldCheck, Trash2, Unplug} from '@lucide/vue'
import {checked,post,useGallery} from './store'

const emit=defineEmits(['back'])
const gallery=useGallery()
const providers=[
  {id:'embedding', name:'Qwen', icon:ScanSearch,
    summary:'请使用阿里云百炼华北 2（北京）的密钥。遇到相似藏品时，系统可将照片和馆藏图发给 Qwen3-VL-Plus 比对。建库后，识图还会发送照片计算向量。可在识别前勾选「本次仅本机」。云端调用可能产生费用。',
    url:'https://help.aliyun.com/zh/model-studio/get-api-key'},
  {id:'chat', name:'DeepSeek', icon:MessagesSquare,
    summary:'支持连续追问、圈选提问和藏品对比。在线讲解会将问题、相关对话、馆藏资料和本次授权的照片或圈选图发给 DeepSeek，可能产生费用。请勿上传含隐私的照片。',
    url:'https://platform.deepseek.com/api_keys'}
] as const
type Id=typeof providers[number]['id']
type Service={model:string,source:'env'|'local'|'none'|'error',has_environment:boolean}
type Operation='save'|'test'|'remove'
const labels={env:'已配置 · 环境变量',local:'已保存 · 本机',none:'未配置',error:'密钥读取失败'}
const config=ref<Record<Id,Service>>()
const loadError=ref('')
const controller=new AbortController()
const signal=controller.signal
function draft(){return {key:'',busy:'' as Operation|'',confirm:false,message:'',failed:false}}
const forms=reactive({chat:draft(),embedding:draft()})
function clearDraft(id:Id){
  forms[id].key=''
  forms[id].message=''
  document.getElementById('key-'+id)?.focus()
}
async function showConfirmation(id:Id,show:boolean){
  forms[id].confirm=show
  await nextTick()
  document.getElementById((show?'cancel-':'remove-')+id)?.focus()
}
type ImageIndex={
  status:'idle'|'running'|'completed'|'failed', total:number, completed:number,
  pending:number, message:string, ready:boolean
}
const index=ref<ImageIndex>()
const indexError=ref(''), starting=ref(false)
const building=computed(()=>starting.value||index.value?.status==='running')
const needsKey=computed(()=>!['local','env'].includes(config.value?.embedding.source||'')||!!forms.embedding.key.trim())
const mayStart=computed(()=>index.value&&!indexError.value&&!needsKey.value&&!building.value&&
  !forms.embedding.confirm&&!forms.embedding.busy)
let poll:number|undefined

async function checkIndex(start=false){
  if(start&&!mayStart.value)return
  window.clearTimeout(poll)
  starting.value=start
  if(indexError.value)index.value=undefined
  indexError.value=''
  try{
    const response=await checked('index/images',{
      method:start?'POST':'GET',signal,cache:'no-store',
      headers:start?{'X-Requested-With':'guide'}:undefined
    })
    const job:ImageIndex=await response.json()
    if(signal.aborted)return
    index.value=job
    if(job.status==='running'){
      poll=window.setTimeout(()=>checkIndex(),1200)
    }else{
      await gallery.refreshStatus(signal)
    }
  }catch(e){
    // A dropped response does not mean a paid job stopped. Retry only the status query.
    if(!signal.aborted)indexError.value=(e as Error).message
  }finally{starting.value=false}
}

function apply(id:Id, service:Service){
  if(config.value) config.value[id]=service
  if(gallery.status) gallery.status.configured[id]=['env','local'].includes(service.source)
}
async function load(){
  loadError.value=''
  try{
    config.value=await (await checked('settings',{cache:'no-store',signal})).json()
    void checkIndex()
  }catch(e){loadError.value=(e as Error).message}
}
async function operate(id:Id, op:Operation){
  const state=forms[id]
  if(state.busy||!config.value||(id==='embedding'&&building.value))return
  const key=state.key.trim()
  state.busy=op
  state.message=''
  state.failed=false
  state.confirm=false
  try{
    const url='settings/'+id
    if(op==='test'){
      const response=await checked(url+'/test',post(key?{key}:{},signal))
      state.message=(await response.json()).message+(key?' 新密钥尚未保存。':'')
    }else{
      const response=await checked(url,op==='remove'?{method:'DELETE',signal}:{...post({key},signal),method:'PUT'})
      const value:Service=(await response.json())[id]
      apply(id,value)
      state.key=''
      state.message=op==='save'?'密钥已保存，将从下一次调用开始使用。':value.source==='env'?'已移除本机密钥，已恢复使用环境变量。':'已移除本机密钥。'
    }
  }catch(e){
    state.failed=true
    state.message=(e as Error).message
  }finally{state.busy=''}
}
onMounted(load)
onUnmounted(()=>{window.clearTimeout(poll);controller.abort();forms.chat.key='';forms.embedding.key=''})
</script>

<template>
  <main class="shell preferences">
    <Button variant="plain" type="button" class="back-link" @click="emit('back')"><ArrowLeft :size="16"/>返回馆藏</Button>
    <div class="settings-intro">
      <h1>模型设置</h1>
      <p class="lead">识图和讲解可以分别开启。未配置云服务时，仍可在本机识图和查阅档案。</p>
    </div>
    <div v-if="loadError" class="empty" role="alert">{{loadError}}<Button @click="load">重新加载</Button></div>
    <div v-else-if="!config" class="empty" role="status"><Spinner/>正在读取配置</div>
    <div v-else class="settings-grid">
      <form v-for="p in providers" :key="p.id" class="provider" :aria-label="p.name+' 设置'"
        autocomplete="off" @submit.prevent="forms[p.id].key.trim()&&!forms[p.id].confirm&&operate(p.id,'save')">
        <div class="provider-head">
          <span class="provider-icon"><component :is="p.icon" :size="24"/></span>
          <h2>{{p.name}} <span>{{p.id==='embedding'?'识图':'讲解'}}</span></h2>
          <span :class="['state',config[p.id].source]">
            <CheckCircle2 v-if="['env','local'].includes(config[p.id].source)" :size="15"/>
            <CircleAlert v-else-if="config[p.id].source==='error'" :size="15"/>
            {{labels[config[p.id].source]}}
          </span>
          <code>{{config[p.id].model}}</code>
        </div>
        <p class="summary-text">{{p.summary}}</p>
        <fieldset :disabled="p.id==='embedding'&&building">
          <div class="label-row">
            <label :for="'key-'+p.id">{{p.name}} API Key</label>
            <a :href="p.url" rel="noreferrer" target="_blank" :aria-label="'获取密钥（'+p.name+'，在新标签页打开）'">获取密钥 <ExternalLink :size="14"/></a>
          </div>
          <div class="key-input" :class="{filled:forms[p.id].key.trim()}">
            <KeyRound :size="18"/>
            <Input variant="inline" :id="'key-'+p.id" type="password" v-model="forms[p.id].key" autocomplete="new-password"
              autocapitalize="none" :spellcheck="false" :disabled="!!forms[p.id].busy||forms[p.id].confirm"
              :placeholder="['env','local'].includes(config[p.id].source)?'如需更换，请输入新密钥':'请输入 '+p.name+' 的 API Key'"
              @input="forms[p.id].message=''"/>
            <Button variant="plain" type="button" class="clear-draft" v-if="forms[p.id].key&&!forms[p.id].busy&&!forms[p.id].confirm"
              :aria-label="'清空输入的 '+p.name+' 密钥'" @click="clearDraft(p.id)"><CircleX :size="17"/></Button>
          </div>
          <div class="key-actions">
            <Button type="submit" :disabled="!forms[p.id].key.trim()||!!forms[p.id].busy||forms[p.id].confirm">
              <Spinner v-if="forms[p.id].busy==='save'" :size="16"/>保存密钥
            </Button>
            <Button variant="secondary" type="button" class="test-key" aria-describedby="test-use" @click="operate(p.id,'test')" :disabled="!!forms[p.id].busy||forms[p.id].confirm||(!forms[p.id].key.trim()&&!['env','local'].includes(config[p.id].source))">
              <Spinner v-if="forms[p.id].busy==='test'" :size="16"/>
              <Unplug v-else :size="16"/>{{forms[p.id].busy==='test'?'测试中…':'测试连接'}}
            </Button>
            <Button variant="plain" type="button" v-if="['local','error'].includes(config[p.id].source)" class="remove" :id="'remove-'+p.id"
              :disabled="!!forms[p.id].busy||forms[p.id].confirm" @click="showConfirmation(p.id,true)"><Trash2 :size="15"/>移除</Button>
          </div>
          <div v-if="forms[p.id].confirm" class="remove-confirm" role="group" :aria-labelledby="'warning-'+p.id" @keydown.esc.prevent="showConfirmation(p.id,false)">
            <p :id="'warning-'+p.id">移除本机保存的 {{p.name}} 密钥？{{config[p.id].has_environment?'移除后将恢复使用环境变量。':'此服务会暂停，直到重新配置。'}}</p>
            <Button variant="plain" type="button" :id="'cancel-'+p.id" @click="showConfirmation(p.id,false)">取消</Button>
            <Button variant="plain" type="button" @click="operate(p.id,'remove')">确认移除</Button>
          </div>
          <p v-else-if="forms[p.id].message" role="status" class="feedback" :class="{failed:forms[p.id].failed}">
            <CircleAlert v-if="forms[p.id].failed" :size="16"/><CheckCircle2 v-else :size="16"/>{{forms[p.id].message}}
          </p>
          <p v-else-if="config[p.id].source==='error'" class="feedback failed">无法读取本机密钥，请在当前 Windows 账户重新保存或移除。</p>
        </fieldset>
      </form>
      <section class="image-index" aria-label="图像向量库">
        <div class="index-details">
          <div class="index-title">
            <h3><Database :size="19"/>Qwen 图像向量库</h3>
            <span v-if="index" :class="{ready:index.ready}">{{index.completed}} / {{index.total}} 张{{index.ready?' · 已就绪':''}}</span>
          </div>
          <progress v-if="index&&index.total" :max="index.total" :value="index.completed" aria-label="图像向量计算进度"/>
          <p id="index-use">仅将待计算的整体图和部位图发送至百炼，按调用量计费。向量保存在本机，已完成的图片可复用。</p>
          <p v-if="indexError" class="problem" role="alert">{{indexError}}<Button variant="link" type="button" @click="checkIndex()">重新查询进度</Button></p>
          <p v-else role="status" :class="{problem:index?.status==='failed'}">
            <template v-if="starting">正在请求计算，请稍候。</template>
            <template v-else-if="!index">正在读取图像索引…</template>
            <template v-else-if="building">剩余 {{index.pending}} 张。可离开此页面，请保持导览服务运行。</template>
            <template v-else-if="needsKey">请先保存 Qwen 密钥。</template>
            <template v-else-if="index.status==='failed'">{{index.message}} 可继续计算剩余 {{index.pending}} 张。</template>
            <template v-else-if="index.ready">图像向量已就绪，识图时将使用 Qwen 检索。</template>
            <template v-else>待计算 {{index.pending}} 张。建库前先在本机检索，难以区分时可用 Qwen 比对。</template>
          </p>
        </div>
        <Button type="button" :disabled="!mayStart" aria-describedby="index-use" @click="checkIndex(true)">
          <Spinner v-if="building" :size="17"/>
          {{building?'正在计算…':index?.status==='failed'?'继续计算图像向量':'计算图像向量'}}
        </Button>
      </section>
    </div>
    <aside class="settings-notes">
      <ShieldCheck :size="21"/>
      <div><h3>密钥保存在这台电脑上</h3>
        <p>密钥由当前 Windows 账户加密保存，优先于环境变量，保存后无需重启。已保存的密钥不会回显。</p>
        <p id="test-use">测试连接会向对应服务发送一次简短请求，可能产生少量费用。输入新密钥时优先测试新值，留空时测试当前配置。</p>
      </div>
    </aside>
  </main>
</template>
<style scoped>
.preferences{
  --danger:#aa352b;
  --panel-pad:clamp(1.25rem,2.4vw,2.125rem);
  --gap:clamp(1rem,1.6vw,1.5rem);
  max-width:1120px;
  min-height:calc(100dvh - 10rem);
  padding:1rem 0 3.5rem;
  overflow-wrap:anywhere;
}
.back-link,.label-row a,.remove,.key-input,.feedback,.state,.index-title h3,.settings-notes{
  display:flex;align-items:center;gap:.5rem;
}
.back-link,.label-row a,.remove,.remove-confirm button,.image-index .link{
  min-height:44px;
  font-size:.875rem;
  font-weight:500;
  color:var(--pine);
  text-underline-offset:.25em;
}
.back-link svg{transition:transform .24s var(--ease)}
.back-link:hover svg{transform:translateX(-3px)}
.label-row a:hover,.remove:hover,.remove-confirm button:hover{text-decoration:underline}
.settings-intro{margin:1rem 0 2rem}
h1{font-size:clamp(2rem,3.3vw,2.75rem);font-weight:650;line-height:1.3;margin-bottom:.55rem}
.lead,.summary-text,.settings-notes p,.image-index{font-size:.875rem;line-height:1.75;color:var(--muted);text-wrap:pretty}
.lead{font-size:1rem}
.settings-grid{
  display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
  column-gap:var(--gap);
  margin:1.75rem 0;
}
.provider,.image-index{
  background:var(--surface);
  border-radius:1.75rem;
  padding:var(--panel-pad);
  box-shadow:0 0 0 1px color-mix(in srgb,var(--line) 52%,transparent);
}
.provider{
  transition:box-shadow .3s;
  display:grid;
  grid-row:span 3;
  grid-template-rows:auto 1fr auto;
  grid-template-rows:subgrid;
}
.provider:focus-within{box-shadow:var(--elevation)}
.provider-head,.provider fieldset{container-type:inline-size}
.provider-head{
  display:grid;
  grid-template-columns:auto minmax(0,1fr) auto;
  align-items:center;
  column-gap:clamp(.625rem,1vw,.875rem);
}
.provider-icon{
  width:3rem;height:3rem;
  display:grid;place-items:center;
  grid-row:span 2;
  color:var(--pine);background:var(--soft);transition:color .24s,background-color .24s;
  border-radius:.9375rem;
}
.provider:focus-within .provider-icon{background:var(--pine);color:var(--on-accent)}
.provider-head h2{font-size:1.4rem;letter-spacing:-.025em;font-weight:650;line-height:1.3}
.provider-head h2 span{font-size:.95rem;letter-spacing:.025em;font-weight:500;color:var(--muted)}
.provider-head code{grid-column:2/-1;font-size:.8125rem;color:var(--muted);margin-top:.2rem}
.state{
  justify-self:end;flex-wrap:wrap;
  font-size:.8125rem;gap:.3rem;color:var(--pine);background:var(--soft);
  padding:.28rem .65rem;border-radius:1rem;transition:color .2s,background .2s;
}
.state.none{color:var(--muted);background:var(--paper)}
.summary-text{margin:1.25rem 0 .9rem;font-size:.92rem;line-height:1.82}
.provider fieldset{min-width:0}
.label-row,.key-actions,.index-title{display:flex;align-items:center;flex-wrap:wrap;gap:.5rem}
.label-row,.index-title{justify-content:space-between}
.label-row label{font-size:.875rem;font-weight:600}
.label-row a{gap:.375rem}
.key-input{
  padding-left:.875rem;
  background:var(--paper);
  border:1px solid var(--line);
  border-radius:.875rem;
  color:var(--muted);
  transition:border-color .18s,background-color .18s,box-shadow .18s;
}
.key-input:focus-within{
  background:var(--surface);color:var(--pine);
  border-color:var(--pine);
  box-shadow:0 0 0 3px color-mix(in srgb,var(--pine) 14%,transparent);
}
.key-input.filled:not(:focus-within){border-color:color-mix(in srgb,var(--pine) 38%,var(--line))}
.key-input input{
  min-height:46px;
  padding-right:.75rem;
  font-size:1rem;
  color:var(--ink);
  flex:1;min-width:0;
  outline:none;
}
.key-input input::placeholder{color:var(--muted);font-size:.875rem;opacity:1}
.clear-draft{width:44px;height:44px;display:grid;place-items:center;border-radius:50%}
.clear-draft:hover{color:var(--ink)}
.key-actions{gap:.625rem;margin-top:1.125rem}
.preferences .btn{min-height:44px;font-size:.875rem;gap:.4rem;padding:.35rem 1.2rem}
.test-key{color:var(--pine);background:color-mix(in srgb,var(--pine) 10%,var(--surface))}
.test-key:hover:enabled{background:color-mix(in srgb,var(--pine) 17%,var(--surface))}
.preferences .btn:disabled{opacity:1;color:var(--muted);background:var(--paper)}
.remove{margin-left:auto;gap:.375rem}
.remove-confirm{
  border-radius:.875rem;background:var(--soft);
  margin-top:1rem;padding:1rem 1rem .5rem;
  font-size:.875rem;line-height:1.7;
}
.remove-confirm button{min-width:44px;margin:.25rem 1rem 0 0;font-weight:600}
.feedback{color:var(--pine);margin-top:1rem;font-size:.875rem;line-height:1.7}
.state.error,.remove,.remove-confirm button:last-child,.feedback.failed,.image-index .problem{color:var(--danger)}
.remove:disabled{color:var(--muted)}
.image-index{
  grid-column:1/-1;
  margin-top:var(--gap);
  display:grid;
  grid-template-columns:minmax(0,1fr) auto;
  align-items:center;
  gap:2rem;
}
.index-title h3{font-size:1.125rem;font-weight:600;color:var(--ink)}
.index-title h3 svg,.index-title .ready{color:var(--pine)}
.index-title span{font-variant-numeric:tabular-nums}
.image-index progress{
  display:block;appearance:none;
  height:6px;width:100%;margin:.75rem 0 1rem;
  overflow:hidden;border:0;border-radius:1rem;
  color:var(--pine);background:var(--soft);
}
progress::-webkit-progress-bar{background:var(--soft)}
progress::-webkit-progress-value{background:var(--pine);border-radius:1rem}
progress::-moz-progress-bar{background:var(--pine);border-radius:1rem}
.image-index .link{text-decoration:underline}
.image-index .btn{min-width:10.5rem}
.settings-notes{align-items:start;gap:.75rem;color:var(--pine);margin:2rem .5rem}
.settings-notes h3{font-weight:600;font-size:.9375rem;margin-bottom:.375rem}
.settings-notes p{font-size:.8125rem}
@media(prefers-reduced-motion:no-preference){
  .settings-intro,.provider,.image-index,.settings-notes{animation:reveal .44s var(--settle) both}
  .provider{animation-delay:.045s}
  .provider+.provider{animation-delay:.085s}
  .image-index,.settings-notes{animation-delay:.12s}
  .remove-confirm,.feedback{animation:reveal .2s var(--ease)}
  progress::-webkit-progress-value{transition:width .5s var(--ease)}
  @keyframes reveal{from{transform:translateY(6px);opacity:0}}
}
@media(prefers-color-scheme:dark){
  .preferences{--danger:#ffaaa0}
  .key-input{background:var(--soft)}
}
@media(prefers-contrast:more),(forced-colors:active){
  .preferences{--muted:var(--ink)}
  .provider,.image-index,.key-input,.btn,progress{border:1px solid currentColor}
  .key-input:focus-within{outline:2px solid Highlight}
}
@media(max-width:54rem){
  .preferences{max-width:38rem;padding-top:.75rem}
  .settings-intro{margin:.7rem 0 1.5rem}
  .settings-grid{grid-template-columns:minmax(0,1fr);margin:1.25rem 0}
  .provider+.provider{margin-top:var(--gap)}
  .image-index{grid-template-columns:minmax(0,1fr);gap:1rem}
  .image-index .btn{min-width:0;white-space:normal;padding-inline:1rem}
}
@media(max-width:26rem){
  .preferences{--panel-pad:min(1rem,18px)}
  .provider,.image-index{border-radius:1.25rem}
  .index-title{row-gap:.25rem}
}
@container(max-width:21rem){
  .provider-icon{width:2.5rem;height:2.5rem}
  .provider-head h2{font-size:1.1875rem}
  .provider-head h2 span{display:none}
  .provider-head code,.state{font-size:.75rem}
  .key-actions{gap:.375rem}
  .preferences .key-actions .btn{padding-inline:.8rem}
}
@container(max-width:18.5rem){
  .state{grid-column:2/-1;grid-row:3;justify-self:start;margin-top:.25rem}
  .key-actions .btn{flex:1}
  .remove{min-width:44px;justify-content:center}
  .remove svg,.test-key .lucide-unplug{display:none}
}
@container(max-width:14rem){
  .provider-icon,.key-input>svg{display:none}
  .provider-head h2,.provider-head code,.state{grid-column:1/-1}
  .key-input input{min-height:2rem}
  .key-actions .btn{flex-basis:100%;white-space:normal}
}
</style>
