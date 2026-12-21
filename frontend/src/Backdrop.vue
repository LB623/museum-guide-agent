<script setup lang="ts">
// Deterministic contour lines inspired by a hand-engraved landscape.
function ridge(seed:number,y:number,amp:number){
  let d='M-10 500 L-10 '+y
  for(let x=-10;x<=1610;x+=3){
    const t=x/100+seed
    const z= Math.cos(t*1.33)*.45+Math.sin(t*2.29)*.24+Math.sin(t*4.94)*.12+
      Math.cos(t*10.3)*.078+Math.sin(t*22.3)*.037+Math.sin(t*47.7)*.021
    const h=y+amp*z-125*Math.pow(Math.abs(x-800)/800,3)
    d+=' L'+x+' '+h.toFixed(1)
  }
  return d+'V500Z'
}
const ridges=[ridge(.6,353,88),ridge(3,380,67),ridge(4.8,406,70),ridge(1.3,430,48)]
</script>
<template>
<div class="stage absolute inset-0 overflow-hidden" aria-hidden="true">
  <svg class="absolute inset-0 w-full h-full" viewBox="0 0 1600 460" preserveAspectRatio="none">
    <defs>
      <linearGradient id="fade" x2="0" y2="1">
        <stop stop-color="#819784" stop-opacity=".4"/><stop offset="1" stop-color="#173734" stop-opacity=".1"/>
      </linearGradient>
      <filter id="paper"><feTurbulence type="fractalNoise" :baseFrequency="0.62" numOctaves="3" stitchTiles="stitch"/></filter>
      <filter id="mist"><feTurbulence type="fractalNoise" baseFrequency=".008 .022" numOctaves="5" seed="32"/><feColorMatrix type="saturate" values="0"/></filter>
    </defs>
    <rect width="100%" height="100%" filter="url(#mist)" style="mix-blend-mode:soft-light" opacity=".65"/>
    <g v-for="(r,i) in ridges" :key="r" :opacity=".5+i*.13">
      <path :d="r" :fill="i===0?'url(#fade)':['','#36514a','#1a3633','#102724'][i]" stroke="#d5b981" stroke-width=".55" />
      <use v-for="j in 8" :key="j" :href="'#ridge'+i" :transform="'translate(0 '+j*2+')'"/>
      <path :id="'ridge'+i" :d="r" fill="none" stroke="#d5b981" stroke-width=".4" opacity=".31"/>
    </g>
    <rect width="100%" height="100%" filter="url(#paper)" opacity=".17" style="mix-blend-mode:overlay"/>
  </svg>
  <div class="wash absolute inset-0"></div>
</div>
</template>
