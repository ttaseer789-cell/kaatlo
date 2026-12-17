import { Check, X } from "lucide-react";

const CONTRASTS = [
  {
    ordinary: "Optimizes for sensational 'viral scores' and outrage bait",
    kaatlo: "Ranks by Value Score: standalone clarity, completeness, and usefulness",
  },
  {
    ordinary: "Slices mid-sentence or cuts off the speaker's rebuttal",
    kaatlo: "Aligns strictly to complete thoughts and flags out-of-context risks",
  },
  {
    ordinary: "Treats captions as an afterthought or breaks RTL scripts",
    kaatlo: "Built-in WCAG contrast warnings, SRT/VTT export, and Urdu/Arabic RTL",
  },
  {
    ordinary: "Uses fake countdowns, hidden cancellations, and unclear data rights",
    kaatlo: "One-click cancel, rollover minutes, and zero AI training on your videos",
  },
];

export function WhyDifferentSection() {
  return (
    <section className="border-t border-slate-200/80 bg-[#0B132B] py-16 text-white sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-5">
            <p className="text-xs font-semibold uppercase tracking-wider text-teal-400">
              Why Kaatlo Is Different
            </p>
            <h2 className="mt-2 text-3xl font-bold text-white sm:text-4xl">
              Short-form reach without sacrificing truth or context
            </h2>
            <p className="mt-4 text-base leading-relaxed text-slate-300">
              Most clipping tools chase engagement even when cutting a sentence in
              half reverses what the speaker meant. Kaatlo is built on the opposite
              principle: <strong className="text-white">clips that keep the full meaning.</strong>
            </p>
            <div className="mt-6 rounded-xl border border-white/10 bg-white/5 p-4 text-sm text-slate-200">
              Every exported clip also includes optional{" "}
              <span className="font-semibold text-teal-300">
                &ldquo;Watch the full video&rdquo;
              </span>{" "}
              description text and an end-card line so viewers can always find the
              complete talk.
            </div>
          </div>

          <div className="lg:col-span-7">
            <div className="space-y-3">
              {CONTRASTS.map((row) => (
                <div
                  key={row.kaatlo}
                  className="grid grid-cols-1 gap-3 rounded-2xl border border-white/10 bg-[#162040]/70 p-4 sm:grid-cols-2"
                >
                  <div className="flex items-start gap-2.5 text-sm text-slate-300">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-rose-500/20 text-rose-300">
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                    </span>
                    <span>{row.ordinary}</span>
                  </div>
                  <div className="flex items-start gap-2.5 text-sm font-medium text-white">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-teal-500/20 text-teal-300">
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    </span>
                    <span>{row.kaatlo}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
