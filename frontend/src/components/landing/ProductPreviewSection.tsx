import { AlertTriangle, CheckCircle2, Eye, Link2, ShieldAlert, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { DEMO_CLIPS } from "@/data/demoPreviewData";
import { calculateContrastRatio, cn } from "@/lib/utils";

const CAPTION_PRESETS = [
  {
    id: "high_contrast",
    label: "High-Contrast Box",
    fg: "#FFFFFF",
    bg: "#0F172A",
  },
  {
    id: "teal_accent",
    label: "Navy + Teal Highlight",
    fg: "#99F6E4",
    bg: "#0B132B",
  },
  {
    id: "low_contrast_test",
    label: "Low Contrast (Triggers Warning)",
    fg: "#CBD5E1",
    bg: "#F1F5F9",
  },
];

export function ProductPreviewSection() {
  const [selectedClipId, setSelectedClipId] = useState(DEMO_CLIPS[1].id);
  const [presetId, setPresetId] = useState(CAPTION_PRESETS[0].id);

  const clip = DEMO_CLIPS.find((c) => c.id === selectedClipId) ?? DEMO_CLIPS[0];
  const preset = CAPTION_PRESETS.find((p) => p.id === presetId) ?? CAPTION_PRESETS[0];
  const ratio = calculateContrastRatio(preset.fg, preset.bg);
  const lowContrast = ratio < 4.5;

  return (
    <section className="border-t border-slate-200/80 bg-slate-50 py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-2xl">
            <Badge variant="violet" className="mb-3">
              Product Preview · Demo Data
            </Badge>
            <h2 className="text-3xl font-bold text-[#0B132B] sm:text-4xl">
              Inspect Value Scores, Context Safety, and RTL Captions
            </h2>
            <p className="mt-2 text-base text-slate-600">
              Switch between English and Urdu (RTL) demo clips and test Kaatlo&apos;s
              built-in WCAG readability warning.
            </p>
          </div>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left selector & score breakdown */}
          <div className="space-y-4 lg:col-span-7">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {DEMO_CLIPS.map((item) => {
                const active = item.id === clip.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSelectedClipId(item.id)}
                    className={cn(
                      "rounded-2xl border p-4 text-left transition-all cursor-pointer",
                      active
                        ? "border-teal-600 bg-white shadow-md ring-2 ring-teal-600/15"
                        : "border-slate-200 bg-white/70 hover:bg-white",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-500">
                        {item.language}
                      </span>
                      <Badge
                        variant={
                          item.contextRisk === "high"
                            ? "danger"
                            : item.contextRisk === "low"
                              ? "warning"
                              : "safe"
                        }
                      >
                        {item.contextBadge}
                      </Badge>
                    </div>
                    <p
                      dir={item.isRtl ? "rtl" : "ltr"}
                      className={cn(
                        "mt-2 line-clamp-2 text-sm font-bold text-[#0B132B]",
                        item.languageCode === "ur" && "font-rtl-urdu",
                      )}
                    >
                      {item.title}
                    </p>
                    <p className="mt-2 text-xs font-semibold text-teal-700">
                      Value Score: {item.valueScore} / 100
                    </p>
                  </button>
                );
              })}
            </div>

            {/* Detailed transparency card */}
            <div className="rounded-2xl border border-slate-200 bg-white p-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-xs font-medium text-slate-500">
                    Source: {clip.sourceVideoTitle} · {clip.startTime}–{clip.endTime} ({clip.durationSec}s)
                  </p>
                  <h3
                    dir={clip.isRtl ? "rtl" : "ltr"}
                    className={cn(
                      "mt-1 text-lg font-bold text-[#0B132B]",
                      clip.languageCode === "ur" && "font-rtl-urdu text-xl",
                    )}
                  >
                    {clip.title}
                  </h3>
                </div>
                <div className="rounded-xl bg-teal-50 px-3.5 py-2 text-right">
                  <p className="text-[11px] font-semibold uppercase text-teal-700">
                    Value Score
                  </p>
                  <p className="text-xl font-extrabold text-teal-900">
                    {clip.valueScore}
                  </p>
                </div>
              </div>

              <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-3">
                {[
                  ["Standalone clarity", clip.scoreBreakdown.standaloneClarity],
                  ["Thought completeness", clip.scoreBreakdown.thoughtCompleteness],
                  ["Honest hook", clip.scoreBreakdown.honestHook],
                  ["Usefulness", clip.scoreBreakdown.usefulness],
                  ["Storytelling", clip.scoreBreakdown.storytelling],
                  ["Conversational flow", clip.scoreBreakdown.conversationalFlow],
                ].map(([label, score]) => (
                  <div
                    key={String(label)}
                    className="rounded-xl border border-slate-100 bg-slate-50 px-3 py-2"
                  >
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-600">{label}</span>
                      <span className="font-bold text-[#0B132B]">{score}</span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                      <div
                        className="h-full rounded-full bg-teal-600"
                        style={{ width: `${score}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div className="mt-5 space-y-3 text-sm">
                <div className="rounded-xl bg-slate-50 p-3.5">
                  <p className="font-semibold text-[#0B132B]">Why selected</p>
                  <p className="mt-0.5 text-slate-600">{clip.selectionReason}</p>
                </div>

                <div
                  className={cn(
                    "rounded-xl border p-3.5",
                    clip.contextRisk === "high"
                      ? "border-rose-200 bg-rose-50 text-rose-950"
                      : "border-emerald-200 bg-emerald-50 text-emerald-950",
                  )}
                >
                  <div className="flex items-center gap-2 font-semibold">
                    {clip.contextRisk === "high" ? (
                      <ShieldAlert className="h-4 w-4 text-rose-600" aria-hidden="true" />
                    ) : (
                      <ShieldCheck className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                    )}
                    Context Safety: {clip.contextBadge}
                  </div>
                  <p className="mt-1 text-slate-700">{clip.contextReason}</p>
                  {clip.suggestedFix && (
                    <p className="mt-1.5 font-medium text-rose-800">
                      Suggested fix: {clip.suggestedFix}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2 text-xs text-slate-600">
                  <Link2 className="h-3.5 w-3.5 text-teal-600 shrink-0" aria-hidden="true" />
                  <span dir={clip.isRtl ? "rtl" : "ltr"}>
                    Full video link-back line: <strong>{clip.fullVideoNote}</strong>
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Right live RTL & WCAG contrast caption simulator */}
          <div className="rounded-2xl border border-slate-200 bg-white p-6 lg:col-span-5 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-sm font-bold text-[#0B132B]">
                  <Eye className="h-4 w-4 text-teal-600" aria-hidden="true" />
                  Accessible Caption Preview
                </span>
                <Badge variant={lowContrast ? "warning" : "safe"}>
                  Contrast {ratio}:1
                </Badge>
              </div>

              <div className="mt-4 flex flex-wrap gap-2">
                {CAPTION_PRESETS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setPresetId(p.id)}
                    className={cn(
                      "rounded-lg border px-2.5 py-1.5 text-xs font-medium cursor-pointer transition-colors",
                      preset.id === p.id
                        ? "border-[#0B132B] bg-[#0B132B] text-white"
                        : "border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100",
                    )}
                  >
                    {p.label}
                  </button>
                ))}
              </div>

              <div className="mt-5 mx-auto flex aspect-[9/12] max-w-[260px] flex-col justify-between rounded-2xl bg-gradient-to-b from-[#0B132B] via-slate-800 to-[#0B132B] p-4 text-white">
                <div className="flex items-center justify-between text-[11px] text-slate-300">
                  <span>{clip.isRtl ? "RTL Active" : "LTR Active"}</span>
                  <span>{clip.language}</span>
                </div>

                <div
                  dir={clip.isRtl ? "rtl" : "ltr"}
                  style={{ color: preset.fg, backgroundColor: preset.bg }}
                  className={cn(
                    "rounded-xl px-3.5 py-3 text-center text-sm font-semibold shadow-md transition-colors",
                    clip.languageCode === "ur" && "font-rtl-urdu text-base",
                  )}
                >
                  {clip.captionLines.map((line) => (
                    <div key={line}>{line}</div>
                  ))}
                </div>

                <div className="rounded-lg bg-white/10 px-2.5 py-1.5 text-center text-[10px] text-slate-200">
                  Key takeaway: <span dir={clip.isRtl ? "rtl" : "ltr"}>{clip.keyTakeaway}</span>
                </div>
              </div>
            </div>

            <div className="mt-5">
              {lowContrast ? (
                <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                  <AlertTriangle className="mt-0.5 h-4 w-4 text-amber-600 shrink-0" aria-hidden="true" />
                  <span>
                    <strong>Low contrast warning ({ratio}:1):</strong> Below WCAG AA 4.5:1.
                    Pick a darker background or brighter text so viewers can read comfortably.
                  </span>
                </div>
              ) : (
                <div className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-950">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 text-emerald-600 shrink-0" aria-hidden="true" />
                  <span>
                    <strong>WCAG AA passed ({ratio}:1):</strong> High-contrast captions
                    ready for deaf, hard-of-hearing, and muted viewers.
                  </span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
