<script setup lang="ts">
import type { HTMLAttributes, InputHTMLAttributes } from "vue"
import { cn } from "@/lib/utils"

const props = defineProps<{
  type?: InputHTMLAttributes["type"]
  variant?: "default" | "inline"
  class?: HTMLAttributes["class"]
}>()

const model = defineModel<string | number>()
</script>

<template>
  <input
    v-model="model"
    :type="type"
    data-slot="input"
    :class="cn(
      'min-w-0 text-foreground placeholder:text-muted-foreground aria-invalid:border-destructive',
      variant !== 'inline' && 'field',
      props.class,
    )"
  >
</template>
