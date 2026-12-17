import { AlertCircle, CheckCircle2, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

type AlertVariant = "info" | "success" | "warning" | "error";

interface AlertProps {
  variant?: AlertVariant;
  title?: string;
  children: ReactNode;
  className?: string;
}

const STYLES: Record<AlertVariant, { box: string; icon: typeof Info }> = {
  info: {
    box: "border-slate-200 bg-slate-50 text-slate-800",
    icon: Info,
  },
  success: {
    box: "border-emerald-200 bg-emerald-50 text-emerald-950",
    icon: CheckCircle2,
  },
  warning: {
    box: "border-amber-200 bg-amber-50 text-amber-950",
    icon: TriangleAlert,
  },
  error: {
    box: "border-rose-200 bg-rose-50 text-rose-950",
    icon: AlertCircle,
  },
};

export function Alert({ variant = "info", title, children, className }: AlertProps) {
  const cfg = STYLES[variant];
  const Icon = cfg.icon;
  return (
    <div
      role="status"
      className={cn(
        "flex items-start gap-3 rounded-xl border p-4 text-sm leading-relaxed",
        cfg.box,
        className,
      )}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold mb-0.5">{title}</p>}
        <div>{children}</div>
      </div>
    </div>
  );
}
