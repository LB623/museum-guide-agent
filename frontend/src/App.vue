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
import CategoryStrip from './CategoryStrip.vue'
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
const chips=ref<InstanceType<typeof CategoryStrip>>()
const filterCount=computed(()=>Number(!!g.dynasty)+Number(!!g.material))
const motion=matchMedia('(prefers-reduced-motion: reduce)')
function resetFilters(){
  g.reset()
  chips.value?.reset()
}
const overlay=ref<'guide'|'help'|null>(null), initial=ref<Card>()
const dialog=ref<HTMLDialogElement>()
const gallery=ref<HTMLElement>(), showTop=ref(false), scrolled=ref(false)
const featured=computed(()=>!settings.value&&!g.favOnly&&!!(g.cards.length||g.waiting))
const onStage=computed(()=>featured.value&&!scrolled.value)
const prologue=ref<HTMLElement>()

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
function enterCatalogue(){
  gallery.value?.focus({preventScroll:true})
  gallery.value?.scrollIntoView({behavior:motion.matches?'instant':'smooth'})
}
function browse(){returnGraph.value=false;t.show('');close();switchPage();nextTick(enterCatalogue)}
watch(overlay,async v=>{
  if(v){await nextTick();dialog.value?.showModal()}else dialog.value?.close()
})
watch(()=>t.surface,async v=>{
  if(!v){secondary.value?.close();return}
  await nextTick()
  if(!secondary.value?.open)secondary.value?.showModal()
  secondary.value?.scrollTo(0,0)
})
watch(()=>!!overlay.value||!!t.surface,locked=>{
  const root=document.documentElement
  // Compensate only for a real scrollbar, never reserve a blank edge on a touch screen.
  root.style.paddingRight=locked?(innerWidth-root.clientWidth)+'px':''
  document.body.classList.toggle('locked',locked)
})
let coverEnd=0
function trackScroll(){
  scrolled.value=scrollY>(coverEnd||20)
  showTop.value=scrollY>Math.max(650,coverEnd)
}
// Only pin a stage that fits. Oversized text and landscape phones need natural scrolling.
const stageSize=new ResizeObserver(measureStage)
function measureStage(){
  const reel=prologue.value,hero=reel?.firstElementChild as HTMLElement|undefined
  reel?.classList.toggle('oversize',!!hero&&hero.offsetHeight>innerHeight+2)
  coverEnd=hero&&getComputedStyle(hero).position==='sticky'&&gallery.value
    ?gallery.value.offsetTop-parseFloat(getComputedStyle(hero).paddingTop)*1.6:0
  trackScroll()
}
watch(prologue,reel=>{
  stageSize.disconnect()
  if(reel?.firstElementChild)stageSize.observe(reel.firstElementChild)
  measureStage()
},{flush:'post'})
function followFocus(event:FocusEvent){
  // Tab can reach the carousel while the catalogue covers it, and vice versa.
  const target=event.target as HTMLElement
  if(!coverEnd||!target.matches(':focus-visible')||target===gallery.value)return
  if(prologue.value?.contains(target)){
    // Keep a visible artwork in place when focus returns from its archive.
    if(getComputedStyle(target).pointerEvents==='none')requestAnimationFrame(()=>{
      if(document.activeElement===target)window.scrollTo({top:0,behavior:'instant'})
    })
  }else if(scrollY<coverEnd&&target.closest('.heading')){
    // Reveal results when entering search or filters, never when a dialog returns focus to a card.
    gallery.value?.scrollIntoView({behavior:event.relatedTarget?'instant':'smooth'})
  }
}
onMounted(()=>{
  g.load()
  measureStage()
  window.addEventListener('resize',measureStage)
  motion.addEventListener('change',measureStage)
  window.addEventListener('hashchange',syncPage)
  window.addEventListener('scroll',trackScroll,{passive:true})
})
onUnmounted(()=>{
  stageSize.disconnect()
  window.removeEventListener('resize',measureStage)
  motion.removeEventListener('change',measureStage)
  window.removeEventListener('hashchange',syncPage)
  window.removeEventListener('scroll',trackScroll)
})
</script>

