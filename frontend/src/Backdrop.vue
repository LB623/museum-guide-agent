<script setup lang="ts">
// Each ridge is drawn once. Nearer layers sit lower and rise toward the right edge.
function ridge(phase:number, base:number) {
  let path='M0 460'
  for(let x=0;x<=1440;x+=2){
    const t=x/105+phase
    const edge=Math.pow(Math.abs(x-920)/520,1.7)
    const detail=40*Math.sin(t)+12*Math.sin(2.7*t)+7*Math.sin(5.1*t)+
      4*Math.cos(12*t)+2.1*Math.sin(27*t)+1.6*Math.sin(51*t)+Math.sin(97*t)
    const y=base+detail-Math.min(edge,1.1)*(x<920?12:127)
    path+='L'+x+' '+y.toFixed(1)
  }
  return path+'V460Z'
}
const layers=[ridge(1,278),ridge(5,330),ridge(3,370),ridge(6.4,418)]
// Interpolating the control points forms fine, crossing gold filaments.
function thread(n:number) {
  const t=n/30
  return `M-5 ${320-t*86} C180 ${403+t*35} 300 ${441-t*93} 520 ${395+70*t}
    S840 ${246+234*t} 1080 ${328+48*t} S1350 ${363-80*t} 1445 ${183-87*t}`
}
</script>

<template>
  <svg class="landscape" aria-hidden="true" viewBox="0 0 1440 460" preserveAspectRatio="none">
    <defs>
      <linearGradient id="gilt" x2="1" y2=".03">
        <stop stop-color="#f0c789" stop-opacity=".8"/>
        <stop offset=".15" stop-color="#e3c790" stop-opacity=".16"/>
        <stop offset=".38" stop-color="#ffe4a8" stop-opacity=".96"/>
        <stop offset=".55" stop-color="#c6aa70" stop-opacity=".36"/>
        <stop offset=".75" stop-color="#ffedc5" stop-opacity=".12"/>
        <stop offset="1" stop-color="#fadc97"/>
      </linearGradient>
      <linearGradient id="slope" x1="0" y1="0" x2=".15" y2="1">
        <stop stop-color="#91ac97" stop-opacity=".63"/>
        <stop offset=".55" stop-color="#264a42" stop-opacity=".48"/>
        <stop offset="1" stop-color="#173b37" stop-opacity="0"/>
      </linearGradient>
      <filter id="mist" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency=".006 .017" numOctaves="4" seed="31"/>
        <feColorMatrix type="saturate" values="0"/>
      </filter>
      <filter id="grain" x="0" y="0" width="100%" height="100%">
        <feTurbulence type="fractalNoise" baseFrequency=".58" numOctaves="2" seed="7"/>
      </filter>
    </defs>
    <g>
      <path v-for="(d,i) in layers" :key="i" :d="d" :fill="['url(#slope)','#254c44','#163b37','#0b2926'][i]" :opacity=".54+i*.13"/>
    </g>
    <rect width="100%" height="100%" filter="url(#mist)" style="mix-blend-mode:soft-light" opacity=".42"/>
    <rect width="100%" height="100%" filter="url(#grain)" style="mix-blend-mode:overlay" opacity=".14"/>
    <g fill="none" stroke="url(#gilt)" stroke-width=".7">
      <path v-for="n in 30" :key="n" :d="thread(n)" :opacity="n%10===1?.8:.35"/>
    </g>
  </svg>
</template>

<style scoped>
.landscape{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;mask-image:linear-gradient(107deg,#0008,#0002 24%,#000 57%)}
@container site (max-width:42rem){
  .landscape{width:175%;height:68%;left:-60%;mask-image:linear-gradient(#000 65%,transparent)}
}
</style>
