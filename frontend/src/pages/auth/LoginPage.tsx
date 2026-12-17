import { Eye, EyeOff } from "lucide-react";
import { useCallback, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { authApi } from "@/api/authApi";
import { ApiError } from "@/api/client";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { TurnstileWidget } from "@/components/auth/TurnstileWidget";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { useAuth } from "@/context/AuthContext";

export function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [errors, setErrors] = useState<{ email?: string; password?: string; turnstile?: string }>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileResetSignal, setTurnstileResetSignal] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  const handleTokenChange = useCallback((tok: string | null) => {
    setTurnstileToken(tok);
    if (tok) setErrors((prev) => ({ ...prev, turnstile: undefined }));
  }, []);

  const { setUser } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = (location.state as { from?: string } | null)?.from || "/dashboard";

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setServerError(null);
    const nextErrors: { email?: string; password?: string; turnstile?: string } = {};
    if (!email.trim() || !email.includes("@")) {
      nextErrors.email = "Enter a valid email address.";
    }
    if (!password) {
      nextErrors.password = "Enter your password.";
    }
    if (!turnstileToken) {
      nextErrors.turnstile = "Please complete human verification.";
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0 || !turnstileToken) return;

    setSubmitting(true);
    try {
      const res = await authApi.login({
        email: email.trim(),
        password,
        turnstile_token: turnstileToken,
      });
      setUser(res.user);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      setServerError(
        err instanceof ApiError ? err.message : "Unable to sign in right now.",
      );
      setTurnstileResetSignal((s) => s + 1);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Sign in to Kaatlo"
      subtitle="Access your projects, clips, and accessible caption exports."
    >
      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        {serverError && (
          <Alert variant="error">
            <p>{serverError}</p>
            <p className="mt-1.5 text-xs">
              Need a new verification link?{" "}
              <Link
                to={
                  email.trim()
                    ? `/verify-email?email=${encodeURIComponent(email.trim())}`
                    : "/verify-email"
                }
                className="font-semibold underline"
              >
                Resend verification email
              </Link>
            </p>
          </Alert>
        )}

        <div>
          <Label htmlFor="login-email">Email address</Label>
          <Input
            id="login-email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            error={errors.email}
          />
        </div>

        <div>
          <div className="flex items-center justify-between mb-1.5">
            <Label htmlFor="login-password" className="mb-0">
              Password
            </Label>
            <Link
              to="/forgot-password"
              className="text-xs font-medium text-teal-700 hover:text-teal-800"
            >
              Forgot password?
            </Link>
          </div>
          <div className="relative">
            <Input
              id="login-password"
              type={showPw ? "text" : "password"}
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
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
        </div>

        <TurnstileWidget
          action="login"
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
          {submitting ? "Signing in..." : "Sign In"}
        </Button>

        <p className="pt-2 border-t border-slate-100 text-center text-sm text-slate-600">
          New to Kaatlo?{" "}
          <Link to="/signup" className="font-semibold text-teal-700 hover:underline">
            Create a free account
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
