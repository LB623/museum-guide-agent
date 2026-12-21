<script setup lang="ts">
import {computed, onMounted, onUnmounted, reactive, ref} from 'vue'
import {ArrowLeft, CheckCircle2, CircleAlert, Database, ExternalLink, KeyRound, LoaderCircle, MessagesSquare, ScanSearch, ShieldCheck, Trash2, Unplug} from 'lucide-vue-next'
import {checked,post,useGallery} from './store'

const emit=defineEmits(['back'])
const gallery=useGallery()
const providers=[
  {id:'embedding', name:'Qwen', icon:ScanSearch, role:'图文向量与识图比对',
    summary:'使用阿里云百炼华北 2（北京）地域的密钥。识图遇到相似藏品时，系统可将照片和馆藏图发送至 Qwen3-VL-Plus 自动比对。建库后，每次识图还会发送照片计算向量。云端调用可能产生费用。',
    url:'https://help.aliyun.com/zh/model-studio/get-api-key'},
  {id:'chat', name:'DeepSeek', icon:MessagesSquare, role:'图文讲解',
    summary:'结合访客照片和馆藏资料回答问题，支持连续追问。',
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
    <button type="button" class="back-link" @click="emit('back')"><ArrowLeft :size="16"/>返回馆藏</button>
    <h1>模型设置</h1>
    <p class="lead">保存 Qwen 密钥即可启用疑难照片比对。图像向量库可按需计算，DeepSeek 讲解可单独配置。</p>
    <div v-if="loadError" class="empty" role="alert">{{loadError}}<button class="btn primary" @click="load">重新加载</button></div>
    <div v-else-if="!config" class="empty"><LoaderCircle class="animate-spin"/>正在读取配置</div>
    <div v-else class="settings-grid">
      <form v-for="p in providers" :key="p.id" class="provider" :aria-label="p.name+' 设置'"
        autocomplete="off" @submit.prevent="forms[p.id].key.trim()&&!forms[p.id].confirm&&operate(p.id,'save')">
        <div class="provider-head">
          <span class="provider-icon"><component :is="p.icon" :size="24"/></span>
          <div>
            <h2>{{p.name}}</h2>
            <span class="purpose">{{p.role}}</span>
          </div>
          <span :class="['state',config[p.id].source]">{{labels[config[p.id].source]}}</span>
        </div>
        <code>{{config[p.id].model}}</code>
        <p class="summary-text">{{p.summary}}</p>
        <fieldset :disabled="p.id==='embedding'&&building">
          <div class="label-row">
            <label :for="'key-'+p.id">{{p.name}} API Key</label>
            <a :href="p.url" rel="noreferrer" target="_blank">获取密钥 <ExternalLink :size="13"/></a>
          </div>
          <div class="key-input">
            <KeyRound :size="18"/>
            <input :id="'key-'+p.id" type="password" v-model="forms[p.id].key" autocomplete="new-password"
              autocapitalize="none" :spellcheck="false" :disabled="!!forms[p.id].busy||forms[p.id].confirm"
              :placeholder="['env','local'].includes(config[p.id].source)?'如需更换，请输入新密钥':'请输入 '+p.name+' 的 API Key'"
              @input="forms[p.id].message=''">
          </div>
          <div class="actions">
            <button type="submit" class="btn primary" :disabled="!forms[p.id].key.trim()||!!forms[p.id].busy||forms[p.id].confirm">
              <LoaderCircle v-if="forms[p.id].busy==='save'" class="animate-spin" :size="16"/>保存密钥
            </button>
            <button type="button" class="btn outline" @click="operate(p.id,'test')" :disabled="!!forms[p.id].busy||forms[p.id].confirm||(!forms[p.id].key.trim()&&!['env','local'].includes(config[p.id].source))">
              <LoaderCircle v-if="forms[p.id].busy==='test'" class="animate-spin" :size="16"/>
              <Unplug v-else :size="16"/>{{forms[p.id].busy==='test'?'测试中…':'测试连接'}}
            </button>
            <button type="button" v-if="['local','error'].includes(config[p.id].source)" class="remove" :disabled="!!forms[p.id].busy||forms[p.id].confirm" @click="forms[p.id].confirm=true"><Trash2 :size="15"/>移除</button>
          </div>
          <div v-if="forms[p.id].confirm" class="remove-confirm">
            <p>移除本机保存的 {{p.name}} 密钥？{{config[p.id].has_environment?'移除后将恢复使用环境变量。':'此服务会暂停，直到重新配置。'}}</p>
            <button type="button" @click="forms[p.id].confirm=false">取消</button>
            <button type="button" @click="operate(p.id,'remove')">确认移除</button>
          </div>
          <p v-else-if="forms[p.id].message" role="status" class="feedback" :class="{failed:forms[p.id].failed}">
            <CircleAlert v-if="forms[p.id].failed" :size="16"/><CheckCircle2 v-else :size="16"/>{{forms[p.id].message}}
          </p>
          <p v-else-if="config[p.id].source==='error'" class="feedback failed">无法读取本机密钥，请在当前 Windows 账户重新保存或移除。</p>
        </fieldset>
        <section v-if="p.id==='embedding'" class="image-index" aria-label="图像向量库">
          <div class="index-title">
            <h3>图像向量库</h3>
            <span v-if="index" :class="{ready:index.ready}">{{index.completed}} / {{index.total}} 张{{index.ready?' · 已就绪':''}}</span>
          </div>
          <progress v-if="index&&index.total" :max="index.total" :value="index.completed" aria-label="图像向量计算进度"/>
          <p id="index-use">仅将待计算的整体图和部位图发送至百炼，按调用量计费。向量保存在本机，已完成的图片可复用。</p>
          <p v-if="indexError" class="problem" role="alert">{{indexError}}<button type="button" class="link" @click="checkIndex()">重新查询进度</button></p>
          <p v-else role="status" :class="{problem:index?.status==='failed'}">
            <template v-if="starting">正在请求计算，请稍候。</template>
            <template v-else-if="!index">正在读取图像索引…</template>
            <template v-else-if="building">剩余 {{index.pending}} 张。可离开此页面，请保持导览服务运行。</template>
            <template v-else-if="needsKey">请先保存 Qwen 密钥。</template>
            <template v-else-if="index.status==='failed'">{{index.message}} 可继续计算剩余 {{index.pending}} 张。</template>
            <template v-else-if="index.ready">图像向量已就绪，识图时将使用 Qwen 检索。</template>
            <template v-else>待计算 {{index.pending}} 张。建库前先在本机检索，难以区分时可用 Qwen 比对。</template>
          </p>
          <button type="button" class="btn primary" :disabled="!mayStart" aria-describedby="index-use" @click="checkIndex(true)">
            <LoaderCircle v-if="building" class="animate-spin" :size="17"/><Database v-else :size="17"/>
            {{building?'正在计算…':index?.status==='failed'?'继续计算图像向量':'计算图像向量'}}
          </button>
        </section>
      </form>
    </div>
    <aside class="settings-notes">
      <ShieldCheck :size="21"/>
      <div><h3>密钥保存在这台电脑上</h3>
        <p>密钥由当前 Windows 账户加密保存，优先于环境变量，保存后无需重启。已保存的密钥不会回显。</p>
        <p>测试连接会向对应服务发送一次简短请求，可能产生少量费用。输入新密钥时优先测试新值，留空时测试当前配置。</p>
      </div>
    </aside>
  </main>
</template>
<style scoped>
.preferences{max-width:1080px;min-height:calc(100vh - 170px);padding:32px 0 58px}
.back-link,.label-row a,.remove,.key-input,.feedback,.provider-head,.actions,.settings-notes{display:flex;align-items:center;gap:8px}
.back-link,.label-row a{color:var(--pine);font-size:14px}
.back-link:hover,.label-row a:hover,.remove:hover{text-decoration:underline}
h1{font-size:clamp(30px,3vw,38px);letter-spacing:.08em;color:#1a372e;margin:20px 0 7px}
.lead,.summary-text,.settings-notes p{line-height:1.8;color:#606b61;font-size:15px}
.settings-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin:28px 0 24px;align-items:start}
.provider{border:1px solid #e0ded3;border-radius:15px;padding:30px;background:#fffefa}
.provider-head{gap:14px}
.provider-icon{width:50px;height:50px;display:grid;place-items:center;color:var(--pine);border-radius:12px;background:#e4eee7}
.provider:first-child .provider-icon{background:#f5ebd5;color:#926b31}
.provider-head h2{font-family:inherit;font-size:22px;letter-spacing:-.02em;line-height:1.25;font-weight:650}
.purpose{font-size:13px;color:var(--muted)}
.state{margin-left:auto;font-size:12px;padding:5px 10px;background:#eaf3ea;color:#2e644d;border-radius:16px;white-space:nowrap}
.state.none,.state.error,.remove-confirm{background:#f8efe2;color:#885a2e}
code{display:inline-block;font-size:13px;color:#4c584e;background:#f3f2ed;padding:4px 8px;border-radius:4px;margin:20px 0 8px}
.summary-text{font-size:14px;min-height:52px}
.label-row{border-top:1px solid #e9e7de;padding-top:21px;margin:15px 0 10px;display:flex;align-items:center;justify-content:space-between}
.label-row label{font-size:14px;font-weight:600}
.label-row a{font-size:13px;gap:5px}
.key-input{border-radius:7px;border:1px solid var(--line);padding:0 14px;color:#77857b;gap:11px;background:white}
.key-input:focus-within{border-color:var(--pine);box-shadow:0 0 0 3px #194e4311}
input{outline:none;height:46px;font-size:15px;flex:1;min-width:0;color:var(--ink)}
input::placeholder{color:#888e85;font-size:14px}
.actions{gap:12px;margin-top:20px;flex-wrap:wrap}
.actions .btn{min-height:41px;padding:0 18px;font-size:14px;gap:7px}
.remove{margin-left:auto;color:#924231;font-size:13px;gap:5px}
.remove-confirm{border-radius:8px;padding:12px;margin-top:16px;line-height:1.8;font-size:14px}
.remove-confirm button{margin:7px 20px 0 0;font-weight:600;color:var(--pine)}
.remove-confirm button:last-child{color:#9a3e2e}
.feedback{color:var(--pine);margin-top:16px;font-size:14px;line-height:1.65}
.feedback.failed{color:#a8432f}
.provider fieldset{min-width:0}
.provider fieldset:disabled button{opacity:.58;cursor:default}
.image-index{margin-top:22px;padding-top:18px;border-top:1px solid var(--line);font-size:13px;color:#515f54;line-height:1.75}
.index-title{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.index-title h3{font-family:inherit;font-weight:600;font-size:16px;color:var(--pine)}
.index-title span{font-variant-numeric:tabular-nums}
.index-title .ready{color:#256447}
.image-index progress{display:block;height:7px;width:100%;margin:10px 0 12px;accent-color:var(--pine)}
.image-index p{margin-top:6px}
.image-index .problem{color:#a8432f;overflow-wrap:anywhere}
.image-index .btn{margin-top:14px;min-height:42px;width:100%;font-size:14px}
.settings-notes{background:#ebefe6;color:#28554a;padding:21px 25px;border-radius:12px;align-items:start;gap:12px}
.settings-notes h3{font-family:inherit;font-weight:600;font-size:15px;margin:0 0 6px}
.settings-notes p{font-size:13px}
@media(max-width:960px){.provider{padding:20px}.actions{gap:8px}.actions .btn{padding:0 13px}.settings-grid{gap:16px}}
@media(max-width:820px){.settings-grid{grid-template-columns:1fr}.preferences{max-width:570px;padding-top:20px}.summary-text{min-height:0}.settings-notes{padding:18px}.provider-head{gap:10px}}
@media(max-width:420px){.provider{padding:16px}.provider-icon{width:40px;height:40px}.provider-head h2{font-size:19px}.state{font-size:11px;padding:4px 7px}.actions .btn{padding:0 11px}.remove svg{display:none}}
</style>
