import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { authApi } from "@/api/authApi";
import { ApiError } from "@/api/client";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { TurnstileWidget } from "@/components/auth/TurnstileWidget";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | undefined>();
  const [submittedMsg, setSubmittedMsg] = useState<string | null>(null);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileResetSignal, setTurnstileResetSignal] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  const handleTokenChange = useCallback((tok: string | null) => {
    setTurnstileToken(tok);
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!email.trim() || !email.includes("@")) {
      setError("Enter a valid email address.");
      return;
    }
    if (!turnstileToken) {
      setError("Please complete human verification.");
      return;
    }
    setError(undefined);
    setSubmitting(true);
    try {
      const res = await authApi.forgotPassword({
        email: email.trim(),
        turnstile_token: turnstileToken,
      });
      setSubmittedMsg(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not process request.");
      setTurnstileResetSignal((s) => s + 1);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Reset your password"
      subtitle="Enter your email and we will send password reset instructions if an account exists."
    >
      {submittedMsg ? (
        <div className="space-y-4">
          <Alert variant="success" title="Reset request received">
            {submittedMsg}
          </Alert>
          <Link to="/login" className="block text-sm font-semibold text-teal-700 hover:underline">
            Back to Sign In
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <div>
            <Label htmlFor="forgot-email">Email address</Label>
            <Input
              id="forgot-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
              error={error}
            />
          </div>
          <TurnstileWidget
            action="forgot_password"
            resetSignal={turnstileResetSignal}
            onTokenChange={handleTokenChange}
          />
          <Button
            type="submit"
            size="lg"
            className="w-full"
            disabled={submitting || !turnstileToken}
          >
            {submitting ? "Sending..." : "Send Reset Instructions"}
          </Button>
          <p className="text-center text-sm text-slate-600">
            Remembered it?{" "}
            <Link to="/login" className="font-semibold text-teal-700 hover:underline">
              Back to Sign In
            </Link>
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
