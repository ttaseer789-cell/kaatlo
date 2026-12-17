import { BookOpen, Film, GraduationCap, Video } from "lucide-react";

const AUDIENCES = [
  {
    title: "Creators & YouTubers",
    subtitle: "Speed and quality",
    description:
      "Upload once and get 5–10 value-ranked Shorts with honest hooks, context checks, and link-back text for podcasts, interviews, and long-form channels.",
    icon: Video,
  },
  {
    title: "Video Editors",
    subtitle: "Control and handoff",
    description:
      "Get fast, clean first-cut clips with precise trim controls, word-level caption editing, SRT/VTT exports, and organized multi-project filtering.",
    icon: Film,
  },
  {
    title: "Students",
    subtitle: "Low cost and simplicity",
    description:
      "Turn lectures, project demos, and study talks into concise study clips with transcripts and key takeaways—backed by a Free tier and Student access.",
    icon: GraduationCap,
  },
  {
    title: "Educators",
    subtitle: "Clarity and completeness",
    description:
      "Teach one complete idea per clip with accessible high-contrast captions in English, Urdu, Hindi, or Arabic without losing academic context.",
    icon: BookOpen,
  },
];

export function BuiltForSection() {
  return (
    <section className="border-t border-slate-200/80 bg-white py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
            Built For
          </p>
          <h2 className="mt-2 text-3xl font-bold text-[#0B132B] sm:text-4xl">
            Thoughtful workflows for every kind of storyteller
          </h2>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {AUDIENCES.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="flex flex-col rounded-2xl border border-slate-200 bg-slate-50/40 p-6"
              >
                <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-violet-50 text-violet-700">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 text-lg font-bold text-[#0B132B]">{item.title}</h3>
                <p className="text-xs font-semibold uppercase tracking-wide text-teal-700 mt-0.5">
                  {item.subtitle}
                </p>
                <p className="mt-3 text-sm leading-relaxed text-slate-600">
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
