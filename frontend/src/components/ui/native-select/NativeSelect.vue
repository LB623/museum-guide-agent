<script setup lang="ts">
import type { HTMLAttributes } from "vue"
import { cn } from "@/lib/utils"

const props = defineProps<{
  variant?: "default" | "inline"
  class?: HTMLAttributes["class"]
  onPick?: (value: string) => void
}>()

// Keep native option values intact, including the itinerary's array-valued themes.
const model = defineModel<string | string[]>({ default: "" })

// Action menus return to the placeholder so the same action can be chosen again.
function pick(event: Event) {
  if (!props.onPick) return
  const select = event.currentTarget as HTMLSelectElement
  const value = select.value
  select.value = ""
  model.value = ""
  props.onPick(value)
}
</script>

<template>
  <select
    v-model="model"
    @change="pick"
    data-slot="native-select"
    :class="cn(
      'min-w-0 aria-invalid:border-destructive',
      variant !== 'inline' && 'field',
      props.class,
    )"
  >
    <slot />
  </select>
</template>
