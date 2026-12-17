import { Check, GraduationCap } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { billingApi } from "@/api/billingApi";
import { ApiError } from "@/api/client";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { useToast } from "@/components/ui/ToastProvider";
import { cn } from "@/lib/utils";

type Currency = "PKR" | "USD";

const PLANS = [
  {
    name: "Free",
    pkr: "PKR 0",
    usd: "$0",
    period: "/month",
    minutes: "30 processing minutes",
    description: "Try Kaatlo on real videos with full Value Score and context-safety tools.",
    features: [
      "30 processing minutes / month",
      "Value Score & context-safety checks",
      "Multilingual & RTL caption editor",
      "SRT & VTT caption downloads",
      "Watermarked 9:16 MP4 exports",
    ],
    cta: "Start Creating Free",
    to: "/signup",
    highlighted: false,
  },
  {
    name: "Creator",
    pkr: "PKR 3,317",
    usd: "$12",
    period: "/month",
    minutes: "300 processing minutes",
    description: "For regular YouTubers, podcasters, and educators publishing weekly Shorts.",
    features: [
      "300 processing minutes / month",
      "1-period unused minute rollover",
      "No watermark on 9:16 MP4 exports",
      "Up to 5 GB / 3-hour source videos",
      "One-click cancellation anytime",
    ],
    cta: "Get Creator",
    to: "/signup?plan=creator",
    highlighted: true,
  },
  {
    name: "Studio",
    pkr: "PKR 8,016",
    usd: "$29",
    period: "/month",
    minutes: "1,000 processing minutes",
    description: "Built for video editors and multi-channel teams managing many client projects.",
    features: [
      "1,000 processing minutes / month",
      "1-period unused minute rollover",
      "Watermark-free 9:16 MP4 + SRT/VTT",
      "Priority processing queue",
      "One-click cancellation anytime",
    ],
    cta: "Get Studio",
    to: "/signup?plan=studio",
    highlighted: false,
  },
];

