import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  // Road-marking yellow: the one primary action on screen.
  primary:
    "bg-signal text-signal-ink shadow-raised hover:brightness-95 active:brightness-90 disabled:bg-sunken disabled:text-ink-muted disabled:shadow-none",
  secondary:
    "border border-rule bg-surface text-ink hover:bg-sunken disabled:text-ink-muted disabled:hover:bg-surface",
  ghost: "text-ink hover:bg-sunken disabled:text-ink-muted disabled:hover:bg-transparent",
  danger: "border border-rule bg-surface text-danger hover:bg-danger-soft disabled:text-ink-muted",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  icon?: ReactNode;
  block?: boolean;
}

export function Button({
  variant = "secondary",
  icon,
  block = false,
  className = "",
  type = "button",
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-md px-4 text-base font-semibold transition-[background-color,filter,color] duration-(--duration-fast) ease-(--ease-standard) disabled:cursor-not-allowed ${VARIANTS[variant]} ${block ? "w-full" : ""} ${className}`}
      {...rest}
    >
      {icon}
      {children}
    </button>
  );
}
