import type { CaptionCue } from "@/api/projectsApi";

export type CaptionScript = "ur" | "ar" | "hi" | "en";

export interface ResolvedCaptionScript {
  script: CaptionScript;
  dir: "rtl" | "ltr";
  fontClass: string;
  fontFamily: string;
  lineHeight: number;
  label: string;
}

const RTL_LANGS = new Set(["ar", "ur", "fa", "he", "ps", "sd"]);
const DEVANAGARI_RE = /[\u0900-\u097F]/;
const ARABIC_SCRIPT_RE = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]/;
const URDU_SPECIFIC_RE = /[ٹڈڑںےہھپچژگک]/;
const HEBREW_RE = /[\u0590-\u05FF]/;
const LATIN_RE = /[A-Za-z]/;

function normalizeLangBase(lang?: string | null): string {
  return (lang || "en").toLowerCase().split(/[-_]/)[0].trim() || "en";
}

function normalizeScript(base: string): CaptionScript {
  if (base === "ur") return "ur";
  if (base === "ar" || base === "fa" || base === "ps" || base === "sd" || base === "he") return "ar";
  if (base === "hi") return "hi";
  return "en";
}

export function hasLatin(text: string): boolean {
  return LATIN_RE.test(text);
}

export function hasDevanagari(text: string): boolean {
  return DEVANAGARI_RE.test(text);
}

export function hasRtlScript(text: string): boolean {
  return ARABIC_SCRIPT_RE.test(text) || HEBREW_RE.test(text);
}

export function isPredominantlyLatin(text: string): boolean {
  return hasLatin(text) && !hasDevanagari(text) && !hasRtlScript(text);
}

export function detectTextScript(text: string, asrLang?: string | null): CaptionScript {
  const asrBase = normalizeLangBase(asrLang);
  if (hasDevanagari(text)) {
    return "hi";
  }
  if (hasRtlScript(text)) {
    // Prioritize ASR-detected language between Urdu and Arabic rather than guessing from script alone
    if (asrBase === "ur") return "ur";
    if (asrBase === "ar" || asrBase === "fa" || asrBase === "ps" || asrBase === "sd") return "ar";
    return URDU_SPECIFIC_RE.test(text) ? "ur" : "ar";
  }
  if (isPredominantlyLatin(text)) {
    // Predominantly Latin English text must NEVER be labelled Hindi/Urdu/Arabic
    return "en";
  }
  return normalizeScript(asrBase);
}

function buildResolvedScript(script: CaptionScript, dir: "rtl" | "ltr"): ResolvedCaptionScript {
  switch (script) {
    case "ur":
      return {
        script: "ur",
        dir,
        fontClass: "font-rtl-urdu",
        fontFamily: '"Noto Nastaliq Urdu", "Noto Naskh Arabic", "Tahoma", serif',
        lineHeight: 2.0,
        label: "Urdu (UR)",
      };
    case "ar":
      return {
        script: "ar",
        dir,
        fontClass: "font-rtl-arabic",
        fontFamily: '"Noto Naskh Arabic", "Tahoma", sans-serif',
        lineHeight: 1.75,
        label: "Arabic (AR)",
      };
    case "hi":
      return {
        script: "hi",
        dir,
        fontClass: "font-ltr-devanagari",
        fontFamily: '"Noto Sans Devanagari", "Nirmala UI", "Mangal", sans-serif',
        lineHeight: 1.55,
        label: "Hindi (HI)",
      };
    default:
      return {
        script: "en",
        dir,
        fontClass: "",
        fontFamily: '"Inter", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
        lineHeight: 1.35,
        label: "English (EN)",
      };
  }
}

