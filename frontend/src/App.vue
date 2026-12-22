<script setup lang="ts">
import {Button} from '@/components/ui/button'
import {Input} from '@/components/ui/input'
import {NativeSelect} from '@/components/ui/native-select'
import {Spinner} from '@/components/ui/spinner'
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {Settings as SettingsIcon, Columns2, Route, SlidersHorizontal, Check} from '@lucide/vue'
import ModelSettings from './Settings.vue'
import {Camera, Search, ChevronDown, X, Heart, CircleHelp, ScanLine, Landmark, BookOpen, ArrowUp} from '@lucide/vue'
import {useGallery, type Card} from './store'
import Showcase from './Showcase.vue'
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
const index=ref(0)
const expanded=ref(false)
const chips=ref<HTMLElement>()
const filterCount=computed(()=>Number(!!g.dynasty)+Number(!!g.material))
const motion=matchMedia('(prefers-reduced-motion: reduce)')
function resetFilters(){
  g.reset()
  chips.value?.scrollTo({left:0,behavior:motion.matches?'instant':'smooth'})
}
function selectCategory(category:string, event:MouseEvent){
  g.category=category
  const button=event.currentTarget as HTMLButtonElement
  button.scrollIntoView({block:'nearest',inline:'nearest',behavior:motion.matches?'instant':'smooth'})
}
const overlay=ref<'guide'|'help'|null>(null), initial=ref<Card>()
const dialog=ref<HTMLDialogElement>()
const gallery=ref<HTMLElement>(), showTop=ref(false)

