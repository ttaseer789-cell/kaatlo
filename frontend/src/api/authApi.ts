import { apiFetch } from "@/api/client";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  is_email_verified: boolean;
  plan_tier: string;
  default_caption_language: string;
  default_caption_style: Record<string, string>;
  created_at: string;
}

export interface RegisterResponse {
  message: string;
}

export interface VerifyEmailResponse {
  message: string;
  status?: "verified" | "already_verified";
}

export interface ForgotPasswordResponse {
  message: string;
}

export const authApi = {
  me: () => apiFetch<UserProfile>("/api/auth/me"),

  register: (body: {
    full_name: string;
    email: string;
    password: string;
    turnstile_token: string;
  }) =>
    apiFetch<RegisterResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  verifyEmail: (token: string) =>
    apiFetch<VerifyEmailResponse>("/api/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
    }),

  resendVerification: (body: { email: string; turnstile_token: string }) =>
    apiFetch<RegisterResponse>("/api/auth/resend-verification", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  login: (body: { email: string; password: string; turnstile_token: string }) =>
    apiFetch<{ user: UserProfile }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  logout: () =>
    apiFetch<{ message: string }>("/api/auth/logout", {
      method: "POST",
    }),

  updateProfile: (body: {
    full_name?: string;
    default_caption_language?: string;
    default_caption_style?: Record<string, string>;
  }) =>
    apiFetch<UserProfile>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  changePassword: (body: { current_password: string; new_password: string }) =>
    apiFetch<{ message: string }>("/api/auth/change-password", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  forgotPassword: (body: { email: string; turnstile_token: string }) =>
    apiFetch<ForgotPasswordResponse>("/api/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  resetPassword: (body: { token: string; new_password: string; turnstile_token: string }) =>
    apiFetch<{ message: string }>("/api/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteAccount: () =>
    apiFetch<{ message: string }>("/api/auth/account", {
      method: "DELETE",
    }),
};
