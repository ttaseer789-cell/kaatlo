import { useCallback, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { authApi } from "@/api/authApi";
import { ApiError } from "@/api/client";
import { AuthLayout } from "@/components/auth/AuthLayout";
import { TurnstileWidget } from "@/components/auth/TurnstileWidget";
import { Alert } from "@/components/ui/Alert";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Input";
import { cn } from "@/lib/utils";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<{ password?: string; confirm?: string }>({});
  const [serverError, setServerError] = useState<string | null>(null);
  const [doneMsg, setDoneMsg] = useState<string | null>(null);
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileResetSignal, setTurnstileResetSignal] = useState(0);
  const [submitting, setSubmitting] = useState(false);

  const handleTokenChange = useCallback((tok: string | null) => {
    setTurnstileToken(tok);
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setServerError(null);
    const next: { password?: string; confirm?: string } = {};
    if (!token) {
      setServerError("Reset token is missing from the URL.");
      return;
    }
    if (password.length < 8) next.password = "Password must be at least 8 characters.";
    if (confirm !== password) next.confirm = "Passwords do not match.";
    if (!turnstileToken) {
      setServerError("Please complete human verification.");
      return;
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;

    setSubmitting(true);
    try {
      const res = await authApi.resetPassword({
        token,
        new_password: password,
        turnstile_token: turnstileToken,
      });
      setDoneMsg(res.message);
    } catch (err) {
      setServerError(err instanceof ApiError ? err.message : "Password reset failed.");
      setTurnstileResetSignal((s) => s + 1);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthLayout
      title="Choose a new password"
      subtitle="Use a strong password of at least 8 characters."
    >
      {doneMsg ? (
        <div className="space-y-4">
          <Alert variant="success" title="Password updated">
            {doneMsg}
          </Alert>
          <Link
            to="/login"
            className={cn(buttonVariants({ variant: "primary", size: "md" }), "w-full")}
          >
            Sign In With New Password
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {serverError && <Alert variant="error">{serverError}</Alert>}
          <div>
            <Label htmlFor="reset-pw">New password</Label>
            <Input
              id="reset-pw"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              error={errors.password}
            />
          </div>
          <div>
            <Label htmlFor="reset-confirm">Confirm new password</Label>
            <Input
              id="reset-confirm"
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="Re-enter password"
              error={errors.confirm}
            />
          </div>
          <TurnstileWidget
            action="reset_password"
            resetSignal={turnstileResetSignal}
            onTokenChange={handleTokenChange}
          />
          <Button
            type="submit"
            size="lg"
            className="w-full"
            disabled={submitting || !turnstileToken}
          >
            {submitting ? "Updating..." : "Update Password"}
          </Button>
        </form>
      )}
    </AuthLayout>
  );
}
