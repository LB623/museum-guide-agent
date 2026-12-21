<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {Settings as SettingsIcon, Columns2, Route} from 'lucide-vue-next'
import ModelSettings from './Settings.vue'
import {Camera, Search, ChevronDown, ArrowRight, ChevronLeft, ChevronRight, X, Heart, CircleHelp, ArrowUpRight, ScanLine, Landmark, BookOpen, ArrowUp, LoaderCircle} from 'lucide-vue-next'
import {useGallery, type Card} from './store'
import Backdrop from './Backdrop.vue'
import Halo from './Halo.vue'
import Guide from './Guide.vue'
import {useVisit,titleOf} from './visit'
import Itinerary from './Itinerary.vue'
import Graph from './Graph.vue'
import Compare from './Compare.vue'
import Report from './Report.vue'
const g=useGallery(),t=useVisit()
const secondary=ref<HTMLDialogElement>(),returnGraph=ref(false)
const scheduled=computed(()=>t.state.plan.stops.length>0)
const settings=ref(location.hash==='#/settings')
function syncPage(){
  t.show('');returnGraph.value=false
  settings.value=location.hash==='#/settings'
  close()
  window.scrollTo({top:0,behavior:'instant'})
}
function leaveSettings(){
  if(settings.value){
    history.replaceState(null,'',location.pathname+location.search)
    syncPage()
  }
}
const features=computed(()=>{
  const distinct:Card[]=[]
  const concise=g.cards.filter(c=>c.name.length<=10)
  for(const card of concise){
    if(!distinct.some(c=>c.category===card.category))distinct.push(card)
  }
  return [...new Set([...distinct,...concise,...g.cards])].slice(0,5)
})
const index=ref(0)
const selected=computed(()=>features.value[index.value])
const lead=computed(()=>{
  const text=selected.value?.summary||''
  if(text.length<=62)return text
  const end=text.slice(0,62).lastIndexOf('。')
  return end>15?text.slice(0,end+1):text.slice(0,58)+'…'
})
const overlay=ref<'guide'|'help'|null>(null), initial=ref<Card>()
const dialog=ref<HTMLDialogElement>()
const gallery=ref<HTMLElement>(), showTop=ref(false)
function slide(n:number){index.value=(index.value+n+features.value.length)%features.value.length}
function switchPage(saved=false){
  leaveSettings()
  g.favOnly=saved;g.reset()
  window.scrollTo({top:0,behavior:'instant'})
}
function open(card?:Card){
  returnGraph.value=t.surface==='graph'
  t.show('')
  initial.value=card
  overlay.value='guide'
}
function close(){
  overlay.value=null
  if(returnGraph.value)t.show('graph',t.graphId)
  returnGraph.value=false
}
function reset(){returnGraph.value=false;close();t.reset();switchPage()}
function goTop(){window.scrollTo({top:0,behavior:'smooth'})}
function browse(){returnGraph.value=false;t.show('');close();switchPage();nextTick(()=>gallery.value?.scrollIntoView({behavior:'smooth'}))}
watch(overlay,async v=>{
  if(v){await nextTick();dialog.value?.showModal()}else dialog.value?.close()
})
watch(()=>t.surface,async v=>{
  if(!v){secondary.value?.close();return}
  await nextTick()
  if(!secondary.value?.open)secondary.value?.showModal()
  secondary.value?.scrollTo(0,0)
})
watch(()=>!!overlay.value||!!t.surface,v=>document.body.classList.toggle('locked',v))
const number=(s:number)=>String(s).padStart(2,'0')
onMounted(()=>{
  g.load()
  window.addEventListener('hashchange',syncPage)
  window.addEventListener('scroll',()=>showTop.value=scrollY>780,{passive:true})
})
onUnmounted(()=>window.removeEventListener('hashchange',syncPage))
</script>

