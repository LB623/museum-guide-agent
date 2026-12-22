<script setup lang="ts">
import type { HTMLAttributes } from "vue"
import { LoaderCircle } from "@lucide/vue"
import { cn } from "@/lib/utils"

const props = defineProps<{ class?: HTMLAttributes["class"] }>()
</script>

<template>
  <LoaderCircle
    data-slot="spinner"
    aria-hidden="true"
    :class="cn('animate-spin', props.class)"
  />
</template>
