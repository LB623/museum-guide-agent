import type { VariantProps } from "class-variance-authority"
import { cva } from "class-variance-authority"

export { default as Button } from "./Button.vue"

export const buttonVariants = cva(
  "disabled:opacity-50 [&_svg]:pointer-events-none aria-invalid:outline-destructive",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground enabled:hover:bg-primary-hover",
        secondary: "bg-secondary text-secondary-foreground enabled:hover:bg-border",
        destructive: "bg-destructive text-destructive-foreground enabled:hover:bg-destructive/90",
        outline: "border border-border bg-card text-primary enabled:hover:bg-accent aria-pressed:bg-primary aria-pressed:text-primary-foreground aria-pressed:border-primary",
        ghost: "text-muted-foreground enabled:hover:bg-accent enabled:hover:text-accent-foreground",
        link: "link",
        // The gallery stage, navigation, and graph nodes control their own layout.
        plain: "",
      },
      size: {
        default: "",
        sm: "small-btn inline-flex items-center justify-center rounded-full min-h-[2.35rem] px-[.8rem] py-[.38rem] gap-[.36rem] text-[.845rem] leading-[1.45] font-medium",
        icon: "icon inline-flex shrink-0 items-center justify-center rounded-full size-10 [&_svg]:max-w-[1.3rem]",
      },
    },
    compoundVariants: [
      {
        variant: ["default", "secondary", "destructive", "outline", "ghost"],
        size: "default",
        class: "btn inline-flex shrink-0 items-center justify-center rounded-full min-h-[2.8rem] px-[1.45rem] py-[.55rem] gap-[.55rem] text-[.94rem] leading-[1.45] font-[550]",
      },
    ],
    defaultVariants: { variant: "default", size: "default" },
  },
)

export type ButtonVariants = VariantProps<typeof buttonVariants>
