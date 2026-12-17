export type ContextRisk = "none" | "low" | "high";

export type ProjectStatus =
  | "Uploaded"
  | "Queued"
  | "Transcribing"
  | "Analyzing"
  | "Generating Clips"
  | "Completed"
  | "Failed";

export interface DemoClip {
  id: string;
  title: string;
  sourceVideoTitle: string;
  language: string;
  languageCode: "en" | "ur" | "ar";
  isRtl: boolean;
  languageConfidence: number;
  startTime: string;
  endTime: string;
  durationSec: number;
  valueScore: number;
  scoreBreakdown: {
    standaloneClarity: number;
    thoughtCompleteness: number;
    honestHook: number;
    usefulness: number;
    storytelling: number;
    conversationalFlow: number;
  };
  selectionReason: string;
  keyTakeaway: string;
  contextRisk: ContextRisk;
  contextBadge: "Safe" | "Check context" | "Needs attention";
  contextReason: string;
  suggestedFix?: string;
  captionLines: string[];
  fullVideoNote: string;
}

export interface DemoProject {
  id: string;
  title: string;
  fileName: string;
  durationLabel: string;
  language: string;
  status: ProjectStatus;
  clipsCount: number;
  createdAt: string;
}

export const DEMO_CLIPS: DemoClip[] = [
  {
    id: "demo-clip-en",
    title: "Why Active Recall Beats Passive Rereading",
    sourceVideoTitle: "University Study Science Lecture (42m)",
    language: "English",
    languageCode: "en",
    isRtl: false,
    languageConfidence: 99,
    startTime: "04:12",
    endTime: "04:48",
    durationSec: 36,
    valueScore: 91.4,
    scoreBreakdown: {
      standaloneClarity: 94,
      thoughtCompleteness: 95,
      honestHook: 84,
      usefulness: 96,
      storytelling: 82,
      conversationalFlow: 92,
    },
    selectionReason:
      "Presents a complete cause-and-effect explanation with an actionable 10-minute study step.",
    keyTakeaway:
      "Testing yourself on a blank page builds stronger recall than rereading highlighted notes.",
    contextRisk: "none",
    contextBadge: "Safe",
    contextReason:
      "Opens and closes on full sentences; speaker affirms the same conclusion throughout the lecture.",
    captionLines: [
      "Familiarity is not the same as real memory.",
      "Close the book and try active recall instead.",
    ],
    fullVideoNote: "Watch the full 42-minute study science session on our channel.",
  },
  {
    id: "demo-clip-ur",
    title: "پہلے بنیاد مضبوط کریں، پھر فریم ورکس سیکھیں",
    sourceVideoTitle: "Software Foundations Talk — Urdu (28m)",
    language: "Urdu",
    languageCode: "ur",
    isRtl: true,
    languageConfidence: 88,
    startTime: "11:05",
    endTime: "11:39",
    durationSec: 34,
    valueScore: 88.2,
    scoreBreakdown: {
      standaloneClarity: 90,
      thoughtCompleteness: 91,
      honestHook: 82,
      usefulness: 92,
      storytelling: 80,
      conversationalFlow: 89,
    },
    selectionReason:
      "Answers a core student dilemma completely without losing the speaker's nuance on fundamentals.",
    keyTakeaway:
      "ڈیٹا اسٹرکچرز اور صاف کوڈ کی سمجھ ہر نئی ٹیکنالوجی سیکھنا آسان بنا دیتی ہے۔",
    contextRisk: "none",
    contextBadge: "Safe",
    contextReason:
      "Self-contained advice; the surrounding discussion reinforces the same guidance.",
    captionLines: [
      "فریم ورکس ہر دو سال بعد بدل جاتے ہیں،",
      "لیکن بنیادی اصول ہمیشہ کام آتے ہیں۔",
    ],
    fullVideoNote: "مکمل پروگرامنگ سیشن دیکھنے کے لیے اصل ویڈیو کا لنک دیکھیں۔",
  },
  {
    id: "demo-clip-risk",
    title: "The Five-Hour Sleep Productivity Myth",
    sourceVideoTitle: "Creator Burnout & Deep Work Podcast (56m)",
    language: "English",
    languageCode: "en",
    isRtl: false,
    languageConfidence: 98,
    startTime: "19:20",
    endTime: "19:47",
    durationSec: 27,
    valueScore: 76.5,
    scoreBreakdown: {
      standaloneClarity: 74,
      thoughtCompleteness: 68,
      honestHook: 85,
      usefulness: 80,
      storytelling: 78,
      conversationalFlow: 79,
    },
    selectionReason:
      "Addresses a widely shared creator productivity claim with clear audience interest.",
    keyTakeaway:
      "Include the speaker's rebuttal so viewers do not think sleep restriction is endorsed.",
    contextRisk: "high",
    contextBadge: "Needs attention",
    contextReason:
      "The first 12 seconds quote hustle influencers saying rest is weakness; the speaker rejects this right after 19:47.",
    suggestedFix: "Extend end by +14s (to 20:01) to include the speaker's evidence-based rebuttal.",
    captionLines: [
      "Some influencers say resting is a sign of weakness —",
      "but let me be clear: that advice is dangerously wrong.",
    ],
    fullVideoNote: "Watch the full podcast episode for sleep research citations.",
  },
];

export const DEMO_PROJECTS: DemoProject[] = [
  {
    id: "proj-1",
    title: "CS-101 Cognitive Study Lecture",
    fileName: "cs101-study-lecture.mp4",
    durationLabel: "42m 18s",
    language: "English",
    status: "Completed",
    clipsCount: 8,
    createdAt: "Demo · Sample 1",
  },
  {
    id: "proj-2",
    title: "Urdu Software Engineering Q&A",
    fileName: "urdu-foundations-qa.mov",
    durationLabel: "28m 40s",
    language: "Urdu (RTL)",
    status: "Completed",
    clipsCount: 6,
    createdAt: "Demo · Sample 2",
  },
  {
    id: "proj-3",
    title: "Creator Burnout Podcast Ep. 14",
    fileName: "podcast-ep14-master.mp4",
    durationLabel: "56m 02s",
    language: "English",
    status: "Analyzing",
    clipsCount: 0,
    createdAt: "Demo · Sample 3",
  },
  {
    id: "proj-4",
    title: "Arabic Design Systems Workshop",
    fileName: "arabic-workshop-cut.mp4",
    durationLabel: "35m 15s",
    language: "Arabic (RTL)",
    status: "Failed",
    clipsCount: 0,
    createdAt: "Demo · Sample 4",
  },
];
