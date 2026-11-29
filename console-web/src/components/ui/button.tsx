import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        // Dégradé de l'application mobile (indigo → violet) ; texte blanc en clair comme en sombre
        primary:
          "bg-linear-to-r from-brand-800 via-brand-600 to-violet-600 text-white shadow-sm shadow-brand-900/20 hover:brightness-110",
        outline: "border border-border bg-surface text-foreground hover:bg-surface-muted",
        ghost: "hover:bg-surface-muted text-foreground",
        subtle: "bg-accent text-primary hover:opacity-90",
      },
      size: {
        sm: "h-8 px-3",
        md: "h-10 px-4",
        icon: "size-9",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export type ButtonProps = ComponentProps<"button"> & VariantProps<typeof buttonVariants> & { asChild?: boolean };

export function Button({ className, variant, size, asChild, ...props }: ButtonProps) {
  const Comp = asChild ? Slot : "button";
  return <Comp data-variant={variant ?? "primary"} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
}
