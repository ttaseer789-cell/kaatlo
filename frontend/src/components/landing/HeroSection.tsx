import { ArrowRight, CheckCircle2, Play, ShieldAlert, ShieldCheck, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge } from "@/components/ui/Badge";
import { buttonVariants } from "@/components/ui/Button";
import { DEMO_CLIPS } from "@/data/demoPreviewData";
import { cn } from "@/lib/utils";

export function HeroSection() {
  const [activeClipId, setActiveClipId] = useState(DEMO_CLIPS[0].id);
  const activeClip = DEMO_CLIPS.find((c) => c.id === activeClipId) ?? DEMO_CLIPS[0];

  return (
    <section className="relative overflow-hidden bg-gradient-to-b from-white via-slate-50/70 to-white pt-12 pb-16 sm:pt-16 sm:pb-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
          {/* Left copy column */}
          <div className="lg:col-span-6">
            <Badge variant="teal" className="mb-5 px-3 py-1 text-xs font-semibold">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Clips that keep the full meaning
            </Badge>

            <h1 className="text-4xl font-extrabold tracking-tight text-[#0B132B] sm:text-5xl lg:text-[3.35rem] lg:leading-[1.08]">
              Turn Long Videos Into Shorts That Get Watched.
            </h1>

            <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
              Long videos in, ready-to-post Shorts out. Kaatlo finds complete,
              context-safe moments ranked by usefulness and clarity—never
              clickbait virality—with editable captions in English, Urdu, Hindi,
              and Arabic.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3.5">
              <Link
                to="/signup"
                className={cn(buttonVariants({ variant: "primary", size: "lg" }))}
              >
                Start Creating Free
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
              <a
                href="#how-it-works"
                className={cn(buttonVariants({ variant: "outline", size: "lg" }))}
              >
                See How It Works
              </a>
            </div>

            <ul className="mt-8 grid grid-cols-1 gap-2.5 text-sm text-slate-600 sm:grid-cols-2">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-600 shrink-0" aria-hidden="true" />
                Complete thoughts, never mid-sentence cuts
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-600 shrink-0" aria-hidden="true" />
                Context-safety checks before you post
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-600 shrink-0" aria-hidden="true" />
                30 free minutes · MP4, SRT &amp; VTT export
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-teal-600 shrink-0" aria-hidden="true" />
                Your videos never train AI models
              </li>
            </ul>
          </div>

          {/* Right interactive product preview mockup */}
          <div className="lg:col-span-6">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xl shadow-slate-900/5 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3.5">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-teal-500" aria-hidden="true" />
                  <span className="text-xs font-semibold text-[#0B132B]">
                    Kaatlo Studio Workspace
                  </span>
                </div>
                <Badge variant="violet">Interactive Preview · Demo Data</Badge>
              </div>

              {/* Clip selector pills */}
              <div className="mt-3.5 flex flex-wrap gap-2" role="tablist" aria-label="Demo clip samples">
                {DEMO_CLIPS.map((clip, i) => {
                  const isActive = clip.id === activeClip.id;
                  return (
                    <button
                      key={clip.id}
                      type="button"
                      role="tab"
                      aria-selected={isActive}
                      onClick={() => setActiveClipId(clip.id)}
                      className={cn(
                        "rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                        isActive
                          ? "border-teal-600 bg-teal-50 text-teal-900"
                          : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100",
                      )}
                    >
                      Clip #{i + 1} · {clip.language}
                    </button>
                  );
                })}
              </div>

              {/* Selected clip preview card */}
              <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-12">
                {/* 9:16 mini preview frame */}
                <div className="sm:col-span-5">
                  <div className="relative mx-auto flex aspect-[9/16] max-w-[180px] flex-col justify-between overflow-hidden rounded-xl bg-gradient-to-b from-[#0B132B] via-[#162040] to-[#0B132B] p-3 text-white shadow-inner">
                    <div className="flex items-center justify-between text-[10px] text-slate-300">
                      <span>9:16</span>
                      <span>{activeClip.durationSec}s</span>
                    </div>
                    <div className="flex items-center justify-center">
                      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/15 backdrop-blur-xs">
                        <Play className="h-4 w-4 fill-white text-white ml-0.5" aria-hidden="true" />
                      </span>
                    </div>
                    <div
                      dir={activeClip.isRtl ? "rtl" : "ltr"}
                      className={cn(
                        "rounded-md bg-slate-950/90 px-2.5 py-2 text-center text-[11px] font-semibold leading-snug text-white",
                        activeClip.languageCode === "ur" && "font-rtl-urdu text-xs",
                      )}
                    >
                      {activeClip.captionLines[0]}
                    </div>
                  </div>
                </div>

                {/* Metadata, Value Score, & Context Safety */}
                <div className="flex flex-col justify-between gap-3 sm:col-span-7">
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-[11px] font-medium text-slate-500">
                        {activeClip.startTime} – {activeClip.endTime} · {activeClip.language} ({activeClip.languageConfidence}% conf.)
                      </span>
                      <Badge variant="teal" className="font-semibold">
                        Value Score: {activeClip.valueScore}
                      </Badge>
                    </div>

                    <h2
                      dir={activeClip.isRtl ? "rtl" : "ltr"}
                      className={cn(
                        "mt-2 text-sm font-bold text-[#0B132B]",
                        activeClip.languageCode === "ur" && "font-rtl-urdu text-base",
                      )}
                    >
                      {activeClip.title}
                    </h2>

                    <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                      <span className="font-semibold text-slate-800">Why selected: </span>
                      {activeClip.selectionReason}
                    </p>
                  </div>

                  {/* Context safety transparency panel */}
                  <div
                    className={cn(
                      "rounded-xl border p-3 text-xs",
                      activeClip.contextRisk === "high"
                        ? "border-rose-200 bg-rose-50/70 text-rose-950"
                        : "border-emerald-200 bg-emerald-50/70 text-emerald-950",
                    )}
                  >
                    <div className="flex items-center gap-1.5 font-semibold">
                      {activeClip.contextRisk === "high" ? (
                        <ShieldAlert className="h-3.5 w-3.5 text-rose-600" aria-hidden="true" />
                      ) : (
                        <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
                      )}
                      Context Safety: {activeClip.contextBadge}
                    </div>
                    <p className="mt-1 leading-relaxed">{activeClip.contextReason}</p>
                    {activeClip.suggestedFix && (
                      <p className="mt-1.5 font-medium text-rose-800">
                        Suggested fix: {activeClip.suggestedFix}
                      </p>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
