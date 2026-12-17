import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CreditCard, FlaskConical, GraduationCap, Info } from "lucide-react";
import { useState } from "react";
import { billingApi, type BillingSummary } from "@/api/billingApi";
import { ApiError } from "@/api/client";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

type Currency = "PKR" | "USD";

export function BillingPage() {
  const [currency, setCurrency] = useState<Currency>("PKR");
  const [paymentModalOpen, setPaymentModalOpen] = useState(false);
  const [paymentModalMsg, setPaymentModalMsg] = useState("Payments are not configured yet.");
  const [selectedPlanName, setSelectedPlanName] = useState("");

  const [appModalOpen, setAppModalOpen] = useState(false);
  const { user, refetchUser } = useAuth();
  const [appName, setAppName] = useState(user?.full_name ?? "");
  const [appEmail, setAppEmail] = useState(user?.email ?? "");
  const [appRole, setAppRole] = useState<"student" | "educator" | "nonprofit">("student");
  const [appOrg, setAppOrg] = useState("");
  const [appUseCase, setAppUseCase] = useState("");

  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const summaryQuery = useQuery({
    queryKey: ["billing", "summary"],
    queryFn: () => billingApi.getSummary(),
  });

  function syncSummary(next: BillingSummary) {
    queryClient.setQueryData(["billing", "summary"], next);
    void refetchUser();
  }

  const checkoutMutation = useMutation({
    mutationFn: ({ tier, name }: { tier: "creator" | "studio"; name: string }) => {
      setSelectedPlanName(name);
      return billingApi.checkout(tier, currency);
    },
    onSuccess: (res) => {
      window.location.href = res.checkout_url;
    },
    onError: (err) => {
      setPaymentModalMsg(
        err instanceof ApiError
          ? err.message
          : "Payments are not configured yet. No charge was made.",
      );
      setPaymentModalOpen(true);
    },
  });

  const cancelMutation = useMutation({
    mutationFn: () => billingApi.cancelSubscription(),
    onSuccess: (next) => {
      syncSummary(next);
      pushToast({
        kind: "success",
        title: "Subscription cancelled in one click",
        description: "Your plan stays active until the end of the current period, then moves to Free.",
      });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Cancellation notice",
        description: err instanceof ApiError ? err.message : "Could not cancel.",
      });
    },
  });

  const downgradeMutation = useMutation({
    mutationFn: () => billingApi.downgradeToFree(),
    onSuccess: (next) => {
      syncSummary(next);
      pushToast({ kind: "info", title: "Switched to Free plan" });
    },
  });

  const devSetPlanMutation = useMutation({
    mutationFn: (tier: "free" | "creator" | "studio") => billingApi.devSetPlan(tier),
    onSuccess: (next) => {
      syncSummary(next);
      pushToast({
        kind: "info",
        title: `[DEV TEST TOOL] Plan set to ${next.plan_name}`,
        description: "Logged as a test billing event.",
      });
    },
  });

  const impactAppMutation = useMutation({
    mutationFn: () =>
      billingApi.submitImpactApplication({
        full_name: appName.trim(),
        email: appEmail.trim(),
        role: appRole,
        organization: appOrg.trim(),
        use_case: appUseCase.trim() || undefined,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["billing", "summary"] });
      setAppModalOpen(false);
      setAppOrg("");
      setAppUseCase("");
      pushToast({
        kind: "success",
        title: "Application submitted for manual review",
        description: "Status: Pending Manual Review. Plans are never auto-approved.",
      });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Check application fields",
        description: err instanceof ApiError ? err.message : "Submission failed.",
      });
    },
  });

  const summary = summaryQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">
            Usage &amp; Billing
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Transparent minute balances, single-period rollover (carried-over spent first),
            and one-click cancellation.
          </p>
        </div>

        <div className="inline-flex self-start rounded-xl border border-slate-200 bg-white p-1">
          {(["PKR", "USD"] as const).map((curr) => (
            <button
              key={curr}
              type="button"
              onClick={() => setCurrency(curr)}
              aria-pressed={currency === curr}
              className={cn(
                "rounded-lg px-3.5 py-1.5 text-xs font-semibold cursor-pointer",
                currency === curr
                  ? "bg-[#0B132B] text-white"
                  : "text-slate-600 hover:text-slate-900",
              )}
            >
              {curr}
            </button>
          ))}
        </div>
      </div>

      {summaryQuery.isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
          <Skeleton className="h-32 w-full" />
        </div>
      ) : summaryQuery.isError || !summary ? (
        <Alert variant="error">Could not load billing summary.</Alert>
      ) : (
        <>
          {/* Balance & Rollover Cards */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Current Plan</CardDescription>
                <CardTitle className="flex flex-wrap items-center gap-2 text-xl">
                  {summary.plan_name}
                  <Badge variant={summary.cancel_at_period_end ? "warning" : "teal"}>
                    {summary.cancel_at_period_end ? "Cancels at period end" : "Active"}
                  </Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-600">
                Renews / ends {new Date(summary.current_period_end).toLocaleDateString()} · Used{" "}
                <strong>{summary.total_used_minutes.toFixed(2)} min</strong> · Remaining{" "}
                <strong>{summary.total_remaining_minutes.toFixed(2)} min</strong>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Carried-Over Balance (Used First)</CardDescription>
                <CardTitle className="text-2xl font-extrabold">
                  {summary.carried_over_remaining_minutes.toFixed(2)}{" "}
                  <span className="text-sm font-medium text-slate-400">
                    / {summary.carried_over_minutes.toFixed(0)} min
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-600">
                Used {summary.carried_over_used_minutes.toFixed(2)} min from rollover. Unused
                minutes carry over once and expire at period end.
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Current-Period Balance</CardDescription>
                <CardTitle className="text-2xl font-extrabold">
                  {summary.current_period_remaining_minutes.toFixed(2)}{" "}
                  <span className="text-sm font-medium text-slate-400">
                    / {summary.current_period_allowance_minutes.toFixed(0)} min
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-600">
                Used {summary.current_period_used_minutes.toFixed(2)} min from current period (
                {summary.total_used_minutes.toFixed(2)} min total this cycle).
              </CardContent>
            </Card>
          </div>

          {/* Plan Cards */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
            {summary.plans.map((plan) => {
              const isCurrent = plan.tier === summary.plan_tier;
              const priceLabel =
                currency === "PKR"
                  ? `PKR ${plan.price_pkr.toLocaleString()}`
                  : `$${(plan.price_usd_cents / 100).toFixed(0)}`;
              return (
                <Card
                  key={plan.tier}
                  className={cn(
                    "p-6 flex flex-col justify-between",
                    isCurrent && "border-teal-600 ring-1 ring-teal-600/20",
                  )}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <h2 className="text-lg font-bold text-[#0B132B]">{plan.name}</h2>
                      {isCurrent && <Badge variant="safe">Current Plan</Badge>}
                    </div>
                    <p className="mt-3 text-2xl font-extrabold text-[#0B132B]">
                      {priceLabel}
                      <span className="text-sm font-normal text-slate-500"> / month</span>
                    </p>
                    <p className="mt-1 text-xs font-semibold text-teal-700">
                      {plan.monthly_minutes} processing minutes
                    </p>
                    <ul className="mt-4 space-y-2 text-xs text-slate-600">
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-teal-600" />
                        {plan.watermarked ? "Watermarked 9:16 MP4" : "Watermark-free 9:16 MP4"}
                      </li>
                      <li className="flex items-center gap-2">
                        <Check className="h-3.5 w-3.5 text-teal-600" />
                        {plan.supports_rollover
                          ? "1-period rollover + one-click cancel"
                          : "Single free allowance per account"}
                      </li>
                    </ul>
                  </div>

                  <div className="mt-6">
                    {isCurrent ? (
                      <Button variant="outline" className="w-full" disabled>
                        Active Plan
                      </Button>
                    ) : plan.tier === "free" ? (
                      <Button
                        variant="outline"
                        className="w-full"
                        disabled={downgradeMutation.isPending}
                        onClick={() => downgradeMutation.mutate()}
                      >
                        Downgrade to Free
                      </Button>
                    ) : (
                      <Button
                        className="w-full"
                        disabled={checkoutMutation.isPending}
                        onClick={() =>
                          checkoutMutation.mutate({
                            tier: plan.tier as "creator" | "studio",
                            name: plan.name,
                          })
                        }
                      >
                        <CreditCard className="h-4 w-4" aria-hidden="true" />
                        Switch to {plan.name}
                      </Button>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>

          {/* One-Click Cancel & Student/Educator/Nonprofit Application */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Card className="p-5 flex flex-col justify-between gap-3">
              <div>
                <h2 className="text-sm font-bold text-[#0B132B]">
                  One-Click Cancellation
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">
                  No hidden flows or retention hoops. Cancelling takes one click and moves
                  your account to Free when your current period ends.
                </p>
              </div>
              <div>
                {summary.plan_tier === "free" ? (
                  <Button variant="outline" size="sm" disabled>
                    Currently on Free Plan
                  </Button>
                ) : summary.cancel_at_period_end ? (
                  <Badge variant="warning">
                    Scheduled to cancel on {new Date(summary.current_period_end).toLocaleDateString()}
                  </Badge>
                ) : (
                  <Button
                    variant="danger"
                    size="sm"
                    disabled={cancelMutation.isPending}
                    onClick={() => cancelMutation.mutate()}
                  >
                    {cancelMutation.isPending ? "Cancelling..." : "Cancel Subscription (One Click)"}
                  </Button>
                )}
              </div>
            </Card>

            <Card className="p-5 border-violet-200 bg-violet-50/40 flex flex-col justify-between gap-3">
              <div className="flex items-start gap-3">
                <GraduationCap className="h-5 w-5 text-violet-700 shrink-0 mt-0.5" aria-hidden="true" />
                <div>
                  <h2 className="text-sm font-bold text-[#0B132B]">
                    Student / Educator / Nonprofit Access
                  </h2>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">
                    Submit your academic or nonprofit details for manual review.
                    Applications are stored for human review and never auto-approved.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                {summary.impact_applications.length > 0 && (
                  <Badge variant="violet">
                    Latest: {summary.impact_applications[0].status.replace("_", " ")}
                  </Badge>
                )}
                <Button variant="secondary" size="sm" onClick={() => setAppModalOpen(true)}>
                  Apply for Access
                </Button>
              </div>
            </Card>
          </div>

          {/* Dev/Test-only plan setter (hidden in production) */}
          {summary.dev_tools_enabled && (
            <Card className="p-5 border-amber-300 bg-amber-50/50">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex items-start gap-3">
                  <FlaskConical className="h-5 w-5 text-amber-700 shrink-0 mt-0.5" aria-hidden="true" />
                  <div>
                    <h2 className="text-sm font-bold text-amber-950">
                      Development Test Tool Only (Disabled in Production)
                    </h2>
                    <p className="text-xs text-amber-900">
                      Payments are not configured yet. Use this explicit test control to
                      verify plan limits, watermark removal, and one-click cancellation locally
                      (switching plans updates your tier allowance while preserving current-period logged usage).
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {(["free", "creator", "studio"] as const).map((tier) => (
                    <Button
                      key={tier}
                      variant={summary.plan_tier === tier ? "secondary" : "outline"}
                      size="sm"
                      disabled={devSetPlanMutation.isPending}
                      onClick={() => devSetPlanMutation.mutate(tier)}
                    >
                      Test: {tier}
                    </Button>
                  ))}
                </div>
              </div>
            </Card>
          )}

          {/* Billing History & Usage Log */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Billing History</CardTitle>
                <CardDescription>Plan changes and cancellation events.</CardDescription>
              </CardHeader>
              <CardContent>
                {summary.billing_history.length === 0 ? (
                  <p className="text-xs text-slate-500">No billing events recorded yet.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {summary.billing_history.map((ev) => (
                      <div key={ev.id} className="py-2.5 flex items-start justify-between gap-2">
                        <div>
                          <p className="font-medium text-[#0B132B]">{ev.description}</p>
                          <p className="text-slate-500">
                            {new Date(ev.created_at).toLocaleString()}
                          </p>
                        </div>
                        {ev.is_test_event && <Badge variant="warning">Test Tool</Badge>}
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Processing Usage &amp; Cost Log</CardTitle>
                <CardDescription>
                  Current period ({new Date(summary.current_period_start).toLocaleDateString()} –{" "}
                  {new Date(summary.current_period_end).toLocaleDateString()}) · Total charged:{" "}
                  <strong>{summary.total_used_minutes.toFixed(2)} min</strong>
                </CardDescription>
              </CardHeader>
              <CardContent>
                {summary.usage_records.length === 0 ? (
                  <p className="text-xs text-slate-500">No completed processing runs in this billing period yet.</p>
                ) : (
                  <div className="divide-y divide-slate-100 text-xs">
                    {summary.usage_records.map((rec) => (
                      <div key={rec.id} className="py-2.5 flex items-center justify-between gap-2">
                        <div>
                          <p className="font-semibold text-[#0B132B]">
                            {rec.minutes_charged.toFixed(2)} min charged
                            {rec.project_title ? ` · ${rec.project_title}` : ""}
                          </p>
                          <p className="text-slate-500">
                            Carried-over: {rec.from_carried_over.toFixed(2)}m · Current:{" "}
                            {rec.from_current_period.toFixed(2)}m · LLM calls: {rec.llm_calls}
                          </p>
                        </div>
                        <span className="text-slate-500">
                          {rec.transcription_seconds ? `${rec.transcription_seconds.toFixed(1)}s ASR` : ""}
                        </span>
                      </div>
                    ))}
                    <div className="pt-3 flex items-center justify-between font-semibold text-[#0B132B]">
                      <span>Total Charged (Current Period)</span>
                      <span>{summary.total_used_minutes.toFixed(2)} min</span>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {/* Honest Unconfigured Payment Provider Modal */}
      <Dialog
        open={paymentModalOpen}
        onClose={() => setPaymentModalOpen(false)}
        title={`Switch to ${selectedPlanName}`}
        description="Modular Payment Provider Status"
      >
        <Alert variant="warning" title="Payments are not configured yet">
          <p className="mt-1">{paymentModalMsg}</p>
          <p className="mt-2 text-xs">
            Kaatlo never simulates a fake checkout or records mock payments. Configure a
            verified gateway behind <code>PaymentProvider</code> when ready.
          </p>
        </Alert>
        <div className="mt-4 flex items-center justify-between text-xs text-slate-500">
          <span className="inline-flex items-center gap-1">
            <Info className="h-3.5 w-3.5" aria-hidden="true" />
            Zero charges made
          </span>
          <Button variant="secondary" onClick={() => setPaymentModalOpen(false)}>
            Got it
          </Button>
        </div>
      </Dialog>

      {/* Impact Application Modal */}
      <Dialog
        open={appModalOpen}
        onClose={() => setAppModalOpen(false)}
        title="Student / Educator / Nonprofit Application"
        description="Applications are saved for manual review and never auto-approved."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!appName.trim() || !appEmail.trim() || !appOrg.trim()) {
              pushToast({
                kind: "warning",
                title: "Complete required fields",
                description: "Full name, email, and organization are required.",
              });
              return;
            }
            impactAppMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <Label htmlFor="dash-app-name">Full name</Label>
            <Input
              id="dash-app-name"
              value={appName}
              onChange={(e) => setAppName(e.target.value)}
            />
          </div>
          <div>
            <Label htmlFor="dash-app-email">Institutional or work email</Label>
            <Input
              id="dash-app-email"
              type="email"
              value={appEmail}
              onChange={(e) => setAppEmail(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="dash-app-role">Role</Label>
              <select
                id="dash-app-role"
                value={appRole}
                onChange={(e) =>
                  setAppRole(e.target.value as "student" | "educator" | "nonprofit")
                }
                className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
              >
                <option value="student">Student</option>
                <option value="educator">Educator</option>
                <option value="nonprofit">Nonprofit</option>
              </select>
            </div>
            <div>
              <Label htmlFor="dash-app-org">School / Organization</Label>
              <Input
                id="dash-app-org"
                value={appOrg}
                onChange={(e) => setAppOrg(e.target.value)}
                placeholder="e.g. NUST / Community Lab"
              />
            </div>
          </div>
          <div>
            <Label htmlFor="dash-app-use">How will you use Kaatlo? (optional)</Label>
            <Input
              id="dash-app-use"
              value={appUseCase}
              onChange={(e) => setAppUseCase(e.target.value)}
              placeholder="e.g. Turning recorded university lectures into study Shorts"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setAppModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={impactAppMutation.isPending}>
              {impactAppMutation.isPending ? "Submitting..." : "Submit for Manual Review"}
            </Button>
          </div>
        </form>
      </Dialog>
    </div>
  );
}
