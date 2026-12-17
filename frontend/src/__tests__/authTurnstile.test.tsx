import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { forwardRef, useImperativeHandle } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { authApi } from "@/api/authApi";
import { AuthProvider } from "@/context/AuthContext";
import { ForgotPasswordPage } from "@/pages/auth/ForgotPasswordPage";
import { LoginPage } from "@/pages/auth/LoginPage";
import { ResetPasswordPage } from "@/pages/auth/ResetPasswordPage";
import { SignupPage } from "@/pages/auth/SignupPage";

const resetSpy = vi.fn();

// Mock Turnstile widget exposing deterministic Success / Error / Expire triggers for testing
vi.mock("@marsidev/react-turnstile", () => ({
  Turnstile: forwardRef(function MockTurnstile(
    props: {
      siteKey: string;
      onSuccess?: (token: string) => void;
      onError?: () => void;
      onExpire?: () => void;
    },
    ref,
  ) {
    useImperativeHandle(ref, () => ({
      reset: () => resetSpy(),
      getResponse: () => undefined,
      isExpired: () => false,
      remove: () => undefined,
      render: () => undefined,
    }));

    return (
      <div data-testid="mock-turnstile" data-sitekey={props.siteKey}>
        <button
          type="button"
          onClick={() => props.onSuccess?.("tok-test-123")}
        >
          Mock Verify Pass
        </button>
        <button type="button" onClick={() => props.onError?.()}>
          Mock Verify Error
        </button>
      </div>
    );
  }),
}));

vi.mock("@/api/authApi", () => ({
  authApi: {
    me: vi.fn().mockResolvedValue(null),
    register: vi.fn().mockResolvedValue({
      message: "If this email can be registered, we have sent a verification link. Please check your inbox.",
    }),
    resendVerification: vi.fn().mockResolvedValue({
      message: "If an unverified account exists for that email, we have sent a verification link. Please check your inbox.",
    }),
    login: vi.fn().mockResolvedValue({
      user: {
        id: "u1",
        email: "user@example.com",
        full_name: "Test User",
        is_email_verified: true,
        plan_tier: "free",
        default_caption_language: "auto",
        default_caption_style: {},
        created_at: new Date().toISOString(),
      },
    }),
    forgotPassword: vi.fn().mockResolvedValue({
      message: "Reset sent if account exists.",
    }),
    resetPassword: vi.fn().mockResolvedValue({
      message: "Password updated.",
    }),
    logout: vi.fn().mockResolvedValue({ message: "Signed out." }),
  },
}));

describe("Cloudflare Turnstile across auth forms", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.stubEnv("VITE_TURNSTILE_SITE_KEY", "1x00000000000000000000AA");
  });

  it("Signup blocks submission without token, handles error + retry, and submits token", async () => {
    render(
      <MemoryRouter initialEntries={["/signup"]}>
        <SignupPage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText(/full name/i), {
      target: { value: "Ayesha Khan" },
    });
    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "ayesha@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.click(screen.getByRole("checkbox"));

    const submitBtn = screen.getByRole("button", { name: /create free account/i });
    expect(submitBtn).toBeDisabled();

    // Error state & retry button
    fireEvent.click(screen.getByRole("button", { name: /mock verify error/i }));
    expect(screen.getByText("Verification failed. Please try again.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /retry verification/i }));
    expect(resetSpy).toHaveBeenCalledTimes(1);

    // Solve Turnstile -> submit allowed and sends turnstile_token
    fireEvent.click(screen.getByRole("button", { name: /mock verify pass/i }));
    expect(submitBtn).toBeEnabled();
    fireEvent.click(submitBtn);

    await waitFor(() =>
      expect(authApi.register).toHaveBeenCalledWith({
        full_name: "Ayesha Khan",
        email: "ayesha@example.com",
        password: "StrongPass123!",
        turnstile_token: "tok-test-123",
      }),
    );

    // Post-register screen shows neutral confirmation + Resend button, never shortcut links
    expect(
      await screen.findByText(/If this email can be registered, we have sent a verification link/i),
    ).toBeInTheDocument();
    expect(screen.queryByText(/shortcut/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /verify/i })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /resend verification email/i })).toBeDisabled();
  });

  it("Login blocks submission without token and sends token once verified", async () => {
    const { QueryClient, QueryClientProvider } = await import("@tanstack/react-query");
    const qc = new QueryClient();

    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/login"]}>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/dashboard" element={<div>Dashboard</div>} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "ayesha@example.com" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "StrongPass123!" },
    });

    const submitBtn = screen.getByRole("button", { name: /sign in/i });
    expect(submitBtn).toBeDisabled();
    expect(authApi.login).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /mock verify pass/i }));
    expect(submitBtn).toBeEnabled();
    fireEvent.click(submitBtn);

    await waitFor(() =>
      expect(authApi.login).toHaveBeenCalledWith({
        email: "ayesha@example.com",
        password: "StrongPass123!",
        turnstile_token: "tok-test-123",
      }),
    );
  });

  it("ForgotPassword and ResetPassword block submission without token and include token when solved", async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={["/forgot-password"]}>
        <ForgotPasswordPage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText(/email address/i), {
      target: { value: "ayesha@example.com" },
    });
    const sendBtn = screen.getByRole("button", { name: /send reset instructions/i });
    expect(sendBtn).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /mock verify pass/i }));
    expect(sendBtn).toBeEnabled();
    fireEvent.click(sendBtn);

    await waitFor(() =>
      expect(authApi.forgotPassword).toHaveBeenCalledWith({
        email: "ayesha@example.com",
        turnstile_token: "tok-test-123",
      }),
    );
    unmount();

    render(
      <MemoryRouter initialEntries={["/reset-password?token=valid-reset-token-123"]}>
        <ResetPasswordPage />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText(/^new password$/i), {
      target: { value: "NewStrongPass9!" },
    });
    fireEvent.change(screen.getByLabelText(/confirm new password/i), {
      target: { value: "NewStrongPass9!" },
    });

    const updateBtn = screen.getByRole("button", { name: /update password/i });
    expect(updateBtn).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /mock verify pass/i }));
    expect(updateBtn).toBeEnabled();
    fireEvent.click(updateBtn);

    await waitFor(() =>
      expect(authApi.resetPassword).toHaveBeenCalledWith({
        token: "valid-reset-token-123",
        new_password: "NewStrongPass9!",
        turnstile_token: "tok-test-123",
      }),
    );
  });
});
