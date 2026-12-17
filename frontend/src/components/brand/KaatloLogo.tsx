import { cn } from "@/lib/utils";

interface KaatloLogoProps {
  variant?: "dark" | "light";
  size?: "sm" | "md" | "lg";
  showTagline?: boolean;
  className?: string;
}

export function KaatloLogo({
  variant = "dark",
  size = "md",
  showTagline = false,
  className,
}: KaatloLogoProps) {
  const iconSizes = {
    sm: "h-7 w-7",
    md: "h-8 w-8",
    lg: "h-10 w-10",
  };
  const textSizes = {
    sm: "text-lg",
    md: "text-xl",
    lg: "text-2xl",
  };

  const textColor = variant === "light" ? "text-white" : "text-[#0B132B]";
  const subColor = variant === "light" ? "text-slate-300" : "text-slate-500";

  return (
    <span className={cn("inline-flex items-center gap-2.5 select-none", className)}>
      <svg
        viewBox="0 0 40 40"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn(iconSizes[size], "shrink-0")}
        aria-hidden="true"
      >
        <rect
          width="40"
          height="40"
          rx="10"
          fill={variant === "light" ? "#162040" : "#0B132B"}
        />
        {/* 9:16 vertical clip frame */}
        <rect
          x="13"
          y="7"
          width="14"
          height="26"
          rx="3"
          stroke="#14B8A6"
          strokeWidth="2.2"
        />
        {/* Clean thought-boundary bracket cut lines */}
        <path
          d="M8 14H11M8 26H11M29 14H32M29 26H32"
          stroke="#94A3B8"
          strokeWidth="2"
          strokeLinecap="round"
        />
        {/* Play / meaning core glyph */}
        <path d="M18 16L24 20L18 24V16Z" fill="#FFFFFF" />
      </svg>
      <span className="flex flex-col leading-none">
        <span
          className={cn(
            "font-bold tracking-tight",
            textSizes[size],
            textColor,
          )}
          style={{ fontFamily: "var(--font-display)" }}
        >
          Kaatlo
        </span>
        {showTagline && (
          <span className={cn("mt-0.5 text-[11px] font-medium", subColor)}>
            Clips that keep the full meaning
          </span>
        )}
      </span>
    </span>
  );
}
