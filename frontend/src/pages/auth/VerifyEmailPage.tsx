import { CheckCircle2, MailCheck, ShieldAlert } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { authApi, type VerifyEmailResponse } from "@/api/authApi";
import { ApiError } from "@/api/client";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { TurnstileWidget } from "@/components/auth/TurnstileWidget";
import { Alert } from "@/components/ui/Alert";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

const verifyTokenPromiseCache = new Map<string, Promise<VerifyEmailResponse>>();

export function VerifyEmailPage() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const prefillEmail = params.get("email") ?? "";
  const { refetchUser } = useAuth();

  const [state, setState] = useState<
    "verifying" | "verified" | "already_verified" | "error" | "pending"
  >(token ? "verifying" : "pending");
  const [message, setMessage] = useState<string>("");
  const [resendEmail, setResendEmail] = useState(prefillEmail);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileResetSignal, setTurnstileResetSignal] = useState(0);
  const [resendError, setResendError] = useState<string | null>(null);
  const [resending, setResending] = useState(false);

  const handleTokenChange = useCallback((tok: string | null) => {
    setTurnstileToken(tok);
  }, []);

  useEffect(() => {
    if (!token) return;
    let active = true;
    setState("verifying");

    let req = verifyTokenPromiseCache.get(token);
    if (!req) {
      req = authApi.verifyEmail(token);
      verifyTokenPromiseCache.set(token, req);
    }

    req
      .then((res) => {
        if (!active) return;
        setState(res.status === "already_verified" ? "already_verified" : "verified");
        setMessage(res.message);
        void refetchUser();
      })
      .catch((err) => {
        if (!active) return;
        setState("error");
        setMessage(
          err instanceof ApiError
            ? err.message
            : "Verification link is invalid or expired.",
        );
      });
    return () => {
      active = false;
    };
  }, [token, refetchUser]);

  async function handleResend(e: React.FormEvent) {
    e.preventDefault();
    setResendError(null);
    if (!resendEmail.trim() || !resendEmail.includes("@")) {
      setResendError("Enter a valid email address.");
      return;
    }
    if (!turnstileToken) {
      setResendError("Please complete human verification.");
      return;
    }
    setResending(true);
    try {
      const res = await authApi.resendVerification({
        email: resendEmail.trim(),
        turnstile_token: turnstileToken,
      });
      setState("pending");
      setMessage(res.message);
      setTurnstileResetSignal((s) => s + 1);
    } catch (err) {
      setResendError(
        err instanceof ApiError ? err.message : "Could not resend verification email.",
      );
      setTurnstileResetSignal((s) => s + 1);
    } finally {
      setResending(false);
    }
  }

  return (
    <AuthLayout
      title="Email verification"
      subtitle="Email verification confirms your address and unlocks sign in and uploads."
    >
      <div className="space-y-5">
        {state === "verifying" && (
          <Alert variant="info" title="Verifying your email...">
            Confirming your verification token with the server.
          </Alert>
        )}

        {state === "verified" && (
          <Alert variant="success" title="Email verified">
            <div className="flex items-center gap-2 mt-1">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
              <span>{message || "Your account is ready. You can now sign in."}</span>
            </div>
          </Alert>
        )}

        {state === "already_verified" && (
          <Alert variant="success" title="Email already verified">
            <div className="flex items-center gap-2 mt-1">
              <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
              <span>{message || "Your email is already verified. You can sign in."}</span>
            </div>
          </Alert>
        )}

        {state === "error" && (
          <Alert variant="warning" title="Verification failed">
            <div className="flex items-center gap-2 mt-1">
              <ShieldAlert className="h-4 w-4 text-amber-600 shrink-0" />
              <span>{message || "Verification link is invalid or expired."}</span>
            </div>
          </Alert>
        )}

        {state === "pending" && (
          <Alert variant="info" title="Check your email inbox">
            <div className="flex items-center gap-2 mt-1">
              <MailCheck className="h-4 w-4 text-teal-600 shrink-0" />
              <span>
                {message || "Open the verification link sent to your email address."}
              </span>
            </div>
          </Alert>
        )}

        {state !== "verified" && state !== "already_verified" && (
          <form onSubmit={handleResend} className="space-y-3 border-t border-slate-100 pt-4" noValidate>
            {resendError && <Alert variant="error">{resendError}</Alert>}
            <div>
              <Label htmlFor="resend-email">Need a fresh verification link?</Label>
              <Input
                id="resend-email"
                type="email"
                value={resendEmail}
                onChange={(e) => setResendEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </div>
            <TurnstileWidget
              action="resend_verification"
              resetSignal={turnstileResetSignal}
              onTokenChange={handleTokenChange}
            />
            <Button
              type="submit"
              variant="outline"
              className="w-full"
              disabled={resending || !turnstileToken}
            >
              {resending ? "Sending..." : "Resend verification email"}
            </Button>
          </form>
        )}

        <Link
          to="/login"
          className={cn(buttonVariants({ variant: "primary", size: "md" }), "w-full")}
        >
          Continue to Sign In
        </Link>
      </div>
    </AuthLayout>
  );
}