<template>
  <header class="topbar" :class="{overlook:onStage,raised:scrolled}">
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
  <main v-else :key="g.favOnly?'saved':'collection'" :class="{'saved-page':g.favOnly}" @focusin="followFocus">
    <div v-if="featured" class="prologue" ref="prologue">
      <Showcase v-model="index" :cards="g.cards" :scheduled="scheduled" @open="open" @plan="t.show(scheduled?'visit':'plan')" @browse="enterCatalogue"/>
    </div>
    <section ref="gallery" tabindex="-1" class="shell catalogue" aria-labelledby="catalog-title">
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
          <div class="selectors" id="selectors"><div class="select-row">
            <label class="select" :class="{chosen:g.dynasty}"><NativeSelect variant="inline" v-model="g.dynasty" aria-label="按朝代筛选"><option value="">全部朝代</option><option v-for="d in g.dynasties" :key="d">{{d}}</option></NativeSelect><ChevronDown :size="16"/></label>
            <label class="select" :class="{chosen:g.material}"><NativeSelect variant="inline" v-model="g.material" aria-label="按材质筛选"><option value="">全部材质</option><option v-for="m in g.materials" :key="m">{{m}}</option></NativeSelect><ChevronDown :size="16"/></label>
          </div></div>
        </div>
      </div>
      <CategoryStrip v-if="g.cards.length" ref="chips" v-model="g.category" :categories="g.categories"/>
      <div v-if="g.waiting&&!g.cards.length" class="empty"><Spinner/>正在打开馆藏</div>
      <div v-else-if="g.loadError" class="empty">{{g.loadError}}<Button @click="g.cards.length?g.search():g.load()">重新加载</Button></div>
      <TransitionGroup name="result" tag="div" class="cards" v-else-if="g.shown.length" :aria-busy="g.waiting">
        <article v-for="item in g.shown" :key="item.id" :data-artifact="item.id" class="relative">
          <Button variant="plain" class="card-link w-full text-left" @click="open(item)">
            <div class="picture">
              <img :src="item.preview" alt="" decoding="async" loading="lazy" @load="($event.target as HTMLImageElement).classList.add('loaded')">
            </div>
            <div class="card-info">
              <h3>{{item.name}}</h3>
              <p>{{item.dynasty}} <span>·</span> {{item.category}}</p>
              <span class="part-count">{{item.part_count}} 处细节</span>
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
      <div v-else-if="g.favOnly&&!g.favoriteCards.length" class="empty collection-empty">
        <Heart/>
        <h3>暂无收藏</h3>
        <p>{{g.saved.length?'当前图录未收录你收藏的文物，收藏记录已保留。':'点一下文物右上角的爱心，就能在这里找到它。'}}</p>
        <Button @click="browse">探索馆藏</Button>
      </div>
      <div v-else class="empty collection-empty">
        <Search/><h3>没有符合条件的藏品</h3>
        <p>试试更短的关键词，或少选一个筛选条件。</p>
        <Button @click="resetFilters">清除筛选</Button>
      </div>
    </section>
  </main>
  <Transition name="float">
  <div class="tray" role="region" aria-label="已选对比文物" v-if="t.selected.length&&!settings">
    <div v-for="a in t.selected" :key="a.id" class="flex items-center gap-1">
      <img :src="a.preview" alt=""><span>{{titleOf(a)}}</span>
      <Button variant="plain" :aria-label="'移除'+titleOf(a)" @click="t.state.compare.splice(t.state.compare.indexOf(a.id),1)"><X :size="14"/></Button>
    </div>
    <Button variant="outline" size="sm" @click="t.show('compare')"><Columns2 :size="16"/>查看对比 · {{t.selected.length}}</Button>
  </div>
  </Transition>
  <footer class="shell flex items-center justify-between"><span>国博拾珍 · 非官方课程设计</span><span>图文资料来自中国国家博物馆，具体出处见各件档案</span></footer>
  <Transition name="float"><Button variant="ghost" size="icon" class="top" title="返回顶部" v-if="showTop&&!overlay&&!t.surface" aria-label="返回顶部" @click="goTop"><ArrowUp :size="20"/></Button></Transition>
  <dialog ref="dialog" :inert="!overlay" :aria-hidden="!overlay" @cancel.prevent="close" @click.self="close" :aria-label="overlay==='help'?'使用指南':'智能导览'">
    <Transition name="dismiss"><div v-if="overlay">
      <Guide :key="initial?.id" v-if="overlay==='guide'" :initial="initial" @close="close" @browse="browse"/>
      <div class="panel help-body" v-else-if="overlay==='help'">
        <div class="dialog-title"><h2>使用指南</h2><Button variant="ghost" size="icon" aria-label="关闭" @click="close"><X/></Button></div>
        <h3><BookOpen/>探索馆藏</h3>
        <p>可以同时按朝代、材质和类别筛选，多个关键词用空格隔开。打开档案，点缩略图或用左右方向键切换细节，查看讲解、原图和出处。点爱心即可收藏，记录保存在本机浏览器里。</p>
        <h3><Route/>安排本次参观</h3>
        <p>告诉导览你想看什么、有几分钟，就能规划顺序。打开档案会留下足迹，点「已看完」更新进度。你还可以对比藏品、探索关联，在「本次参观」里导出纪念卡。参观进度仅在当前标签页保留。</p>
        <h3><ScanLine/>用一张照片识宝</h3>
        <p>拍全貌或局部都可以。保留边缘或独特纹样，避开反光。识图范围为本册的 {{g.cards.length}} 件（套）藏品。匹配成功后会打开档案。遇到相似藏品，可确认部位、只看整件或重新选择。没有匹配时请补拍。</p>
        <p v-if="g.status?.local_semantic">本机已启用跨角度比对。仅凭外观相似找到的藏品需要你核对展签后确认。</p>
        <p v-else-if="g.status">本机未启用跨角度比对。请尽量从和参考图相近的角度拍摄。</p>
        <h3><Landmark/>对着细节提问</h3>
        <p>在档案里选中部位就能追问。也可以点「圈选提问」，依次点选两个对角，或用方向键移动光标、按两次回车确定范围。圈选问答需要配置 DeepSeek。导览仅供参考，请以馆方资料为准。</p>
        <aside class="help-privacy">
          <strong>照片与对话</strong>
          <p>本地服务在内存中暂存照片和对话，关闭档案后清除，闲置约 30 分钟自动过期。云端调用可能产生费用，请勿上传含隐私的照片。</p>
          <details>
            <summary>哪些内容会发送到云端？</summary>
            <p>默认在本机检索。保存百炼密钥后，遇到难以区分的藏品时，系统可将处理后的照片和馆藏图发送至 Qwen3-VL-Plus 自动比对。若已建好图像向量库，识图还会发送照片至百炼计算向量。勾选「本次仅本机」后，本次识图和单件问答都在本机完成。</p>
            <p>在线提问会发送问题、对话上下文和档案资料到 DeepSeek。选中「我的照片」后，需单独勾选才能发送实拍图。切换图片会清除此授权。圈选提问会发送对应图片和选区。若启用百炼文本检索，相关问题也可能发往百炼。</p>
          </details>
        </aside>
        <Button @click="open()"><Camera :size="19"/>拍照识宝</Button>
      </div>
    </div></Transition>
  </dialog>
  <dialog ref="secondary" class="work-dialog" :inert="!t.surface" :aria-hidden="!t.surface" @cancel.prevent="t.show('')" @click.self="t.show('')" aria-label="参观工具">
    <Transition name="dismiss"><div v-if="t.surface||returnGraph">
      <Itinerary v-if="t.surface==='plan'||t.surface==='visit'" @open="open" @reset="reset" @browse="browse"/>
      <Graph v-if="t.surface==='graph'||returnGraph" v-show="t.surface==='graph'" @open="open"/>
      <Compare v-if="t.surface==='compare'"/>
      <Report v-if="t.surface==='report'" @browse="browse"/>
    </div></Transition>
  </dialog>
</template>
