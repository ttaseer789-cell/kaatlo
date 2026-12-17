import { Captions, Sparkles, UploadCloud } from "lucide-react";

const STEPS = [
  {
    step: "01",
    title: "Upload your long video",
    description:
      "Upload your own MP4 or MOV file directly to private storage—no social link scraping. Confirm ownership and pick Auto-detect or your spoken language.",
    icon: UploadCloud,
  },
  {
    step: "02",
    title: "AI finds complete, safe moments",
    description:
      "Kaatlo transcribes speech with word-level timestamps, groups full thoughts on sentence boundaries, ranks clips by Value Score, and flags any context risks.",
    icon: Sparkles,
  },
  {
    step: "03",
    title: "Edit accessible captions & export",
    description:
      "Refine wording (including RTL Urdu & Arabic), verify WCAG contrast, trim boundaries, and export real 9:16 MP4 clips plus SRT/VTT caption files.",
    icon: Captions,
  },
];

export function HowItWorksSection() {
  return (
    <section id="how-it-works" className="border-t border-slate-200/80 bg-white py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
            How It Works
          </p>
          <h2 className="mt-2 text-3xl font-bold text-[#0B132B] sm:text-4xl">
            From raw long-form recording to honest, ready-to-post Shorts
          </h2>
          <p className="mt-3 text-base text-slate-600">
            Three transparent steps designed so creators, editors, students, and
            educators stay in full control.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 gap-6 md:grid-cols-3">
          {STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.step}
                className="relative rounded-2xl border border-slate-200 bg-slate-50/50 p-6 transition-shadow hover:shadow-md"
              >
                <div className="flex items-center justify-between">
                  <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-[#0B132B] text-white">
                    <Icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <span className="text-sm font-bold text-slate-300">{item.step}</span>
                </div>
                <h3 className="mt-5 text-lg font-bold text-[#0B132B]">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  {item.description}
                </p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
