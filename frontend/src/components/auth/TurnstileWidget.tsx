import { Turnstile, type TurnstileInstance } from "@marsidev/react-turnstile";
import { RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";

interface TurnstileWidgetProps {
  onTokenChange: (token: string | null) => void;
  resetSignal?: number;
  action?: string;
}

export function TurnstileWidget({
  onTokenChange,
  resetSignal = 0,
  action,
}: TurnstileWidgetProps) {
  const siteKey = (
    window.__KAATLO_CONFIG__?.turnstileSiteKey ??
    import.meta.env.VITE_TURNSTILE_SITE_KEY ??
    ""
  ).trim();
  const widgetRef = useRef<TurnstileInstance | null>(null);
  const [widgetError, setWidgetError] = useState<string | null>(null);
  const [verified, setVerified] = useState(false);

  useEffect(() => {
    if (resetSignal === 0) return;
    widgetRef.current?.reset();
    setVerified(false);
    onTokenChange(null);
  }, [resetSignal, onTokenChange]);

  if (!siteKey) {
    return (
      <fieldset className="rounded-xl border border-amber-200 bg-amber-50/70 p-3">
        <legend className="px-1 text-xs font-medium text-amber-900">
          Human verification
        </legend>
        <Alert variant="warning" className="text-xs py-2 px-3">
          Bot verification is temporarily unavailable. Please try again later.
        </Alert>
      </fieldset>
    );
  }

  function handleRetry() {
    setWidgetError(null);
    setVerified(false);
    onTokenChange(null);
    widgetRef.current?.reset();
  }

  return (
    <fieldset className="space-y-2">
      <legend className="text-xs font-medium text-slate-700 mb-1.5">
        Human verification
      </legend>

      <div className="min-h-[68px] w-full overflow-x-auto rounded-xl border border-slate-200 bg-slate-50/70 p-2 focus-within:ring-2 focus-within:ring-teal-600/30">
        <Turnstile
          ref={widgetRef}
          siteKey={siteKey}
          options={{
            action,
            theme: "light",
            size: "flexible",
          }}
          onSuccess={(token) => {
            setWidgetError(null);
            setVerified(true);
            onTokenChange(token);
          }}
          onError={() => {
            setVerified(false);
            onTokenChange(null);
            setWidgetError("Verification failed. Please try again.");
          }}
          onExpire={() => {
            setVerified(false);
            onTokenChange(null);
            setWidgetError("Verification failed. Please try again.");
          }}
        />
      </div>

      <div aria-live="polite" className="min-h-[1rem]">
        {widgetError ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800">
            <span>{widgetError}</span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleRetry}
              className="h-7 px-2.5 text-xs"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              Retry verification
            </Button>
          </div>
        ) : (
          <p className="text-[11px] text-slate-500">
            {verified
              ? "Verification complete."
              : "Complete the Cloudflare Turnstile check above to continue."}
          </p>
        )}
      </div>
    </fieldset>
  );
}
