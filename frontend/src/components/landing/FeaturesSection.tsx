import {
  Award,
  Captions,
  FileVideo,
  Globe,
  MessageSquareQuote,
  Scissors,
  ShieldAlert,
  Smartphone,
} from "lucide-react";

const FEATURES = [
  {
    title: "AI clip detection",
    description:
      "Finds 5 to 10 self-contained moments aligned strictly to sentence and thought boundaries—never mid-sentence.",
    icon: Scissors,
  },
  {
    title: "Ranked by value & clarity",
    description:
      "Scores clarity, thought completeness, honest hooks, usefulness, storytelling, and flow into a transparent Value Score.",
    icon: Award,
  },
  {
    title: "Why each clip was selected",
    description:
      "Every recommended clip shows a clear one-line explanation and full rubric breakdown—never a black-box score.",
    icon: MessageSquareQuote,
  },
  {
    title: "Context-safety warnings",
    description:
      "Inspects the transcript before and after each clip to flag missing rebuttals or conditions, with suggested boundary fixes.",
    icon: ShieldAlert,
  },
  {
    title: "Multilingual transcription",
    description:
      "Word-level timestamps and language detection for English, Urdu, Hindi, Arabic, and more—with honest low-confidence warnings.",
    icon: Globe,
  },
  {
    title: "Editable, accessible captions",
    description:
      "Edit wording, pick high-contrast styles with WCAG warnings, and preview RTL Urdu/Arabic scripts accurately.",
    icon: Captions,
  },
  {
    title: "Vertical 9:16 formatting",
    description:
      "Converts widescreen lectures, interviews, and podcasts into 1080×1920 vertical clips with speaker-aware framing.",
    icon: Smartphone,
  },
  {
    title: "Real MP4, SRT & VTT export",
    description:
      "Download burned-in 9:16 MP4 videos ready to publish, plus clean SRT/VTT caption files for editors and accessibility.",
    icon: FileVideo,
  },
];

export function FeaturesSection() {
  return (
    <section id="features" className="border-t border-slate-200/80 bg-slate-50 py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
            Capabilities
          </p>
          <h2 className="mt-2 text-3xl font-bold text-[#0B132B] sm:text-4xl">
            Built for accuracy, accessibility, and editorial control
          </h2>
          <p className="mt-3 text-base text-slate-600">
            Every feature reinforces one rule: a short clip should be useful,
            complete, and faithful to the original speaker.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.title}
                className="rounded-2xl border border-slate-200 bg-white p-5 transition-all hover:border-teal-200 hover:shadow-sm"
              >
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 text-base font-bold text-[#0B132B]">
                  {feat.title}
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                  {feat.description}
                </p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
