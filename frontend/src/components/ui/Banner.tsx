import { CircleAlert, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";

type Tone = "info" | "warn" | "danger";

const TONES: Record<Tone, { box: string; icon: ReactNode; role: "status" | "alert" }> = {
  info: {
    box: "border-rule bg-surface text-ink",
    icon: <Info aria-hidden size={18} className="text-ink-muted" />,
    role: "status",
  },
  warn: {
    box: "border-warn/40 bg-warn-soft text-ink",
    icon: <TriangleAlert aria-hidden size={18} className="text-warn" />,
    role: "status",
  },
  danger: {
    box: "border-danger/40 bg-danger-soft text-ink",
    icon: <CircleAlert aria-hidden size={18} className="text-danger" />,
    role: "alert",
  },
};

interface BannerProps {
  tone?: Tone;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}

/** Inline message with an icon and words, so state is never shown by colour alone. */
export function Banner({ tone = "info", title, children, action }: BannerProps) {
  const style = TONES[tone];
  return (
    <div role={style.role} className={`flex items-start gap-3 rounded-md border p-3 ${style.box}`}>
      <span className="mt-0.5 shrink-0">{style.icon}</span>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold">{title}</p>
        {children && <div className="mt-0.5 text-sm text-ink-muted">{children}</div>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