<template>
  <header class="topbar">
    <div class="shell flex items-center justify-between h-full">
      <button class="brand flex items-center gap-3" @click="switchPage()" aria-label="国博拾珍首页">
        <img src="/mark.svg" alt=""><span><b>国博拾珍</b><small>藏品导览 · 非官方</small></span>
      </button>
      <nav class="flex items-stretch h-full">
        <button :class="{active:!settings&&!g.favOnly}" @click="switchPage()"><Landmark/>馆藏探索</button>
        <button @click="open()"><ScanLine/>识图导览</button>
        <button :class="{active:!settings&&g.favOnly}" @click="switchPage(true)"><Heart/>我的收藏</button>
        <button @click="t.show('visit')"><Route/>本次参观<small v-if="t.visited.length">{{t.visited.length}}</small></button>
      </nav>
      <div class="page-tools flex items-center">
        <button class="help flex items-center gap-2" @click="overlay='help'" aria-label="使用指南"><CircleHelp :size="18"/><span>使用指南</span></button>
        <a class="settings-link" href="#/settings" aria-label="模型设置" :aria-current="settings?'page':undefined"><SettingsIcon :size="18"/>设置</a>
      </div>
    </div>
  </header>
  <ModelSettings v-if="settings" @back="switchPage()"/>
  <main v-else>
    <section v-if="!g.favOnly&&selected" class="hero relative overflow-hidden" aria-label="馆藏精选">
      <Backdrop/>
      <div class="shell relative h-full">
        <div class="display">
          <Halo/>
          <div class="shadow-art"></div>
          <button class="art" @click="open(selected)" :aria-label="'查看'+selected.name">
            <img :key="selected.id" :src="selected.cover" :alt="selected.name" class="appear">
          </button>
        </div>
        <div class="hero-text relative">
          <div class="eyebrow flex items-center">中国国家博物馆馆藏<span></span></div>
          <div :key="index" class="appear" aria-live="polite">
            <h1 :class="{long:selected.name.length>6}">{{selected.name}}</h1>
            <div class="meta flex items-center"><span>{{selected.period.length>18?selected.dynasty:selected.period}}</span><i></i>{{selected.category}}</div>
            <p>{{lead}}</p>
          </div>
          <div class="hero-actions flex gap-4">
            <button class="btn gold" @click="open()"><Camera :size="20"/>拍照识宝</button>
            <button class="btn glass" @click="t.show(scheduled?'visit':'plan')"><Route :size="18"/>{{scheduled?'继续导览':'帮我规划'}}</button>
            <button class="see" @click="open(selected)">查看档案<ArrowRight :size="16"/></button>
          </div>
        </div>
        <div class="pager flex items-center">
          <button aria-label="上一件精选" @click="slide(-1)"><ChevronLeft/></button>
          <span>{{number(index+1)}}</span><em>/</em><small>{{number(features.length)}}</small>
          <button aria-label="下一件精选" @click="slide(1)"><ChevronRight/></button>
        </div>
      </div>
    </section>
    <section ref="gallery" class="shell catalogue">
      <div class="heading flex justify-between items-center gap-5">
        <div class="title-group flex items-center">
          <h2>{{g.favOnly?'我的收藏':'馆藏图录'}}</h2>
          <span aria-live="polite">{{g.status?.mode==='demo'?'精简导览 · ':''}}共 {{g.shown.length}} 件（套）</span>
          <button class="clear-filter" v-if="g.filtering" @click="g.reset">重置</button>
        </div>
        <div class="tools flex items-center gap-3">
          <label class="search flex items-center gap-2.5"><Search :size="18"/><input type="search" v-model="g.query" placeholder="搜名称、别名、部位或纹饰" aria-label="搜索文物名称、别名、部位或纹饰"></label>
          <label class="select relative"><select v-model="g.dynasty" aria-label="按朝代筛选"><option value="">全部朝代</option><option v-for="d in g.dynasties" :key="d">{{d}}</option></select><ChevronDown :size="16"/></label>
          <label class="select relative"><select v-model="g.material" aria-label="按材质筛选"><option value="">全部材质</option><option v-for="m in g.materials" :key="m">{{m}}</option></select><ChevronDown :size="16"/></label>
        </div>
      </div>
      <div v-if="g.cards.length" class="chips flex items-center" aria-label="按类别筛选">
        <button v-for="c in ['',...g.categories]" :key="c" :aria-pressed="g.category===c" @click="g.category=c">{{c||'全部'}}</button>
      </div>
      <div v-if="g.waiting&&!g.cards.length" class="empty"><LoaderCircle class="animate-spin"/>正在打开馆藏</div>
      <div v-else-if="g.loadError" class="empty">{{g.loadError}}<button @click="g.cards.length?g.search():g.load()" class="btn primary">重新加载</button></div>
      <div class="cards grid" v-else-if="g.shown.length">
        <article v-for="item in g.shown" :key="item.id" :data-artifact="item.id" class="relative group">
          <button class="card-link block w-full text-left" @click="open(item)">
            <div class="picture">
              <img :src="item.cover" :alt="item.name" loading="lazy">
            </div>
            <div class="card-info relative">
              <h3>{{item.name}}</h3>
              <p>{{item.dynasty}} <span>·</span> {{item.category}}<span>·</span>{{item.part_count}} 处细节</p>
              <ArrowUpRight :size="19"/>
            </div>
          </button>
          <button class="favorite" :class="{saved:g.saved.includes(item.id)}" :aria-pressed="g.saved.includes(item.id)" :aria-label="(g.saved.includes(item.id)?'取消收藏':'收藏')+item.name" @click="g.toggle(item.id)"><Heart/></button>
          <button class="card-compare" :aria-pressed="t.state.compare.includes(item.id)" @click="t.add(item.id)"><Columns2 :size="14"/>{{t.state.compare.includes(item.id)?'已加入对比':'加入对比'}}</button>
        </article>
      </div>
      <div v-else-if="g.favOnly&&!g.favoriteCards.length" class="empty">
        <Heart/>
        {{g.saved.length?'当前图录未收录你收藏的文物，收藏记录已保留。':'暂无收藏，点选文物右上角的爱心即可收藏。'}}
        <button class="btn primary" @click="browse">探索馆藏</button>
      </div>
      <div v-else class="empty"><Search/>没有符合条件的藏品<button class="btn primary" @click="g.reset">清除筛选</button></div>
    </section>
  </main>
  <div class="tray" v-if="t.selected.length&&!settings">
    <div v-for="a in t.selected" :key="a.id" class="flex items-center gap-1">
      <img :src="a.cover" alt=""><span>{{titleOf(a)}}</span>
      <button :aria-label="'移除'+titleOf(a)" @click="t.state.compare.splice(t.state.compare.indexOf(a.id),1)"><X :size="14"/></button>
    </div>
    <button class="small-btn" @click="t.show('compare')"><Columns2 :size="16"/>查看对比 · {{t.selected.length}}</button>
  </div>
  <footer class="shell flex items-center justify-between"><span>国博拾珍 · 非官方课程设计</span><span>图文资料来自中国国家博物馆，具体出处见各件档案</span></footer>
  <button class="top" v-if="showTop&&!overlay" aria-label="返回顶部" @click="goTop"><ArrowUp :size="20"/></button>
  <dialog ref="dialog" @cancel.prevent="close" @click.self="close" aria-label="智能导览">
    <Guide :key="initial?.id" v-if="overlay==='guide'" :initial="initial" @close="close" @browse="browse"/>
    <div class="panel help-body" v-else-if="overlay==='help'">
      <div class="dialog-title"><h2>使用指南</h2><button class="icon" aria-label="关闭" @click="close"><X/></button></div>
      <h3><BookOpen/>探索馆藏</h3><p>可叠加朝代、材质、类别和关键词筛选。多个关键词用空格隔开。点进档案，切换整体与部位，查看细节讲解、原图和图文出处。爱心收藏保存在本机浏览器中。</p>
      <h3><Route/>安排本次参观</h3><p>从首页规划讲解顺序，打开档案就会记下足迹。点击已看完更新计划，也可探索关联、对比藏品，在本次参观中导出纪念卡。浏览进度只在当前标签页保留。</p>
      <h3><ScanLine/>用一张照片识宝</h3><p>可以拍全貌或局部。保留边缘或独特纹样，避开反光。仅检索本册 {{g.cards.length}} 件（套）藏品。明确匹配会打开档案。出现相似藏品时，可确认部位、只看整件或重新选择。没有匹配时请补拍。</p>
      <p v-if="g.status?.local_semantic">本机已启用跨角度比对。仅凭外观相似找到的藏品需要你核对展签后确认。</p>
      <p v-else-if="g.status">本机未启用跨角度比对。请尽量从和参考图相近的角度拍摄。</p>
      <p>默认在本机检索。保存百炼密钥后，遇到难以区分的藏品时，系统可将处理后的照片和馆藏图发送至 Qwen3-VL-Plus 自动比对。若已建好图像向量库，每次识图还会发送照片至百炼计算向量。云端调用可能产生费用。请勿上传含隐私的照片。</p>
      <h3><Landmark/>继续追问</h3><p>在档案中可切换整体和局部，针对当前部位提问。配置 DeepSeek 后，提问会发送已选照片或圈选图、问题、对话上下文和档案资料。若同时启用百炼文本检索，相关问题也会发往百炼。</p>
      <p>本地服务在内存中暂存照片和对话，关闭档案后清除，闲置约 30 分钟自动过期。导览仅供参考，请以馆方资料为准。</p>
      <button @click="open()" class="btn primary"><Camera :size="19"/>拍照识宝</button>
    </div>
  </dialog>
  <dialog ref="secondary" class="work-dialog" @cancel.prevent="t.show('')" @click.self="t.show('')" aria-label="参观工具">
    <Itinerary v-if="t.surface==='plan'||t.surface==='visit'" @open="open" @reset="reset" @browse="browse"/>
    <Graph v-if="t.surface==='graph'||returnGraph" v-show="t.surface==='graph'" @open="open"/>
    <Compare v-if="t.surface==='compare'"/>
    <Report v-if="t.surface==='report'" @browse="browse"/>
  </dialog>
</template>
