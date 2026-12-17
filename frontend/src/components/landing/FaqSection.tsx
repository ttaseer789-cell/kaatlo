import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { cn } from "@/lib/utils";

const FAQS = [
  {
    q: "How does Kaatlo's context safety check work?",
    a: "For every candidate clip, Kaatlo inspects the surrounding transcript sentences before and after the clip. If the speaker is quoting an opposing view they refute seconds later, or skipping an essential condition, Kaatlo either expands the clip safely on sentence boundaries or displays a clear 'Check context' / 'Needs attention' warning so nothing is silently misrepresented.",
  },
  {
    q: "Which languages are supported, and how accurate are captions?",
    a: "Kaatlo supports multilingual transcription and captions including English, Urdu, Hindi, and Arabic (with right-to-left rendering for Urdu and Arabic). We display the detected language and confidence score, and show an explicit warning when confidence is low—we never claim 100% automatic accuracy, so every word can be edited before export.",
  },
  {
    q: "What happens to my uploaded videos?",
    a: "You keep full ownership of your content. Uploaded videos are stored privately with short-lived signed URLs, are never used to train AI models, and deleting a project or account permanently removes the source video, extracted audio, clips, and exports from storage.",
  },
  {
    q: "Can I upload YouTube links?",
    a: "No. To respect creator rights and copyright rules, Kaatlo accepts direct MP4 and MOV uploads of videos you own or have permission to repurpose.",
  },
  {
    q: "How do unused rollover minutes work?",
    a: "Unused minutes from a billing period carry over to the next period once and expire at the end of that following period. Carried-over minutes are always spent before your current-period minutes.",
  },
];

export function FaqSection() {
  const [openIdx, setOpenIdx] = useState<number | null>(0);

  return (
    <section className="border-t border-slate-200/80 bg-slate-50 py-16 sm:py-24">
      <div className="mx-auto max-w-3xl px-4 sm:px-6 lg:px-8">
        <div className="text-center">
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
            FAQ
          </p>
          <h2 className="mt-2 text-3xl font-bold text-[#0B132B] sm:text-4xl">
            Honest answers before you upload
          </h2>
        </div>

        <div className="mt-10 space-y-3">
          {FAQS.map((item, idx) => {
            const isOpen = openIdx === idx;
            return (
              <div
                key={item.q}
                className="rounded-2xl border border-slate-200 bg-white"
              >
                <button
                  type="button"
                  aria-expanded={isOpen}
                  onClick={() => setOpenIdx(isOpen ? null : idx)}
                  className="flex w-full items-center justify-between gap-4 px-6 py-4 text-left cursor-pointer"
                >
                  <span className="text-base font-semibold text-[#0B132B]">
                    {item.q}
                  </span>
                  <ChevronDown
                    className={cn(
                      "h-4 w-4 shrink-0 text-slate-500 transition-transform duration-150",
                      isOpen && "rotate-180",
                    )}
                    aria-hidden="true"
                  />
                </button>
                {isOpen && (
                  <div className="border-t border-slate-100 px-6 py-4 text-sm leading-relaxed text-slate-600">
                    {item.a}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
