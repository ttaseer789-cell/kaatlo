import { Eye, EyeOff } from "lucide-react";
import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { authApi } from "@/api/authApi";
import { ApiError } from "@/api/client";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { TurnstileWidget } from "@/components/auth/TurnstileWidget";
import { Alert } from "@/components/ui/Alert";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { cn } from "@/lib/utils";

function passwordStrength(pw: string): { label: string; score: number; barClass: string } {
  if (!pw) return { label: "Enter at least 8 characters", score: 0, barClass: "bg-slate-200" };
  let score = 0;
  if (pw.length >= 8) score++;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score++;
  if (/\d/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw) || pw.length >= 12) score++;

  if (score <= 1) return { label: "Weak", score: 1, barClass: "bg-rose-500" };
  if (score === 2) return { label: "Fair", score: 2, barClass: "bg-amber-500" };
  if (score === 3) return { label: "Good", score: 3, barClass: "bg-teal-500" };
  return { label: "Strong", score: 4, barClass: "bg-emerald-600" };
}

export function SignupPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [resultMessage, setResultMessage] = useState<string | null>(null);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileResetSignal, setTurnstileResetSignal] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [resendToken, setResendToken] = useState<string | null>(null);
  const [resendResetSignal, setResendResetSignal] = useState(0);
  const [resending, setResending] = useState(false);
  const [resendNotice, setResendNotice] = useState<string | null>(null);
  const [resendError, setResendError] = useState<string | null>(null);

  const handleTokenChange = useCallback((tok: string | null) => {
    setTurnstileToken(tok);
    if (tok) setErrors((prev) => ({ ...prev, turnstile: "" }));
  }, []);

  const handleResendTokenChange = useCallback((tok: string | null) => {
    setResendToken(tok);
  }, []);

  const strength = passwordStrength(password);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setServerError(null);
    const next: Record<string, string> = {};
    if (name.trim().length < 2) next.name = "Enter your full name.";
    if (!email.trim() || !email.includes("@")) next.email = "Enter a valid email address.";
    if (password.length < 8) next.password = "Use at least 8 characters.";
    if (!agreed) next.agreed = "You must agree to the Terms and ownership rule.";
    if (!turnstileToken) next.turnstile = "Please complete human verification.";
    setErrors(next);
    if (Object.keys(next).length > 0 || !turnstileToken) return;

    setSubmitting(true);
    try {
      const res = await authApi.register({
        full_name: name.trim(),
        email: email.trim(),
        password,
        turnstile_token: turnstileToken,
      });
      setResultMessage(res.message);
      setResendError(null);
      setResendNotice(null);
    } catch (err) {
      setServerError(
        err instanceof ApiError ? err.message : "Registration failed. Please try again.",
      );
      setTurnstileResetSignal((s) => s + 1);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend() {
    if (!resendToken) {
      setResendError("Complete human verification below before resending.");
      return;
    }
    setResendError(null);
    setResending(true);
    try {
      const res = await authApi.resendVerification({
        email: email.trim(),
        turnstile_token: resendToken,
      });
      setResendNotice(res.message);
      setResendResetSignal((s) => s + 1);
    } catch (err) {
      setResendError(
        err instanceof ApiError ? err.message : "Could not resend verification email.",
      );
      setResendResetSignal((s) => s + 1);
    } finally {
      setResending(false);
    }
  }

  return (
    <AuthLayout
      title="Create your free account"
      subtitle="Includes 30 free processing minutes once email is verified."
    >
      {resultMessage ? (
        <div className="space-y-4">
          <Alert variant="success" title="Check your email to verify">
            {resultMessage}
          </Alert>
          {resendNotice && (
            <Alert variant="info" title="Verification email status">
              {resendNotice}
            </Alert>
          )}
          {resendError && <Alert variant="error">{resendError}</Alert>}
          <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
            <p className="text-xs text-slate-600">
              Didn&apos;t receive the email? Check your spam folder or request a new link below.
            </p>
            <TurnstileWidget
              action="resend_verification"
              resetSignal={resendResetSignal}
              onTokenChange={handleResendTokenChange}
            />
            <Button
              type="button"
              variant="outline"
              size="md"
              className="w-full"
              disabled={resending || !resendToken}
              onClick={handleResend}
            >
              {resending ? "Sending..." : "Resend verification email"}
            </Button>
          </div>
          <Link
            to="/login"
            className={cn(buttonVariants({ variant: "primary", size: "md" }), "w-full")}
          >
            Go to Sign In
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {serverError && <Alert variant="error">{serverError}</Alert>}

          <div>
            <Label htmlFor="signup-name">Full name</Label>
            <Input
              id="signup-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Hamza Tariq"
              error={errors.name}
            />
          </div>

          <div>
            <Label htmlFor="signup-email">Email address</Label>
            <Input
              id="signup-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              error={errors.email}
            />
          </div>

          <div>
            <Label htmlFor="signup-password">Password</Label>
            <div className="relative">
              <Input
                id="signup-password"
                type={showPw ? "text" : "password"}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
                error={errors.password}
                className="pr-10"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                aria-label={showPw ? "Hide password" : "Show password"}
                className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-700 cursor-pointer"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            <div className="mt-2">
              <div className="grid grid-cols-4 gap-1">
                {[1, 2, 3, 4].map((step) => (
                  <div
                    key={step}
                    className={cn(
                      "h-1.5 rounded-full transition-colors",
                      strength.score >= step ? strength.barClass : "bg-slate-200",
                    )}
                  />
                ))}
              </div>
              <p className="mt-1 text-[11px] text-slate-500">
                Password strength: <span className="font-medium">{strength.label}</span>
              </p>
            </div>
          </div>

          <div>
            <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={agreed}
                onChange={(e) => setAgreed(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-600"
              />
              <span>
                I agree to the{" "}
                <Link to="/terms" className="text-teal-700 underline">
                  Terms (Draft)
                </Link>{" "}
                and{" "}
                <Link to="/privacy" className="text-teal-700 underline">
                  Privacy Policy (Draft)
                </Link>
                , and confirm I will only upload videos I own or have permission to use.
              </span>
            </label>
            {errors.agreed && (
              <p className="mt-1 text-xs font-medium text-rose-600">{errors.agreed}</p>
            )}
          </div>

          <TurnstileWidget
            action="signup"
            resetSignal={turnstileResetSignal}
            onTokenChange={handleTokenChange}
          />
          {errors.turnstile && (
            <p className="text-xs font-medium text-rose-600">{errors.turnstile}</p>
          )}

          <Button
            type="submit"
            size="lg"
            className="w-full"
            disabled={submitting || !turnstileToken}
          >
            {submitting ? "Creating account..." : "Create Free Account"}
          </Button>

          <p className="pt-2 border-t border-slate-100 text-center text-sm text-slate-600">
            Already have an account?{" "}
            <Link to="/login" className="font-semibold text-teal-700 hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