export function resolveCueScript(
  text: string,
  detectedLanguage: string | null | undefined,
  rtlOverride: "auto" | "rtl" | "ltr",
): ResolvedCaptionScript {
  const asrBase = normalizeLangBase(detectedLanguage);
  let script = detectTextScript(text, detectedLanguage);

  let dir: "rtl" | "ltr";
  if (rtlOverride === "rtl") {
    dir = "rtl";
    if (script === "en") {
      script = asrBase === "ur" ? "ur" : "ar";
    }
  } else if (rtlOverride === "ltr") {
    dir = "ltr";
  } else {
    const rtlInText = hasRtlScript(text);
    const fallbackIsRtl = text.trim() === "" && RTL_LANGS.has(asrBase);
    dir = rtlInText || fallbackIsRtl ? "rtl" : "ltr";
  }

  return buildResolvedScript(script, dir);
}

export function resolveTextNodeDirection(
  text: string | null | undefined,
  asrLang?: string | null,
): { dir: "rtl" | "ltr"; fontClass: string; fontFamily: string } {
  const value = text ?? "";
  if (!hasRtlScript(value)) {
    const script: CaptionScript = hasDevanagari(value) ? "hi" : "en";
    const resolved = buildResolvedScript(script, "ltr");
    return { dir: "ltr", fontClass: resolved.fontClass, fontFamily: resolved.fontFamily };
  }
  const script = detectTextScript(value, asrLang);
  const resolved = buildResolvedScript(script, "rtl");
  return { dir: "rtl", fontClass: resolved.fontClass, fontFamily: resolved.fontFamily };
}

export function detectClipCaptionLanguage(
  cues: Array<{ text: string }>,
  detectedLanguage?: string | null,
): { code: CaptionScript; label: string; isRtl: boolean } {
  const combinedText = cues
    .map((c) => c.text.trim())
    .filter(Boolean)
    .join(" ");
  const asrBase = normalizeLangBase(detectedLanguage);

  if (!combinedText) {
    const chosen = normalizeScript(asrBase);
    const resolved = buildResolvedScript(chosen, RTL_LANGS.has(chosen) ? "rtl" : "ltr");
    return { code: resolved.script, label: resolved.label, isRtl: resolved.dir === "rtl" };
  }

  // English / Latin transcript must NEVER show "Hindi (HI)" even if ASR initially guessed low-conf 'hi'
  if (isPredominantlyLatin(combinedText)) {
    const resolved = buildResolvedScript("en", "ltr");
    return { code: "en", label: resolved.label, isRtl: false };
  }

  // Count non-Latin script hits across cues
  const counts: Record<CaptionScript, number> = { ur: 0, ar: 0, hi: 0, en: 0 };
  for (const cue of cues) {
    const trimmed = cue.text.trim();
    if (!trimmed) continue;
    const s = detectTextScript(trimmed, detectedLanguage);
    counts[s] += 1;
  }

  let chosen: CaptionScript = normalizeScript(asrBase);
  if (counts.ur > 0 || counts.ar > 0 || counts.hi > 0) {
    // Only pick Hindi if Devanagari is actually present; pick Urdu vs Arabic via ASR code when present
    if (counts.hi >= counts.ur && counts.hi >= counts.ar && counts.hi > 0) {
      chosen = "hi";
    } else if (asrBase === "ur" && counts.ur > 0) {
      chosen = "ur";
    } else if ((asrBase === "ar" || asrBase === "fa" || asrBase === "ps" || asrBase === "sd") && counts.ar > 0) {
      chosen = "ar";
    } else {
      chosen = counts.ur >= counts.ar ? "ur" : "ar";
    }
  } else {
    chosen = "en";
  }

  const resolved = buildResolvedScript(chosen, chosen === "ur" || chosen === "ar" ? "rtl" : "ltr");
  return {
    code: resolved.script,
    label: resolved.label,
    isRtl: resolved.dir === "rtl",
  };
}

export function findActiveCue(
  cues: CaptionCue[],
  time: number,
): { cue: CaptionCue; index: number } | null {
  for (let i = 0; i < cues.length; i += 1) {
    const cue = cues[i];
    if (cue.text.trim().length > 0 && time >= cue.start && time <= cue.end) {
      return { cue, index: i };
    }
  }
  return null;
}
