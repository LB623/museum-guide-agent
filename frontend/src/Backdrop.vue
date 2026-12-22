<script setup lang="ts">
defineProps<{index:number}>()

// Two bundles of gilt thread follow the shoreline, fading into the painting.
function thread(n:number) {
  const t=n/18
  return `M-10 ${421+t*95} C175 ${556-t*46} 310 ${501+t*88} 524 ${556-t*32}
    S866 ${556-125*t} 994 ${559-t*10} S1280 ${611-63*t} 1450 ${465+t*103}`
}
</script>

<template>
  <div class="landscape" aria-hidden="true">
    <div class="painting" :style="{'--drift':index - 2}"></div>
    <div class="wash" :data-light="index"></div>
    <svg class="threads" viewBox="0 0 1440 600" preserveAspectRatio="none" fill="none">
      <defs>
        <linearGradient id="gilt" x2="1" y2="0">
          <stop stop-color="#f0c789"/>
          <stop offset=".19" stop-color="#ffdf93" stop-opacity=".32"/>
          <stop offset=".36" stop-color="#ffe5b4"/>
          <stop offset=".51" stop-color="#ffe1a2" stop-opacity="0"/>
          <stop offset=".85" stop-color="#dfc792" stop-opacity="0"/>
          <stop offset="1" stop-color="#fadc97"/>
        </linearGradient>
      </defs>
      <path v-for="n in 18" :key="n" :d="thread(n)" stroke="url(#gilt)" stroke-width=".75" :opacity="n%7===1?.8:.28"/>
    </svg>
  </div>
</template>

<style scoped>
.landscape,.wash,.painting,.threads{position:absolute;inset:0;pointer-events:none}
.landscape{overflow:clip;background:#092e2b}
.landscape::after{
  content:"";position:absolute;inset:0 0 auto;height:calc(var(--bar-height) + 3rem);
  background:linear-gradient(#0319176b,#0319174a 50%,transparent);
}
.painting{
  inset:0 -3% var(--lip);
  background:url(/mountains.webp) 70% center / max(100%,134svh) 100% no-repeat;
  transform:translateX(calc(var(--drift) * -.9%));
  transition:transform 1.15s var(--settle);
}
.wash{
  bottom:var(--lip);
  background:
    linear-gradient(180deg,#061f20e6,transparent 31%,transparent 70%,#092e2b),
    linear-gradient(94deg,#082e2bea 0%,#0b312ee6 15%,#0c3430bd 32%,#072c2b26 57%,transparent 72%);
}
.wash::after{
  content:"";position:absolute;inset:0;mix-blend-mode:soft-light;
  background-color:#2e726d;transition:background-color .85s ease;
}
.wash[data-light="1"]::after{background-color:#c07f49}
.wash[data-light="2"]::after{background-color:#a67251}
.wash[data-light="3"]::after{background-color:#bb7342}
.wash[data-light="4"]::after{background-color:#278a82}
.threads{width:100%;height:calc(100% - var(--lip));opacity:.73}
@container site (width <= max(42rem,min(96svh,70rem))){
  .landscape{background:#092e2b}
  .painting{width:205%;left:-94%;height:var(--horizon);background-size:100% 100%;mask-image:linear-gradient(#000 90%,transparent)}
  .wash{height:var(--horizon);background:linear-gradient(#051f20ed,transparent 47%,#082d2a22 66%,#092e2b)}
  .wash::after{mask-image:linear-gradient(#000 80%,transparent)}
  .threads{top:auto;bottom:var(--lip);width:155%;left:-18%;height:48%;opacity:.45}
}
@media(prefers-reduced-motion:no-preference){
  .painting{animation:unfold 1.45s var(--settle) both}
  @keyframes unfold{from{scale:1.045;opacity:.62}}
}
@media(prefers-reduced-motion:reduce){
  .painting{transform:none}
}
@media(prefers-contrast:more){
  .wash{background:#021e1bc9}
  .threads{display:none}
}
</style>