function switchPage(saved=false){
  leaveSettings()
  g.favOnly=saved;expanded.value=false;resetFilters()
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
function goTop(){window.scrollTo({top:0,behavior:motion.matches?'instant':'smooth'})}
function browse(){returnGraph.value=false;t.show('');close();switchPage();nextTick(()=>gallery.value?.scrollIntoView({behavior:motion.matches?'instant':'smooth'}))}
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
function trackScroll(){showTop.value=scrollY>650}
onMounted(()=>{
  g.load()
  window.addEventListener('hashchange',syncPage)
  window.addEventListener('scroll',trackScroll,{passive:true})
})
onUnmounted(()=>{
  window.removeEventListener('hashchange',syncPage)
  window.removeEventListener('scroll',trackScroll)
})
</script>

<template>
  <header class="topbar">
    <div class="shell navbar">
      <Button variant="plain" class="brand" @click="switchPage()" aria-label="国博拾珍首页">
        <img src="/mark.svg" alt="" width="40" height="40"><b>国博拾珍</b>
      </Button>
      <nav aria-label="主导航">
        <Button variant="plain" :aria-current="!settings&&!g.favOnly?'page':undefined" @click="switchPage()"><Landmark/>馆藏探索</Button>
        <Button variant="plain" @click="open()"><ScanLine/>识图导览</Button>
        <Button variant="plain" :aria-current="!settings&&g.favOnly?'page':undefined" @click="switchPage(true)"><Heart/>我的收藏</Button>
        <Button variant="plain" @click="t.show('visit')"><Route/>本次参观<small v-if="t.visited.length">{{t.visited.length}}</small></Button>
      </nav>
      <div class="page-tools">
        <Button variant="plain" class="help" @click="overlay='help'" aria-label="使用指南" title="使用指南"><CircleHelp/><span>使用指南</span></Button>
        <a class="settings-link" href="#/settings" aria-label="模型设置" title="模型设置" :aria-current="settings?'page':undefined"><SettingsIcon/></a>
      </div>
    </div>
  </header>
  <ModelSettings v-if="settings" @back="switchPage()"/>
  <main v-else :key="g.favOnly?'saved':'collection'">
    <Showcase v-if="!g.favOnly" v-model="index" :cards="g.cards" :scheduled="scheduled" @open="open" @plan="t.show(scheduled?'visit':'plan')"/>
    <section ref="gallery" class="shell catalogue" aria-labelledby="catalog-title">
      <div class="heading">
        <div class="title-group">
          <h2 id="catalog-title">{{g.favOnly?'我的收藏':'馆藏图录'}}</h2>
          <span aria-live="polite">{{g.status?.mode==='demo'?'精简导览 · ':''}}{{g.shown.length}} 件（套）</span>
          <Button variant="plain" class="clear-filter" v-if="g.filtering" @click="resetFilters">重置</Button>
        </div>
        <div class="tools" :class="{expanded}">
          <label class="search">
            <Search :size="18"/><Input variant="inline" type="search" v-model="g.query" placeholder="搜索文物、部位或纹饰" aria-label="搜索文物名称、别名、部位或纹饰"/>
          </label>
          <Button variant="plain" class="filters" :aria-expanded="expanded" aria-controls="selectors" @click="expanded=!expanded">
            <SlidersHorizontal :size="17"/>筛选<span v-if="filterCount">{{filterCount}}</span>
          </Button>
          <div class="selectors" id="selectors">
            <label class="select" :class="{chosen:g.dynasty}"><NativeSelect variant="inline" v-model="g.dynasty" aria-label="按朝代筛选"><option value="">全部朝代</option><option v-for="d in g.dynasties" :key="d">{{d}}</option></NativeSelect><ChevronDown :size="16"/></label>
            <label class="select" :class="{chosen:g.material}"><NativeSelect variant="inline" v-model="g.material" aria-label="按材质筛选"><option value="">全部材质</option><option v-for="m in g.materials" :key="m">{{m}}</option></NativeSelect><ChevronDown :size="16"/></label>
          </div>
        </div>
      </div>
      <div v-if="g.cards.length" ref="chips" class="chips" role="group" aria-label="按类别筛选">
        <Button variant="plain" v-for="c in ['',...g.categories]" :key="c" :aria-pressed="g.category===c" @click="selectCategory(c,$event)">{{c||'全部'}}</Button>
      </div>
      <div v-if="g.waiting&&!g.cards.length" class="empty"><Spinner/>正在打开馆藏</div>
      <div v-else-if="g.loadError" class="empty">{{g.loadError}}<Button @click="g.cards.length?g.search():g.load()">重新加载</Button></div>
      <TransitionGroup name="result" tag="div" class="cards" v-else-if="g.shown.length">
        <article v-for="item in g.shown" :key="item.id" :data-artifact="item.id" class="relative">
          <Button variant="plain" class="card-link w-full text-left" @click="open(item)">
            <div class="picture">
              <img :src="item.cover" alt="" decoding="async" loading="lazy">
            </div>
            <div class="card-info">
              <h3>{{item.name}}</h3>
              <p>{{item.dynasty}} <span>·</span> {{item.category}}<span>·</span>{{item.part_count}} 处细节</p>
            </div>
          </Button>
          <Button variant="plain" class="favorite" :class="{saved:g.saved.includes(item.id)}" :aria-pressed="g.saved.includes(item.id)" :aria-label="(g.saved.includes(item.id)?'取消收藏':'收藏')+item.name" @click="g.toggle(item.id)"><Heart/></Button>
          <Button variant="plain" class="card-compare" :aria-label="(t.state.compare.includes(item.id)?'查看对比':'加入对比')+item.name" :aria-pressed="t.state.compare.includes(item.id)" @click="t.add(item.id)"
            :title="t.state.compare.includes(item.id)?'查看对比':'加入对比'">
            <Check v-if="t.state.compare.includes(item.id)" :size="16"/><Columns2 v-else :size="16"/>
            <span>{{t.state.compare.includes(item.id)?'已加入对比':'加入对比'}}</span>
          </Button>
        </article>
      </TransitionGroup>
      <div v-else-if="g.favOnly&&!g.favoriteCards.length" class="empty">
        <Heart/>
        {{g.saved.length?'当前图录未收录你收藏的文物，收藏记录已保留。':'暂无收藏，点选文物右上角的爱心即可收藏。'}}
        <Button @click="browse">探索馆藏</Button>
      </div>
      <div v-else class="empty"><Search/>没有符合条件的藏品<Button @click="resetFilters">清除筛选</Button></div>
    </section>
  </main>
  <Transition name="float">
  <div class="tray" role="region" aria-label="已选对比文物" v-if="t.selected.length&&!settings">
    <div v-for="a in t.selected" :key="a.id" class="flex items-center gap-1">
      <img :src="a.cover" alt=""><span>{{titleOf(a)}}</span>
      <Button variant="plain" :aria-label="'移除'+titleOf(a)" @click="t.state.compare.splice(t.state.compare.indexOf(a.id),1)"><X :size="14"/></Button>
    </div>
    <Button variant="outline" size="sm" @click="t.show('compare')"><Columns2 :size="16"/>查看对比 · {{t.selected.length}}</Button>
  </div>
  </Transition>
  <footer class="shell flex items-center justify-between"><span>国博拾珍 · 非官方课程设计</span><span>图文资料来自中国国家博物馆，具体出处见各件档案</span></footer>
  <Transition name="float"><Button variant="ghost" size="icon" class="top" title="返回顶部" v-if="showTop&&!overlay&&!t.surface" aria-label="返回顶部" @click="goTop"><ArrowUp :size="20"/></Button></Transition>
  <dialog ref="dialog" @cancel.prevent="close" @click.self="close" aria-label="智能导览">
    <Guide :key="initial?.id" v-if="overlay==='guide'" :initial="initial" @close="close" @browse="browse"/>
    <div class="panel help-body" v-else-if="overlay==='help'">
      <div class="dialog-title"><h2>使用指南</h2><Button variant="ghost" size="icon" aria-label="关闭" @click="close"><X/></Button></div>
      <h3><BookOpen/>探索馆藏</h3><p>可叠加朝代、材质、类别和关键词筛选。多个关键词用空格隔开。点进档案，切换整体与部位，查看细节讲解、原图和图文出处。爱心收藏保存在本机浏览器中。</p>
      <h3><Route/>安排本次参观</h3><p>从首页规划讲解顺序，打开档案就会记下足迹。点击已看完更新计划，也可探索关联、对比藏品，在本次参观中导出纪念卡。浏览进度只在当前标签页保留。</p>
      <h3><ScanLine/>用一张照片识宝</h3><p>可以拍全貌或局部。保留边缘或独特纹样，避开反光。仅检索本册 {{g.cards.length}} 件（套）藏品。明确匹配会打开档案。出现相似藏品时，可确认部位、只看整件或重新选择。没有匹配时请补拍。</p>
      <p v-if="g.status?.local_semantic">本机已启用跨角度比对。仅凭外观相似找到的藏品需要你核对展签后确认。</p>
      <p v-else-if="g.status">本机未启用跨角度比对。请尽量从和参考图相近的角度拍摄。</p>
      <p>默认在本机检索。保存百炼密钥后，遇到难以区分的藏品时，系统可将处理后的照片和馆藏图发送至 Qwen3-VL-Plus 自动比对。若已建好图像向量库，每次识图还会发送照片至百炼计算向量。云端调用可能产生费用。请勿上传含隐私的照片。</p>
      <h3><Landmark/>继续追问</h3><p>在档案中可切换整体和局部，针对当前部位提问。配置 DeepSeek 后，提问会发送已选照片或圈选图、问题、对话上下文和档案资料。若同时启用百炼文本检索，相关问题也会发往百炼。</p>
      <p>本地服务在内存中暂存照片和对话，关闭档案后清除，闲置约 30 分钟自动过期。导览仅供参考，请以馆方资料为准。</p>
      <Button @click="open()"><Camera :size="19"/>拍照识宝</Button>
    </div>
  </dialog>
  <dialog ref="secondary" class="work-dialog" @cancel.prevent="t.show('')" @click.self="t.show('')" aria-label="参观工具">
    <Itinerary v-if="t.surface==='plan'||t.surface==='visit'" @open="open" @reset="reset" @browse="browse"/>
    <Graph v-if="t.surface==='graph'||returnGraph" v-show="t.surface==='graph'" @open="open"/>
    <Compare v-if="t.surface==='compare'"/>
    <Report v-if="t.surface==='report'" @browse="browse"/>
  </dialog>
</template>
