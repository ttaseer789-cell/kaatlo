import { apiFetch } from "@/api/client";

export interface PlanInfo {
  tier: "free" | "creator" | "studio";
  name: string;
  monthly_minutes: number;
  price_pkr: number;
  price_usd_cents: number;
  watermarked: boolean;
  supports_rollover: boolean;
}

export interface BillingEventRecord {
  id: string;
  event_type: string;
  plan_tier: string;
  amount_usd_cents: number;
  amount_pkr: number;
  description: string;
  is_test_event: boolean;
  created_at: string;
}

export interface UsageRecordItem {
  id: string;
  project_id: string | null;
  project_title?: string | null;
  minutes_charged: number;
  from_carried_over: number;
  from_current_period: number;
  transcription_seconds: number | null;
  llm_calls: number;
  created_at: string;
}

export interface ImpactApplicationRecord {
  id: string;
  full_name: string;
  email: string;
  role: "student" | "educator" | "nonprofit";
  organization: string;
  use_case: string | null;
  status: string;
  created_at: string;
}

export interface BillingSummary {
  plan_tier: "free" | "creator" | "studio";
  plan_name: string;
  status: string;
  current_period_start: string;
  current_period_end: string;
  current_period_allowance_minutes: number;
  current_period_used_minutes: number;
  current_period_remaining_minutes: number;
  carried_over_minutes: number;
  carried_over_used_minutes: number;
  carried_over_remaining_minutes: number;
  total_used_minutes: number;
  total_remaining_minutes: number;
  cancel_at_period_end: boolean;
  cancelled_at: string | null;
  payment_provider: string;
  payment_provider_configured: boolean;
  dev_tools_enabled: boolean;
  plans: PlanInfo[];
  billing_history: BillingEventRecord[];
  usage_records: UsageRecordItem[];
  impact_applications: ImpactApplicationRecord[];
}

export const billingApi = {
  getSummary: () => apiFetch<BillingSummary>("/api/billing/summary"),

  checkout: (targetPlan: "creator" | "studio", currency: "PKR" | "USD") =>
    apiFetch<{ checkout_url: string; provider: string }>("/api/billing/checkout", {
      method: "POST",
      body: JSON.stringify({ target_plan: targetPlan, currency }),
    }),

  cancelSubscription: () =>
    apiFetch<BillingSummary>("/api/billing/cancel", {
      method: "POST",
    }),

  downgradeToFree: () =>
    apiFetch<BillingSummary>("/api/billing/downgrade-free", {
      method: "POST",
    }),

  submitImpactApplication: (body: {
    full_name: string;
    email: string;
    role: "student" | "educator" | "nonprofit";
    organization: string;
    use_case?: string;
  }) =>
    apiFetch<ImpactApplicationRecord>("/api/billing/impact-applications", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  devSetPlan: (planTier: "free" | "creator" | "studio") =>
    apiFetch<BillingSummary>("/api/billing/dev/set-plan", {
      method: "POST",
      body: JSON.stringify({ plan_tier: planTier }),
    }),
};
