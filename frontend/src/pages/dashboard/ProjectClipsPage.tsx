import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  ChevronDown,
  Columns2,
  Copy,
  Download,
  Edit3,
  LayoutGrid,
  List,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { projectsApi, withDownloadParam, type ClipRecord } from "@/api/projectsApi";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import {
  detectClipCaptionLanguage,
  resolveTextNodeDirection,
} from "@/lib/captionScript";
import { cn } from "@/lib/utils";

const SCORE_LABELS: Array<[string, string]> = [
  ["standalone_clarity", "Standalone clarity"],
  ["thought_completeness", "Thought completeness"],
  ["honest_hook", "Honest hook"],
  ["usefulness", "Usefulness"],
  ["storytelling", "Storytelling"],
  ["conversational_flow", "Conversational flow"],
];

function ScoreBreakdownPanel({ scores }: { scores: Record<string, number> }) {
  return (
    <div className="grid grid-cols-2 gap-2 rounded-xl border border-slate-100 bg-slate-50 p-3 sm:grid-cols-3">
      {SCORE_LABELS.map(([key, label]) => {
        const val = Number(scores?.[key] ?? 0);
        return (
          <div key={key} className="text-xs">
            <div className="flex items-center justify-between gap-1">
              <span className="text-slate-600 truncate">{label}</span>
              <span className="font-bold text-[#0B132B]">{val}</span>
            </div>
            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
              <div className="h-full rounded-full bg-teal-600" style={{ width: `${val}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

function ContextSafetyBox({
  clip,
  detectedLanguage,
}: {
  clip: ClipRecord;
  detectedLanguage?: string | null;
}) {
  const variant =
    clip.context_risk === "high"
      ? "border-rose-200 bg-rose-50/70 text-rose-950"
      : clip.context_risk === "low"
        ? "border-amber-200 bg-amber-50/70 text-amber-950"
        : "border-emerald-200 bg-emerald-50/70 text-emerald-950";

  const label =
    clip.context_risk === "high"
      ? "Needs attention"
      : clip.context_risk === "low"
        ? "Check context"
        : "Safe";

  const reasonDir = resolveTextNodeDirection(clip.context_reason, detectedLanguage);
  const fixDir = resolveTextNodeDirection(clip.context_suggested_fix, detectedLanguage);

  return (
    <div dir="ltr" className={cn("rounded-xl border p-3 text-xs", variant)}>
      <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
        <span className="inline-flex items-center gap-1.5">
          {clip.context_risk === "none" ? (
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
          ) : (
            <ShieldAlert className="h-3.5 w-3.5 text-rose-600" aria-hidden="true" />
          )}
          Context Safety: {label}
        </span>
        {clip.context_auto_fix_applied && (
          <Badge variant="outline">Auto-expanded safely</Badge>
        )}
      </div>
      <p
        dir={reasonDir.dir}
        style={{ unicodeBidi: "plaintext" }}
        className={cn("mt-1 leading-relaxed", reasonDir.fontClass)}
      >
        {clip.context_reason}
      </p>
      {clip.context_suggested_fix && (
        <p className="mt-1 font-medium" dir="ltr">
          <span>Suggested fix: </span>
          <span
            dir={fixDir.dir}
            style={{ unicodeBidi: "isolate" }}
            className={fixDir.fontClass}
          >
            {clip.context_suggested_fix}
          </span>
        </p>
      )}
    </div>
  );
}

export function ProjectClipsPage() {
  const { projectId = "" } = useParams();
  const { pushToast } = useToast();

  const [layout, setLayout] = useState<"grid" | "list">("grid");
  const [compareMode, setCompareMode] = useState(false);
  const [selectedCompareIds, setSelectedCompareIds] = useState<string[]>([]);
  const [expandedScoresId, setExpandedScoresId] = useState<string | null>(null);

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => projectsApi.get(projectId),
    enabled: Boolean(projectId),
  });

  const clipsQuery = useQuery({
    queryKey: ["project-clips", projectId],
    queryFn: () => projectsApi.listClips(projectId),
    enabled: Boolean(projectId),
  });

  const project = projectQuery.data;
  const clips = clipsQuery.data ?? [];
  const sampleCues = clips.flatMap((c) =>
    c.captions_json?.length ? c.captions_json : [{ text: c.transcript_excerpt }],
  );
  const projectLangInfo = detectClipCaptionLanguage(sampleCues, project?.detected_language);
  const projectDetectedLang = project?.detected_language ?? projectLangInfo.code;

  function toggleCompareClip(id: string) {
    setSelectedCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= 2) return [prev[1], id];
      return [...prev, id];
    });
  }

  function copyFullVideoNote(text: string) {
    void navigator.clipboard?.writeText(text);
    pushToast({ kind: "success", title: "Copied 'Watch the full video' description line" });
  }

  const comparedClips = clips.filter((c) => selectedCompareIds.includes(c.id));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            to="/dashboard/projects"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:underline mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to My Projects
          </Link>
          <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">
            {project?.title ?? "Project Clips"}
          </h1>
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-slate-600">
            <span>{clips.length} ranked clips (by Value Score, never virality)</span>
            {project?.detected_language && (
              <Badge variant="teal">
                Detected: {projectLangInfo.label} (
                {Math.round((project.language_confidence ?? project.language_probability ?? 0) * 100)}%)
              </Badge>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={compareMode ? "secondary" : "outline"}
            size="sm"
            onClick={() => {
              setCompareMode((v) => !v);
              if (!compareMode && clips.length >= 2) {
                setSelectedCompareIds([clips[0].id, clips[1].id]);
              }
            }}
          >
            <Columns2 className="h-4 w-4" aria-hidden="true" />
            {compareMode ? "Exit Compare" : "Compare Side-by-Side"}
          </Button>

          <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1">
            <button
              type="button"
              onClick={() => setLayout("grid")}
              aria-label="Grid view"
              aria-pressed={layout === "grid"}
              className={cn(
                "rounded-md p-1.5 cursor-pointer",
                layout === "grid" ? "bg-[#0B132B] text-white" : "text-slate-600",
              )}
            >
              <LayoutGrid className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setLayout("list")}
              aria-label="List view"
              aria-pressed={layout === "list"}
              className={cn(
                "rounded-md p-1.5 cursor-pointer",
                layout === "list" ? "bg-[#0B132B] text-white" : "text-slate-600",
              )}
            >
              <List className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>

      {project?.transcript_warning && (
        <Alert variant="warning" title="Transcription Quality Notice">
          {project.transcript_warning}
        </Alert>
      )}

      {(projectQuery.isError || clipsQuery.isError) && (
        <Alert variant="error" title="Could not load clips">
          Check your connection or return to My Projects.
        </Alert>
      )}

      {compareMode && (
        <Card className="p-5 border-teal-200 bg-teal-50/30 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-[#0B132B]">
                Side-by-Side Clip Comparison
              </h2>
              <p className="text-xs text-slate-600">
                Select up to 2 clips below to compare Value Score, context safety, and framing.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {clips.map((c) => {
                const selected = selectedCompareIds.includes(c.id);
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => toggleCompareClip(c.id)}
                    className={cn(
                      "rounded-lg border px-2.5 py-1 text-xs font-medium cursor-pointer",
                      selected
                        ? "border-teal-600 bg-teal-600 text-white"
                        : "border-slate-200 bg-white text-slate-700",
                    )}
                  >
                    #{c.clip_index} ({c.value_score})
                  </button>
                );
              })}
            </div>
          </div>

          {comparedClips.length > 0 && (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {comparedClips.map((c) => (
                <div
                  key={c.id}
                  className="rounded-xl border border-slate-200 bg-white p-4 space-y-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-sm font-bold text-[#0B132B]">
                      #{c.clip_index} · {c.title}
                    </h3>
                    <Badge variant="teal">Value Score: {c.value_score}</Badge>
                  </div>
                  <div className="relative mx-auto w-full sm:max-w-[220px] aspect-[9/16] overflow-hidden rounded-xl bg-black">
                    <video
                      src={c.video_url}
                      controls
                      playsInline
                      preload="metadata"
                      className="h-full w-full object-contain"
                    />
                  </div>
                  <ScoreBreakdownPanel scores={c.score_breakdown} />
                  <p className="text-xs text-slate-700">
                    <strong>Why selected:</strong> {c.selection_reason}
                  </p>
                  <ContextSafetyBox clip={c} detectedLanguage={projectDetectedLang} />
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {clipsQuery.isLoading ? (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {Array.from({ length: 2 }).map((_, i) => (
            <Card key={i} className="p-5 space-y-3">
              <Skeleton className="h-64 w-full" />
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-12 w-full" />
            </Card>
          ))}
        </div>
      ) : clips.length === 0 ? (
        <Card className="p-10 text-center">
          <p className="text-base font-semibold text-[#0B132B]">No generated clips yet</p>
          <p className="mt-1 text-sm text-slate-600">
            Process the video first from My Projects to generate ranked clips.
          </p>
        </Card>
      ) : (
        <div
          className={cn(
            layout === "grid"
              ? "grid grid-cols-1 gap-6 lg:grid-cols-2"
              : "flex flex-col gap-5",
          )}
        >
          {clips.map((clip) => {
            const expanded = expandedScoresId === clip.id;
            const clipCaptionLang =
              ((clip.caption_style?.caption_language as string | undefined) || projectDetectedLang);
            const clipCues = clip.captions_json?.length
              ? clip.captions_json
              : [{ text: clip.transcript_excerpt }];
            const clipLangInfo = detectClipCaptionLanguage(clipCues, clipCaptionLang);
            const titleDir = resolveTextNodeDirection(clip.title, projectDetectedLang);
            const reasonDir = resolveTextNodeDirection(clip.selection_reason, projectDetectedLang);
            const excerptDir =
              clip.caption_style?.rtl_override === true
                ? {
                    dir: "rtl" as const,
                    fontClass:
                      clipLangInfo.code === "ur" ? "font-rtl-urdu" : "font-rtl-arabic",
                  }
                : clip.caption_style?.rtl_override === false
                  ? { dir: "ltr" as const, fontClass: "" }
                  : resolveTextNodeDirection(clip.transcript_excerpt, clipCaptionLang);
            const takeawayDir = resolveTextNodeDirection(clip.key_takeaway, projectDetectedLang);
            const fullNoteDir = resolveTextNodeDirection(clip.full_video_note, projectDetectedLang);

            return (
              <Card key={clip.id} dir="ltr" className="p-5 flex flex-col justify-between gap-4">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-12">
                  {/* Responsive 9:16 video preview: full width on mobile, phone-shaped on desktop */}
                  <div className="sm:col-span-5 flex flex-col items-center">
                    <div className="relative w-full sm:max-w-[240px] lg:max-w-[260px] aspect-[9/16] overflow-hidden rounded-2xl bg-black shadow-md">
                      <video
                        src={clip.video_url}
                        controls
                        playsInline
                        preload="metadata"
                        className="h-full w-full object-contain"
                      />
                    </div>
                  </div>

                  {/* Clip metadata, scores, context safety */}
                  <div className="sm:col-span-7 space-y-3" dir="ltr">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-medium text-slate-500">
                        Clip #{clip.clip_index} · {clip.start_seconds.toFixed(1)}s –{" "}
                        {clip.end_seconds.toFixed(1)}s ({clip.duration_seconds.toFixed(1)}s)
                      </span>
                      <button
                        type="button"
                        onClick={() => setExpandedScoresId(expanded ? null : clip.id)}
                        className="inline-flex items-center gap-1 rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 text-xs font-bold text-teal-900 cursor-pointer hover:bg-teal-100"
                      >
                        Value Score: {clip.value_score}
                        <ChevronDown
                          className={cn(
                            "h-3.5 w-3.5 transition-transform",
                            expanded && "rotate-180",
                          )}
                        />
                      </button>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline">
                        Framing:{" "}
                        {(clip.framing_mode ??
                          (clip.caption_style?.framing_mode as string) ??
                          "auto"
                        ).toUpperCase()}
                      </Badge>
                    </div>

                    <h2
                      dir={titleDir.dir}
                      style={{ unicodeBidi: "plaintext" }}
                      className={cn(
                        "text-base font-bold text-[#0B132B]",
                        titleDir.fontClass,
                      )}
                    >
                      {clip.title}
                    </h2>

                    {expanded && <ScoreBreakdownPanel scores={clip.score_breakdown} />}

                    <p className="text-xs leading-relaxed text-slate-700" dir="ltr">
                      <strong className="text-[#0B132B]">Why selected: </strong>
                      <span
                        dir={reasonDir.dir}
                        style={{ unicodeBidi: "isolate" }}
                        className={reasonDir.fontClass}
                      >
                        {clip.selection_reason}
                      </span>
                    </p>

                    <ContextSafetyBox clip={clip} detectedLanguage={projectDetectedLang} />

                    <div
                      dir="ltr"
                      className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs text-slate-700"
                    >
                      <p className="font-semibold text-slate-500 mb-1" dir="ltr">
                        Caption Excerpt ({clipLangInfo.label} ·{" "}
                        {excerptDir.dir.toUpperCase()})
                      </p>
                      <p
                        dir={excerptDir.dir}
                        style={{ unicodeBidi: "plaintext" }}
                        className={cn(
                          "line-clamp-3",
                          excerptDir.fontClass,
                          excerptDir.dir === "rtl" && "text-sm",
                        )}
                      >
                        {clip.transcript_excerpt}
                      </p>
                    </div>

                    {clip.key_takeaway && (
                      <p className="text-xs text-slate-600" dir="ltr">
                        <strong>Key takeaway: </strong>
                        <span
                          dir={takeawayDir.dir}
                          style={{ unicodeBidi: "isolate" }}
                          className={takeawayDir.fontClass}
                        >
                          {clip.key_takeaway}
                        </span>
                      </p>
                    )}

                    <div
                      dir="ltr"
                      className="flex items-center justify-between gap-2 rounded-lg border border-slate-100 bg-slate-50 px-3 py-1.5 text-[11px] text-slate-600"
                    >
                      <span className="truncate">
                        Full video line:{" "}
                        <span
                          dir={fullNoteDir.dir}
                          style={{ unicodeBidi: "isolate" }}
                          className={fullNoteDir.fontClass}
                        >
                          {clip.full_video_note}
                        </span>
                      </span>
                      <button
                        type="button"
                        onClick={() => copyFullVideoNote(clip.full_video_note)}
                        aria-label="Copy Watch the full video text"
                        className="shrink-0 text-teal-700 hover:text-teal-900 cursor-pointer"
                      >
                        <Copy className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                </div>

                {/* Action footer */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                  <Link
                    to={`/dashboard/projects/${projectId}/clips/${clip.id}/edit`}
                    className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
                  >
                    <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                    Edit Captions &amp; Trim
                  </Link>

                  <div className="flex flex-wrap items-center gap-2">
                    <a
                      href={withDownloadParam(clip.video_url)}
                      download
                      className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
                    >
                      <Download className="h-3.5 w-3.5" aria-hidden="true" />
                      MP4
                    </a>
                    <a
                      href={withDownloadParam(clip.srt_url)}
                      download
                      className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
                    >
                      SRT
                    </a>
                    <a
                      href={withDownloadParam(clip.vtt_url)}
                      download
                      className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
                    >
                      VTT
                    </a>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