export function PricingSection() {
  const [currency, setCurrency] = useState<Currency>("PKR");
  const [studentModalOpen, setStudentModalOpen] = useState(false);
  const [applicantName, setApplicantName] = useState("");
  const [applicantEmail, setApplicantEmail] = useState("");
  const [applicantOrg, setApplicantOrg] = useState("");
  const [applicantRole, setApplicantRole] = useState<"student" | "educator" | "nonprofit">("student");
  const [submittingApp, setSubmittingApp] = useState(false);
  const { pushToast } = useToast();

  async function handleStudentPreviewSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!applicantName.trim() || !applicantEmail.trim() || !applicantOrg.trim()) {
      pushToast({
        kind: "warning",
        title: "Please complete all required fields",
        description: "Name, email, and school/organization are required.",
      });
      return;
    }
    setSubmittingApp(true);
    try {
      await billingApi.submitImpactApplication({
        full_name: applicantName.trim(),
        email: applicantEmail.trim(),
        role: applicantRole,
        organization: applicantOrg.trim(),
      });
      setStudentModalOpen(false);
      setApplicantName("");
      setApplicantEmail("");
      setApplicantOrg("");
      pushToast({
        kind: "success",
        title: "Application submitted",
        description: "Saved for manual review (never auto-approved).",
      });
    } catch (err) {
      pushToast({
        kind: "warning",
        title: "Could not submit application",
        description: err instanceof ApiError ? err.message : "Please check your inputs.",
      });
    } finally {
      setSubmittingApp(false);
    }
  }

  return (
    <section id="pricing" className="border-t border-slate-200/80 bg-white py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
              Fair Access &amp; Transparent Pricing
            </p>
            <h2 className="mt-2 text-3xl font-bold text-[#0B132B] sm:text-4xl">
              Honest plans with rollover minutes and zero dark patterns
            </h2>
            <p className="mt-3 text-base text-slate-600">
              Unused minutes roll over once to the next billing period. Cancel in
              one click—no retention hoops or fake timers.
            </p>
          </div>

          <div
            className="inline-flex self-start rounded-xl border border-slate-200 bg-slate-100 p-1"
            role="group"
            aria-label="Select pricing currency"
          >
            {(["PKR", "USD"] as const).map((curr) => (
              <button
                key={curr}
                type="button"
                onClick={() => setCurrency(curr)}
                aria-pressed={currency === curr}
                className={cn(
                  "rounded-lg px-4 py-1.5 text-xs font-semibold transition-colors cursor-pointer",
                  currency === curr
                    ? "bg-white text-[#0B132B] shadow-xs"
                    : "text-slate-600 hover:text-slate-900",
                )}
              >
                {curr}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-3">
          {PLANS.map((plan) => (
            <div
              key={plan.name}
              className={cn(
                "flex flex-col justify-between rounded-2xl border p-6",
                plan.highlighted
                  ? "border-teal-600 bg-white shadow-lg ring-2 ring-teal-600/15"
                  : "border-slate-200 bg-slate-50/40",
              )}
            >
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-bold text-[#0B132B]">{plan.name}</h3>
                  {plan.highlighted && <Badge variant="teal">Most Popular</Badge>}
                </div>
                <div className="mt-4 flex items-baseline gap-1">
                  <span className="text-3xl font-extrabold text-[#0B132B]">
                    {currency === "PKR" ? plan.pkr : plan.usd}
                  </span>
                  <span className="text-sm text-slate-500">{plan.period}</span>
                </div>
                <p className="mt-1 text-xs font-semibold text-teal-700">
                  {plan.minutes}
                </p>
                <p className="mt-3 text-sm text-slate-600">{plan.description}</p>

                <ul className="mt-6 space-y-2.5 text-sm text-slate-700">
                  {plan.features.map((feat) => (
                    <li key={feat} className="flex items-start gap-2.5">
                      <Check className="mt-0.5 h-4 w-4 text-teal-600 shrink-0" aria-hidden="true" />
                      <span>{feat}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="mt-8">
                <Link
                  to={plan.to}
                  className={cn(
                    buttonVariants({
                      variant: plan.highlighted ? "primary" : "outline",
                      size: "lg",
                    }),
                    "w-full",
                  )}
                >
                  {plan.cta}
                </Link>
              </div>
            </div>
          ))}
        </div>

        {/* Student / Educator / Nonprofit fair access card */}
        <div className="mt-8 flex flex-col items-start justify-between gap-4 rounded-2xl border border-violet-200 bg-violet-50/60 p-6 sm:flex-row sm:items-center">
          <div className="flex items-start gap-4">
            <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-violet-700 text-white">
              <GraduationCap className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <h3 className="text-base font-bold text-[#0B132B]">
                Student, Educator &amp; Nonprofit Access
              </h3>
              <p className="mt-1 text-sm text-slate-700">
                Using Kaatlo for lectures, study groups, or community education?
                Apply for a free or discounted plan. Applications are reviewed
                manually—never auto-approved.
              </p>
            </div>
          </div>
          <Button variant="secondary" onClick={() => setStudentModalOpen(true)}>
            Apply for Access
          </Button>
        </div>
      </div>

      <Dialog
        open={studentModalOpen}
        onClose={() => setStudentModalOpen(false)}
        title="Student / Educator / Nonprofit Application"
        description="Submit your details for manual review. Applications are reviewed by a human and never auto-approved."
      >
        <form onSubmit={handleStudentPreviewSubmit} className="space-y-4">
          <Alert variant="info">
            Requests are saved for manual review by our team and are never auto-approved.
          </Alert>
          <div>
            <Label htmlFor="stu-name">Full name</Label>
            <Input
              id="stu-name"
              value={applicantName}
              onChange={(e) => setApplicantName(e.target.value)}
              placeholder="Ayesha Siddiqui"
            />
          </div>
          <div>
            <Label htmlFor="stu-email">Institutional or work email</Label>
            <Input
              id="stu-email"
              type="email"
              value={applicantEmail}
              onChange={(e) => setApplicantEmail(e.target.value)}
              placeholder="ayesha@university.edu.pk"
            />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <Label htmlFor="stu-role">Role</Label>
              <select
                id="stu-role"
                value={applicantRole}
                onChange={(e) =>
                  setApplicantRole(e.target.value as "student" | "educator" | "nonprofit")
                }
                className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
              >
                <option value="student">Student</option>
                <option value="educator">Educator</option>
                <option value="nonprofit">Nonprofit</option>
              </select>
            </div>
            <div>
              <Label htmlFor="stu-org">School / Organization</Label>
              <Input
                id="stu-org"
                value={applicantOrg}
                onChange={(e) => setApplicantOrg(e.target.value)}
                placeholder="NUST / Community Lab"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setStudentModalOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={submittingApp}>
              {submittingApp ? "Submitting..." : "Submit Application"}
            </Button>
          </div>
        </form>
      </Dialog>
    </section>
  );
}
