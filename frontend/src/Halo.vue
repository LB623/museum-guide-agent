<template>
<svg class="halo" aria-hidden="true" viewBox="-260 -260 520 520" fill="none" stroke="currentColor">
  <circle r="243" stroke-width=".55"/><circle r="239" stroke-width=".8"/>
  <circle r="209" stroke-width="1"/><circle r="205" stroke-width=".55"/>
  <circle r="182" stroke-width=".45" opacity=".65"/>
  <g stroke-width="1.25" opacity=".88">
    <g v-for="n in 48" :transform="'rotate('+n*7.5+')'" :key="n">
      <path d="M-14 -211V-235H11V-216H-9V-230H6V-221H-4V-226H2 M15 -235V-212H-11"/>
    </g>
  </g>
  <g v-for="n in 12" :key="n" :transform="'rotate('+n*30+')'">
    <path d="M0 -247l4 4 -4 4 -4 -4Z" fill="currentColor" stroke="none"/>
    <path d="M0 -204l6 6 -6 6 -6 -6Z" stroke-width=".8"/>
  </g>
</svg>
</template>
