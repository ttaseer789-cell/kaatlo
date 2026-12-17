import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Download,
  Film,
  Languages,
  Plus,
  Save,
  Scissors,
  Trash2,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "@/api/client";
import {
  projectsApi,
  withDownloadParam,
  type CaptionCue,
  type ClipExportMeta,
  type FramingMode,
} from "@/api/projectsApi";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input, Label } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import {
  detectClipCaptionLanguage,
  findActiveCue,
  resolveCueScript,
  resolveTextNodeDirection,
} from "@/lib/captionScript";
import { calculateContrastRatio, cn } from "@/lib/utils";

export function ClipEditorPage() {
  const { projectId = "", clipId = "" } = useParams();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const detailQuery = useQuery({
    queryKey: ["clip-detail", projectId, clipId],
    queryFn: () => projectsApi.getClip(projectId, clipId),
    enabled: Boolean(projectId && clipId),
  });

  const clip = detailQuery.data;

  // Editable form state synced when clip loads
  const [title, setTitle] = useState("");
  const [startSec, setStartSec] = useState(0);
  const [endSec, setEndSec] = useState(10);
  const [cues, setCues] = useState<CaptionCue[]>([]);
  const [preset, setPreset] = useState<"high_contrast_box" | "clean_outline" | "minimal_bottom">(
    "high_contrast_box",
  );
  const [fontSize, setFontSize] = useState(58);
  const [fontName, setFontName] = useState("");
  const [primaryColor, setPrimaryColor] = useState("#FFFFFF");
  const [backgroundColor, setBackgroundColor] = useState("#0F172A");
  const [outlineColor, setOutlineColor] = useState("#0F172A");
  const [position, setPosition] = useState<"bottom" | "center" | "top">("bottom");
  const [framingMode, setFramingMode] = useState<FramingMode>("auto");
  const [savedFramingMode, setSavedFramingMode] = useState<FramingMode>("auto");
  const [rtlOverride, setRtlOverride] = useState<"auto" | "rtl" | "ltr">("auto");
  const [keyTakeaway, setKeyTakeaway] = useState("");
  const [endCardText, setEndCardText] = useState("");
  const [fullVideoNote, setFullVideoNote] = useState("");

  const [dirty, setDirty] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [exportMeta, setExportMeta] = useState<ClipExportMeta | null>(null);
  const [exportVersion, setExportVersion] = useState(() => Date.now());
  const [targetLang, setTargetLang] = useState<"en" | "ur" | "ar" | "hi">("ur");
  const videoRef = useRef<HTMLVideoElement | null>(null);

  useEffect(() => {
    if (!clip) return;
    setTitle(clip.title);
    setStartSec(clip.start_seconds);
    setEndSec(clip.end_seconds);
    setCues(clip.captions_json ?? []);
    const st = (clip.caption_style ?? {}) as Record<string, unknown>;
    setPreset(
      (st.preset as "high_contrast_box" | "clean_outline" | "minimal_bottom") ||
        "high_contrast_box",
    );
    setFontSize(Number(st.font_size ?? 58));
    setFontName(String(st.font_name ?? ""));
    setPrimaryColor(String(st.primary_color ?? "#FFFFFF"));
    setBackgroundColor(String(st.background_color ?? "#0F172A"));
    setOutlineColor(String(st.outline_color ?? "#0F172A"));
    setPosition((st.position as "bottom" | "center" | "top") || "bottom");
    const rawFraming = (clip.framing_mode ?? st.framing_mode ?? "auto") as string;
    const resolvedFraming: FramingMode =
      rawFraming === "fill" || rawFraming === "fit" ? rawFraming : "auto";
    setFramingMode(resolvedFraming);
    setSavedFramingMode(resolvedFraming);
    if (st.rtl_override === true) setRtlOverride("rtl");
    else if (st.rtl_override === false) setRtlOverride("ltr");
    else setRtlOverride("auto");
    setKeyTakeaway(clip.key_takeaway ?? "");
    setEndCardText(clip.end_card_text ?? "");
    setFullVideoNote(clip.full_video_note ?? "");
    const activeCaptionLang = (
      (st.caption_language as string | undefined) ||
      clip.detected_language ||
      "en"
    )
      .toLowerCase()
      .split("-")[0];
    setTargetLang(activeCaptionLang === "ur" ? "en" : "ur");
    setDirty(false);
  }, [clip]);

  const effectiveCaptionLang =
    ((clip?.caption_style as Record<string, unknown> | undefined)?.caption_language as
      | string
      | undefined) || clip?.detected_language;
  const detectedBase = (effectiveCaptionLang || "en").toLowerCase().split("-")[0];
  const clipLangInfo = detectClipCaptionLanguage(cues, effectiveCaptionLang);
  const isRtl =
    rtlOverride === "rtl" ? true : rtlOverride === "ltr" ? false : clipLangInfo.isRtl;
  const headerLangLabel =
    rtlOverride === "rtl"
      ? "RTL"
      : rtlOverride === "ltr"
        ? "LTR"
        : isRtl
          ? "RTL"
          : "LTR";
  const endCardDir = resolveTextNodeDirection(endCardText, effectiveCaptionLang);
  const titleDir = resolveTextNodeDirection(title, clip?.detected_language);
  const takeawayDir = resolveTextNodeDirection(keyTakeaway, clip?.detected_language);
  const fullNoteDir = resolveTextNodeDirection(fullVideoNote, clip?.detected_language);

  const bgRef = preset === "high_contrast_box" ? backgroundColor : outlineColor;
  const contrastRatio = calculateContrastRatio(primaryColor, bgRef);
  const lowContrast = contrastRatio < 4.5;
  const durationSec = Math.max(0, Number((endSec - startSec).toFixed(2)));
  const maxSource = clip?.source_duration_seconds ?? Math.max(60, endSec + 10);

  function buildPayload() {
    const existingCaptionLang = (clip?.caption_style as Record<string, unknown> | undefined)
      ?.caption_language;
    return {
      title: title.trim() || "Untitled Clip",
      start_seconds: Number(startSec.toFixed(2)),
      end_seconds: Number(endSec.toFixed(2)),
      captions_json: cues,
      caption_style: {
        preset,
        font_name: fontName.trim() || null,
        font_size: fontSize,
        primary_color: primaryColor,
        background_color: backgroundColor,
        background_opacity: 0.85,
        outline_color: outlineColor,
        outline_width: 3,
        position,
        framing_mode: framingMode,
        rtl_override: rtlOverride === "auto" ? null : rtlOverride === "rtl",
        caption_language: existingCaptionLang ?? null,
        end_card_text: endCardText.trim() || null,
      },
      framing_mode: framingMode,
      key_takeaway: keyTakeaway,
      end_card_text: endCardText,
      full_video_note: fullVideoNote,
    };
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      // Persist edits and immediately re-render the playable 9:16 MP4 + SRT/VTT
      await projectsApi.updateClip(projectId, clipId, buildPayload());
      return projectsApi.exportClip(projectId, clipId);
    },
    onSuccess: (res) => {
      queryClient.setQueryData(["clip-detail", projectId, clipId], res.clip);
      void queryClient.invalidateQueries({ queryKey: ["project-clips", projectId] });
      setSavedFramingMode(framingMode);
      setExportMeta(res.export_meta);
      setExportVersion(Date.now());
      setDirty(false);
      pushToast({ kind: "success", title: "Changes saved & applied to video" });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Save failed",
        description: err instanceof ApiError ? err.message : "Could not save clip changes.",
      });
    },
  });

  const exportMutation = useMutation({
    mutationFn: async () => {
      // Persist any unsaved edits first, then trigger real FFmpeg MP4 + SRT/VTT export
      await projectsApi.updateClip(projectId, clipId, buildPayload());
      return projectsApi.exportClip(projectId, clipId);
    },
    onSuccess: (res) => {
      queryClient.setQueryData(["clip-detail", projectId, clipId], res.clip);
      void queryClient.invalidateQueries({ queryKey: ["project-clips", projectId] });
      setSavedFramingMode(framingMode);
      setExportMeta(res.export_meta);
      setExportVersion(Date.now());
      setDirty(false);
      pushToast({
        kind: "success",
        title: "9:16 MP4 exported",
        description: `${res.export_meta.width}×${res.export_meta.height} · ${res.export_meta.duration_seconds.toFixed(1)}s`,
      });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Export failed",
        description: err instanceof ApiError ? err.message : "FFmpeg export failed.",
      });
    },
  });

  const translateMutation = useMutation({
    mutationFn: () => projectsApi.translateClipCaptions(projectId, clipId, targetLang),
    onSuccess: (res) => {
      queryClient.setQueryData(["clip-detail", projectId, clipId], res.clip);
      void queryClient.invalidateQueries({ queryKey: ["project-clips", projectId] });
      setSavedFramingMode(framingMode);
      setExportMeta(res.export_meta);
      setExportVersion(Date.now());
      setDirty(false);
      pushToast({
        kind: "success",
        title: `Captions translated to ${targetLang.toUpperCase()} & applied to video`,
      });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Translation failed",
        description:
          err instanceof ApiError ? err.message : "Could not translate clip captions.",
      });
    },
  });

  function nudgeStart(delta: number) {
    setStartSec((prev) => {
      const next = Math.max(0, Math.min(endSec - 2.0, Number((prev + delta).toFixed(2))));
      setDirty(true);
      return next;
    });
  }

  function nudgeEnd(delta: number) {
    setEndSec((prev) => {
      const next = Math.min(
        maxSource,
        Math.max(startSec + 2.0, Number((prev + delta).toFixed(2))),
      );
      setDirty(true);
      return next;
    });
  }

  // Keyboard nudging for video editors: [ / ] nudge start, , / . nudge end
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "[") {
        e.preventDefault();
        nudgeStart(-0.2);
      } else if (e.key === "]") {
        e.preventDefault();
        nudgeStart(0.2);
      } else if (e.key === ",") {
        e.preventDefault();
        nudgeEnd(-0.2);
      } else if (e.key === ".") {
        e.preventDefault();
        nudgeEnd(0.2);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  const activeMatch = findActiveCue(cues, currentTime);
  const activeCue = activeMatch?.cue ?? null;
  const activeCueIndex = activeMatch?.index ?? -1;
  const activeScript = activeCue
    ? resolveCueScript(activeCue.text, effectiveCaptionLang, rtlOverride)
    : null;
  const showEndCard = Boolean(endCardText.trim()) && durationSec >= 2.5 && currentTime >= durationSec - 3.0;
  const isBusy = saveMutation.isPending || exportMutation.isPending || translateMutation.isPending;

  const isSourceNativePortrait =
    Boolean(clip?.source_width && clip?.source_height) &&
    Math.abs((clip?.source_width ?? 16) / (clip?.source_height ?? 9) - 9 / 16) <= 0.04;
  const needsExport = dirty || framingMode !== savedFramingMode;
  const useCleanSourcePreview = needsExport && Boolean(clip?.source_video_url);
  const showBlurredFitPreview =
    useCleanSourcePreview &&
    (framingMode === "fit" || (framingMode === "auto" && !isSourceNativePortrait));
  const showFillPreview = useCleanSourcePreview && framingMode === "fill";

  // Smooth 60fps cue sync while video is playing so short cues (<1s) highlight cleanly
  useEffect(() => {
    let rafId: number | null = null;
    const syncLoop = () => {
      const vid = videoRef.current;
      if (vid && !vid.paused && !vid.ended) {
        const rel = useCleanSourcePreview ? Math.max(0, vid.currentTime - startSec) : vid.currentTime;
        setCurrentTime(rel);
        if (useCleanSourcePreview && vid.currentTime >= endSec) {
          vid.pause();
        }
        rafId = window.requestAnimationFrame(syncLoop);
      }
    };
    const vid = videoRef.current;
    const onPlay = () => {
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      rafId = window.requestAnimationFrame(syncLoop);
    };
    const onPauseOrEnd = () => {
      if (rafId !== null) {
        window.cancelAnimationFrame(rafId);
        rafId = null;
      }
    };
    if (vid) {
      vid.addEventListener("play", onPlay);
      vid.addEventListener("pause", onPauseOrEnd);
      vid.addEventListener("ended", onPauseOrEnd);
    }
    return () => {
      onPauseOrEnd();
      if (vid) {
        vid.removeEventListener("play", onPlay);
        vid.removeEventListener("pause", onPauseOrEnd);
        vid.removeEventListener("ended", onPauseOrEnd);
      }
    };
  }, [useCleanSourcePreview, startSec, endSec, exportVersion]);

  if (detailQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Skeleton className="h-[460px] lg:col-span-5" />
          <Skeleton className="h-[460px] lg:col-span-7" />
        </div>
      </div>
    );
  }

  if (detailQuery.isError || !clip) {
    return (
      <Alert variant="error" title="Could not load clip editor">
        This clip does not exist or you do not have access to it.
      </Alert>
    );
  }

  const videoSrc = clip.video_url.includes("?")
    ? `${clip.video_url}&v=${exportVersion}`
    : `${clip.video_url}?v=${exportVersion}`;
  const liveSourceFragmentUrl = clip.source_video_url
    ? `${clip.source_video_url}#t=${startSec.toFixed(1)},${endSec.toFixed(1)}`
    : "";

  function seekToCueStart(cueStart: number) {
    const targetClipTime = Math.max(0, cueStart);
    setCurrentTime(targetClipTime);
    if (videoRef.current) {
      videoRef.current.currentTime = useCleanSourcePreview
        ? startSec + targetClipTime
        : targetClipTime;
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <Link
            to={`/dashboard/projects/${projectId}/clips`}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-700 hover:underline mb-1.5"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to {clip.project_title} Clips
          </Link>
          <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">
            Caption Editor &amp; Trimmer
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">
            Clip #{clip.clip_index} · Value Score {clip.value_score} · Detected:{" "}
            {clipLangInfo.label} · {isRtl ? "RTL Mode Active" : "LTR Mode"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            disabled={isBusy}
            onClick={() => saveMutation.mutate()}
          >
            <Save className="h-4 w-4" aria-hidden="true" />
            {saveMutation.isPending ? "Saving & Applying..." : dirty ? "Save Changes*" : "Save Changes"}
          </Button>
          <Button
            disabled={isBusy}
            onClick={() => exportMutation.mutate()}
          >
            <Film className="h-4 w-4" aria-hidden="true" />
            {exportMutation.isPending ? "Exporting 9:16 MP4..." : "Save & Export 9:16 MP4"}
          </Button>
        </div>
      </div>

      {clip.transcript_warning && (
        <Alert variant="warning" title="Transcription Confidence Notice">
          {clip.transcript_warning}
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left column: Live 9:16 video + caption overlay preview + Export links */}
        <div className="lg:col-span-5 space-y-4">
          <Card className="p-5 space-y-4 lg:sticky lg:top-20">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                9:16 Live Preview
              </span>
              <Badge variant={lowContrast ? "warning" : "safe"}>
                Contrast {contrastRatio}:1
              </Badge>
            </div>

            <div className="relative mx-auto w-full sm:max-w-[300px] lg:max-w-[320px] aspect-[9/16] overflow-hidden rounded-2xl bg-black shadow-lg">
              {useCleanSourcePreview ? (
                <>
                  {showBlurredFitPreview && (
                    <video
                      key={`bg-${liveSourceFragmentUrl}`}
                      src={liveSourceFragmentUrl}
                      muted
                      playsInline
                      preload="metadata"
                      aria-hidden="true"
                      className="pointer-events-none absolute inset-0 h-full w-full scale-110 object-cover blur-xl brightness-75"
                    />
                  )}
                  <video
                    data-testid="clip-preview-video"
                    key={`fg-${liveSourceFragmentUrl}-${framingMode}`}
                    ref={videoRef}
                    src={liveSourceFragmentUrl}
                    controls
                    playsInline
                    preload="metadata"
                    onLoadedMetadata={(e) => {
                      if (startSec > 0 && e.currentTarget.currentTime < startSec) {
                        e.currentTarget.currentTime = startSec;
                      }
                      const t = e.currentTarget.currentTime - startSec;
                      setCurrentTime(Math.max(0, t));
                    }}
                    onSeeked={(e) => {
                      const t = e.currentTarget.currentTime - startSec;
                      setCurrentTime(Math.max(0, t));
                    }}
                    onTimeUpdate={(e) => {
                      const t = e.currentTarget.currentTime - startSec;
                      setCurrentTime(Math.max(0, t));
                    }}
                    className={cn(
                      "relative z-10 h-full w-full",
                      showFillPreview ? "object-cover" : "object-contain",
                    )}
                  />
                  <span className="pointer-events-none absolute left-2.5 top-2.5 z-20 rounded-full bg-slate-900/80 px-2.5 py-0.5 text-[10px] font-semibold text-teal-300 backdrop-blur-xs">
                    Live preview · Click Save Changes to burn into MP4
                  </span>
                </>
              ) : (
                <video
                  data-testid="clip-preview-video"
                  key={videoSrc}
                  ref={videoRef}
                  src={videoSrc}
                  controls
                  playsInline
                  preload="metadata"
                  onLoadedMetadata={(e) => setCurrentTime(e.currentTarget.currentTime)}
                  onSeeked={(e) => setCurrentTime(e.currentTarget.currentTime)}
                  onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                  className="h-full w-full object-contain"
                />
              )}

              {/* Live preview overlay reflecting ONLY the active cue for currentTime */}
              {activeCue && activeScript && (
                <div
                  className={cn(
                    "pointer-events-none absolute inset-x-3 z-20 flex justify-center",
                    position === "top"
                      ? "top-8"
                      : position === "center"
                        ? "top-1/2 -translate-y-1/2"
                        : "bottom-14",
                  )}
                >
                  <div
                    data-testid="live-caption-overlay"
                    data-caption-script={activeScript.script}
                    dir={activeScript.dir}
                    style={{
                      color: primaryColor,
                      backgroundColor:
                        preset === "high_contrast_box" ? backgroundColor : "transparent",
                      textShadow:
                        preset !== "high_contrast_box"
                          ? `0 2px 6px ${outlineColor}`
                          : undefined,
                      fontSize: `${Math.max(12, Math.round(fontSize * 0.25))}px`,
                      fontFamily: activeScript.fontFamily,
                      lineHeight: activeScript.lineHeight,
                      unicodeBidi: "plaintext",
                    }}
                    className={cn(
                      "max-w-full rounded-lg text-center font-semibold shadow-sm break-words [overflow-wrap:anywhere] whitespace-pre-wrap",
                      activeScript.script === "ur"
                        ? "px-3.5 py-2.5"
                        : activeScript.dir === "rtl"
                          ? "px-3 py-2"
                          : "px-2.5 py-1.5",
                      activeScript.fontClass,
                    )}
                  >
                    {activeCue.text}
                  </div>
                </div>
              )}

              {showEndCard && (
                <div className="pointer-events-none absolute inset-x-4 top-4 z-20 flex justify-center">
                  <div
                    dir={endCardDir.dir}
                    style={{ unicodeBidi: "plaintext" }}
                    className={cn(
                      "rounded-md bg-slate-900/90 px-2.5 py-1 text-[11px] font-medium text-slate-100",
                      endCardDir.fontClass,
                    )}
                  >
                    {endCardText}
                  </div>
                </div>
              )}
            </div>

            {exportMeta && (
              <Alert variant="success" title="Export Verified via FFprobe">
                <p className="text-xs">
                  {exportMeta.width}×{exportMeta.height} · {exportMeta.duration_seconds.toFixed(1)}s ·
                  Framing: {exportMeta.crop_strategy} · Font: {exportMeta.font_used} ·{" "}
                  {exportMeta.is_rtl ? "RTL" : "LTR"} ·{" "}
                  {exportMeta.watermarked ? "Watermarked (Free)" : "Watermark-free"}
                </p>
              </Alert>
            )}

            <div className="flex flex-wrap justify-center gap-2 pt-1">
              <a
                href={withDownloadParam(`${clip.video_url}&v=${exportVersion}`)}
                download
                className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Download MP4
              </a>
              <a
                href={withDownloadParam(`${clip.srt_url}&v=${exportVersion}`)}
                download
                className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
              >
                Download SRT
              </a>
              <a
                href={withDownloadParam(`${clip.vtt_url}&v=${exportVersion}`)}
                download
                className={cn(buttonVariants({ variant: "outline", size: "sm" }))}
              >
                Download VTT
              </a>
            </div>
          </Card>
        </div>

        {/* Right column: Trim controls, Caption Cue editor, Style/WCAG, Takeaway & End-card */}
        <div className="lg:col-span-7 space-y-5">
          {/* Trim Controls */}
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Scissors className="h-4 w-4 text-teal-600" aria-hidden="true" />
                  Trim Clip Window
                </CardTitle>
                <Badge variant="teal">Duration: {durationSec.toFixed(2)}s</Badge>
              </div>
              <CardDescription>
                Nudge boundaries precisely with buttons or keyboard shortcuts (
                <code>[</code> / <code>]</code> for start, <code>,</code> / <code>.</code> for end).
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="trim-start">Start (seconds)</Label>
                  <Input
                    id="trim-start"
                    type="number"
                    step="0.1"
                    min={0}
                    max={Math.max(0, endSec - 2)}
                    value={startSec}
                    onChange={(e) => {
                      setStartSec(Number(e.target.value));
                      setDirty(true);
                    }}
                  />
                  <div className="flex gap-1.5">
                    {[-0.5, -0.1, 0.1, 0.5].map((d) => (
                      <Button
                        key={d}
                        variant="outline"
                        size="sm"
                        onClick={() => nudgeStart(d)}
                      >
                        {d > 0 ? `+${d}s` : `${d}s`}
                      </Button>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <Label htmlFor="trim-end">End (seconds)</Label>
                  <Input
                    id="trim-end"
                    type="number"
                    step="0.1"
                    min={startSec + 2}
                    max={maxSource}
                    value={endSec}
                    onChange={(e) => {
                      setEndSec(Number(e.target.value));
                      setDirty(true);
                    }}
                  />
                  <div className="flex gap-1.5">
                    {[-0.5, -0.1, 0.1, 0.5].map((d) => (
                      <Button
                        key={d}
                        variant="outline"
                        size="sm"
                        onClick={() => nudgeEnd(d)}
                      >
                        {d > 0 ? `+${d}s` : `${d}s`}
                      </Button>
                    ))}
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Caption Text Editor (timing preserved) */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <div>
                <CardTitle className="text-base">
                  Caption Text ({clipLangInfo.label} · {headerLangLabel})
                </CardTitle>
                <CardDescription>
                  Edit caption wording for each cue window. Click a cue timestamp to jump the preview.
                </CardDescription>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  const lastEnd = cues[cues.length - 1]?.end ?? 0;
                  const nextStart = Number(Math.max(0, Math.min(lastEnd, Math.max(0, durationSec - 0.5))).toFixed(2));
                  const nextEnd = Number(
                    Math.max(nextStart + 0.5, Math.min(Math.max(durationSec, nextStart + 2.5), lastEnd + 2.5)).toFixed(2),
                  );
                  setCues((prev) => [
                    ...prev,
                    {
                      start: nextStart,
                      end: nextEnd,
                      text: isRtl ? "نئی کیپشن لائن" : "New caption cue",
                    },
                  ]);
                  setDirty(true);
                }}
              >
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                Add Cue
              </Button>
            </CardHeader>
            <CardContent className="space-y-3">
              {/* Generate captions in another language */}
              <div
                dir="ltr"
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-teal-200/80 bg-teal-50/50 p-3"
              >
                <div className="flex items-center gap-2 text-xs text-slate-700">
                  <Languages className="h-4 w-4 text-teal-700 shrink-0" aria-hidden="true" />
                  <span className="font-semibold text-[#0B132B]">
                    Generate captions in another language:
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    aria-label="Target caption language"
                    value={targetLang}
                    disabled={isBusy}
                    onChange={(e) =>
                      setTargetLang(e.target.value as "en" | "ur" | "ar" | "hi")
                    }
                    className="h-8 rounded-lg border border-slate-300 bg-white px-2.5 text-xs font-medium text-slate-900"
                  >
                    <option value="ur">Urdu (UR · RTL)</option>
                    <option value="ar">Arabic (AR · RTL)</option>
                    <option value="hi">Hindi (HI)</option>
                    <option value="en">English (EN)</option>
                  </select>
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    disabled={isBusy || cues.length === 0}
                    onClick={() => translateMutation.mutate()}
                  >
                    {translateMutation.isPending ? "Translating..." : "Translate & Apply"}
                  </Button>
                </div>
              </div>

              {cues.map((cue, idx) => {
                const cueScript = resolveCueScript(cue.text, effectiveCaptionLang, rtlOverride);
                const isCueActive = idx === activeCueIndex;
                return (
                  <div
                    key={idx}
                    className={cn(
                      "flex flex-col gap-2 rounded-xl border p-3 sm:flex-row sm:items-center transition-colors",
                      isCueActive
                        ? "border-teal-500 bg-teal-50/40 ring-1 ring-teal-500/30"
                        : "border-slate-200 bg-slate-50/70",
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => seekToCueStart(cue.start)}
                      title="Jump preview to this cue"
                      className="shrink-0 text-left text-xs font-mono text-slate-600 hover:text-teal-700 w-28 cursor-pointer"
                    >
                      {cue.start.toFixed(1)}s – {cue.end.toFixed(1)}s
                    </button>
                    <Input
                      dir={cueScript.dir}
                      data-cue-script={cueScript.script}
                      value={cue.text}
                      aria-label={`Caption cue ${idx + 1}`}
                      style={{ fontFamily: cueScript.fontFamily }}
                      onChange={(e) => {
                        const val = e.target.value;
                        setCues((prev) =>
                          prev.map((item, i) => (i === idx ? { ...item, text: val } : item)),
                        );
                        setDirty(true);
                      }}
                      className={cn(
                        cueScript.fontClass,
                        cueScript.script === "ur" && "text-base h-12",
                        (cueScript.script === "ar" || cueScript.script === "hi") && "text-base h-11",
                      )}
                    />
                    <button
                      type="button"
                      aria-label={`Delete caption cue ${idx + 1}`}
                      onClick={() => {
                        setCues((prev) => prev.filter((_, i) => i !== idx));
                        setDirty(true);
                      }}
                      className="self-end sm:self-center rounded-lg p-2 text-rose-600 hover:bg-rose-50 cursor-pointer"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* Caption Style & Contrast Warning */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Framing, Caption Style &amp; Accessibility</CardTitle>
              <CardDescription>
                Choose how horizontal/square sources fit 9:16, customize captions, and verify WCAG contrast.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Label htmlFor="framing-mode" className="mb-0">
                    9:16 Video Framing
                  </Label>
                  <Badge variant="outline">
                    {framingMode === "auto"
                      ? "Auto (Smart)"
                      : framingMode === "fit"
                        ? "Fit + Blur"
                        : "Fill Crop"}
                  </Badge>
                </div>
                <div
                  id="framing-mode"
                  role="group"
                  aria-label="Video framing mode"
                  className="grid grid-cols-3 gap-2"
                >
                  {(
                    [
                      ["auto", "Auto"],
                      ["fill", "Fill"],
                      ["fit", "Fit"],
                    ] as const
                  ).map(([mode, label]) => (
                    <button
                      key={mode}
                      type="button"
                      aria-pressed={framingMode === mode}
                      onClick={() => {
                        setFramingMode(mode);
                        setDirty(true);
                      }}
                      className={cn(
                        "rounded-lg border px-3 py-2 text-xs font-semibold transition-colors cursor-pointer",
                        framingMode === mode
                          ? "border-[#0B132B] bg-[#0B132B] text-white"
                          : "border-slate-200 bg-white text-slate-700 hover:bg-slate-100",
                      )}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <p className="text-[11px] leading-relaxed text-slate-600">
                  {framingMode === "auto"
                    ? "Auto keeps full 9:16 video intact, face-tracks talking heads, and uses Fit + Blur for screen recordings, slides, and square video."
                    : framingMode === "fit"
                      ? "Fit scales the full frame to 1080px wide, centered over a blurred copy of the video so nothing on screen is ever cropped."
                      : "Fill crops the center or detected speaker face vertically to fill 1080×1920 edge-to-edge."}
                </p>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <Label htmlFor="style-preset">Preset</Label>
                  <select
                    id="style-preset"
                    value={preset}
                    onChange={(e) => {
                      setPreset(
                        e.target.value as
                          | "high_contrast_box"
                          | "clean_outline"
                          | "minimal_bottom",
                      );
                      setDirty(true);
                    }}
                    className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  >
                    <option value="high_contrast_box">High-Contrast Box</option>
                    <option value="clean_outline">Clean Outline</option>
                    <option value="minimal_bottom">Minimal Bottom</option>
                  </select>
                </div>

                <div>
                  <Label htmlFor="style-position">Vertical position</Label>
                  <select
                    id="style-position"
                    value={position}
                    onChange={(e) => {
                      setPosition(e.target.value as "bottom" | "center" | "top");
                      setDirty(true);
                    }}
                    className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  >
                    <option value="bottom">Bottom (Safe)</option>
                    <option value="center">Center</option>
                    <option value="top">Top</option>
                  </select>
                </div>

                <div>
                  <Label htmlFor="style-rtl">Text direction (RTL)</Label>
                  <select
                    id="style-rtl"
                    value={rtlOverride}
                    onChange={(e) => {
                      setRtlOverride(e.target.value as "auto" | "rtl" | "ltr");
                      setDirty(true);
                    }}
                    className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm"
                  >
                    <option value="auto">Auto ({detectedBase.toUpperCase()})</option>
                    <option value="rtl">Force RTL (Urdu/Arabic)</option>
                    <option value="ltr">Force LTR</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div>
                  <Label htmlFor="style-size">Font size ({fontSize}px)</Label>
                  <input
                    id="style-size"
                    type="range"
                    min={36}
                    max={88}
                    value={fontSize}
                    onChange={(e) => {
                      setFontSize(Number(e.target.value));
                      setDirty(true);
                    }}
                    className="w-full accent-teal-600 mt-2"
                  />
                </div>

                <div>
                  <Label htmlFor="style-fg">Text color</Label>
                  <div className="flex items-center gap-2">
                    <input
                      id="style-fg"
                      type="color"
                      value={primaryColor}
                      onChange={(e) => {
                        setPrimaryColor(e.target.value);
                        setDirty(true);
                      }}
                      className="h-10 w-12 rounded border border-slate-300 cursor-pointer"
                    />
                    <Input
                      value={primaryColor}
                      onChange={(e) => {
                        setPrimaryColor(e.target.value);
                        setDirty(true);
                      }}
                      aria-label="Text color hex"
                    />
                  </div>
                </div>

                <div>
                  <Label htmlFor="style-bg">Box / Outline color</Label>
                  <div className="flex items-center gap-2">
                    <input
                      id="style-bg"
                      type="color"
                      value={preset === "high_contrast_box" ? backgroundColor : outlineColor}
                      onChange={(e) => {
                        if (preset === "high_contrast_box") {
                          setBackgroundColor(e.target.value);
                        } else {
                          setOutlineColor(e.target.value);
                        }
                        setDirty(true);
                      }}
                      className="h-10 w-12 rounded border border-slate-300 cursor-pointer"
                    />
                    <Input
                      value={preset === "high_contrast_box" ? backgroundColor : outlineColor}
                      onChange={(e) => {
                        if (preset === "high_contrast_box") {
                          setBackgroundColor(e.target.value);
                        } else {
                          setOutlineColor(e.target.value);
                        }
                        setDirty(true);
                      }}
                      aria-label="Background or outline color hex"
                    />
                  </div>
                </div>
              </div>

              {lowContrast ? (
                <Alert variant="warning" title={`Low contrast warning (${contrastRatio}:1)`}>
                  <div className="flex items-center gap-2 text-xs">
                    <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0" />
                    <span>
                      Contrast is below WCAG AA 4.5:1. Choose a darker background or brighter
                      text so captions remain readable.
                    </span>
                  </div>
                </Alert>
              ) : (
                <Alert variant="success" title={`Accessible contrast (${contrastRatio}:1)`}>
                  <div className="flex items-center gap-2 text-xs">
                    <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
                    <span>Passes WCAG AA contrast requirements.</span>
                  </div>
                </Alert>
              )}
            </CardContent>
          </Card>

          {/* Clip Metadata, Key Takeaway & End-card */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Title, Key Takeaway &amp; Full Video Link</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <Label htmlFor="clip-title">Clip title</Label>
                <Input
                  id="clip-title"
                  dir={titleDir.dir}
                  value={title}
                  onChange={(e) => {
                    setTitle(e.target.value);
                    setDirty(true);
                  }}
                  className={titleDir.fontClass}
                />
              </div>

              <div>
                <Label htmlFor="clip-takeaway">
                  Optional one-line key takeaway (for students &amp; educators)
                </Label>
                <Input
                  id="clip-takeaway"
                  dir={takeawayDir.dir}
                  value={keyTakeaway}
                  onChange={(e) => {
                    setKeyTakeaway(e.target.value);
                    setDirty(true);
                  }}
                  className={takeawayDir.fontClass}
                  placeholder="Summarize the single core lesson in one sentence"
                />
              </div>

              <div>
                <Label htmlFor="clip-endcard">Optional end-card text (&ldquo;Full video: ...&rdquo;)</Label>
                <Input
                  id="clip-endcard"
                  dir={endCardDir.dir}
                  value={endCardText}
                  onChange={(e) => {
                    setEndCardText(e.target.value);
                    setDirty(true);
                  }}
                  className={endCardDir.fontClass}
                  placeholder="Full video: Watch the complete lecture"
                />
              </div>

              <div>
                <Label htmlFor="clip-fullnote">Description link-back text</Label>
                <Input
                  id="clip-fullnote"
                  dir={fullNoteDir.dir}
                  value={fullVideoNote}
                  onChange={(e) => {
                    setFullVideoNote(e.target.value);
                    setDirty(true);
                  }}
                  className={fullNoteDir.fontClass}
                />
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
