import { apiFetch } from "@/api/client";

export type SupportTopic = "support" | "copyright";

export const SUPPORT_EMAIL =
  (window.__KAATLO_CONFIG__?.supportEmail ?? "").trim() ||
  (import.meta.env.VITE_SUPPORT_EMAIL ?? "").trim() ||
  "support@kaatlo.com";

export const supportApi = {
  sendContact: (payload: {
    name: string;
    email: string;
    message: string;
    topic: SupportTopic;
    turnstile_token?: string | null;
  }) =>
    apiFetch<{ message: string }>("/api/support/contact", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
