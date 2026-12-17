import { BookOpen, Globe, Mail, ShieldAlert, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { SUPPORT_EMAIL } from "@/api/supportApi";
import { useSupportContact } from "@/components/support/SupportContactProvider";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";

const TOPICS = [
  {
    title: "Value Score (Never Virality)",
    body: "Clips are scored across 6 dimensions: standalone clarity, thought completeness, honest hook, usefulness, storytelling, and conversational flow.",
    icon: Sparkles,
  },
  {
    title: "Context-Safety Badges",
    body: "Safe, Check context, and Needs attention badges inspect surrounding sentences so you never accidentally publish a quote out of context.",
    icon: ShieldAlert,
  },
  {
    title: "Multilingual & RTL Captions",
    body: "Supports English, Urdu, Hindi, and Arabic with right-to-left (RTL) preview, WCAG contrast checks, and SRT/VTT caption downloads for editors.",
    icon: Globe,
  },
  {
    title: "Creator Ownership & Legal Drafts",
    body: "You own your uploaded content. Review our draft Terms and Privacy Policy or reach out regarding copyright takedown questions.",
    icon: BookOpen,
  },
];

export function HelpPage() {
  const { openSupportModal } = useSupportContact();

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">
          Help &amp; Support
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Guides on Kaatlo&apos;s impact principles, caption accessibility, and support contact.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {TOPICS.map((t) => {
          const Icon = t.icon;
          return (
            <Card key={t.title}>
              <CardHeader>
                <div className="flex items-center gap-2.5">
                  <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <CardTitle className="text-base">{t.title}</CardTitle>
                </div>
              </CardHeader>
              <CardContent>
                <CardDescription>{t.body}</CardDescription>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card className="p-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-bold text-[#0B132B]">
            Copyright Complaints &amp; Support
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Contact our team or review our{" "}
            <Link to="/terms" className="text-teal-700 underline">
              Terms (Draft)
            </Link>{" "}
            and{" "}
            <Link to="/privacy" className="text-teal-700 underline">
              Privacy Policy (Draft)
            </Link>
            .
          </p>
        </div>
        <button
          type="button"
          onClick={() => openSupportModal("support")}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 cursor-pointer"
        >
          <Mail className="h-4 w-4 text-teal-600" aria-hidden="true" />
          {SUPPORT_EMAIL}
        </button>
      </Card>
    </div>
  );
}
