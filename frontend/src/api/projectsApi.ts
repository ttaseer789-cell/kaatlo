import { apiFetch, resolveApiUrl } from "@/api/client";

export type FramingMode = "auto" | "fill" | "fit";

export interface StatusHistoryEntry {
  status: string;
  at: string;
}

export interface ProjectRecord {
  id: string;
  title: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  duration_seconds: number | null;
  video_width: number | null;
  video_height: number | null;
  language_preference: string;
  ownership_confirmed: boolean;
  status: string;
  error_message: string | null;
  detected_language: string | null;
  language_probability: number | null;
  language_confidence?: number | null;
  transcript_warning: string | null;
  ai_provider_used: string | null;
  ai_model_used: string | null;
  processing_attempts: number;
  transcription_seconds: number | null;
  llm_calls: number;
  processing_minutes_billed: number;
  status_history: StatusHistoryEntry[];
  clips_count: number;
  created_at: string;
  updated_at: string;
  preview_url: string | null;
}

export interface ClipRecord {
  id: string;
  project_id: string;
  clip_index: number;
  title: string;
  start_seconds: number;
  end_seconds: number;
  duration_seconds: number;
  sentence_start_idx: number;
  sentence_end_idx: number;
  value_score: number;
  score_breakdown: Record<string, number>;
  selection_reason: string;
  key_takeaway: string | null;
  context_risk: "none" | "low" | "high";
  context_reason: string;
  context_suggested_fix: string | null;
  context_auto_fix_applied: boolean;
  transcript_excerpt: string;
  captions_json: Array<{ start: number; end: number; text: string }>;
  caption_style: Record<string, unknown>;
  framing_mode?: FramingMode;
  full_video_note: string;
  end_card_text: string | null;
  video_url: string;
  srt_url: string;
  vtt_url: string;
  created_at: string;
}

export interface CaptionCue {
  start: number;
  end: number;
  text: string;
}

export interface ClipDetailRecord extends ClipRecord {
  project_title: string;
  source_duration_seconds: number | null;
  source_width: number | null;
  source_height: number | null;
  source_video_url: string | null;
  detected_language: string | null;
  language_probability: number | null;
  language_confidence?: number | null;
  transcript_warning: string | null;
  user_plan_tier: string;
}

export interface ClipUpdatePayload {
  title?: string;
  start_seconds?: number;
  end_seconds?: number;
  captions_json?: CaptionCue[];
  caption_style?: Record<string, unknown>;
  framing_mode?: FramingMode;
  key_takeaway?: string;
  full_video_note?: string;
  end_card_text?: string;
}

export interface ClipExportMeta {
  width: number;
  height: number;
  duration_seconds: number;
  contrast_ratio: number;
  contrast_warning: string | null;
  is_rtl: boolean;
  font_used: string;
  crop_strategy: string;
  watermarked: boolean;
}

export interface ClipExportResponse {
  clip: ClipDetailRecord;
  export_meta: ClipExportMeta;
}

export function withDownloadParam(url: string): string {
  return url.includes("?") ? `${url}&download=1` : `${url}?download=1`;
}

function normalizeClip<T extends ClipRecord>(clip: T): T {
  const detail = clip as T & { source_video_url?: string | null };
  return {
    ...clip,
    video_url: resolveApiUrl(clip.video_url),
    srt_url: resolveApiUrl(clip.srt_url),
    vtt_url: resolveApiUrl(clip.vtt_url),
    ...(detail.source_video_url !== undefined
      ? { source_video_url: detail.source_video_url ? resolveApiUrl(detail.source_video_url) : null }
      : {}),
  };
}

function normalizeProject(project: ProjectRecord): ProjectRecord {
  return {
    ...project,
    preview_url: project.preview_url ? resolveApiUrl(project.preview_url) : null,
  };
}

export const projectsApi = {
  list: async (params?: { search?: string; status?: string }): Promise<ProjectRecord[]> => {
    const qs = new URLSearchParams();
    if (params?.search?.trim()) qs.set("search", params.search.trim());
    if (params?.status && params.status !== "All") qs.set("status", params.status);
    const query = qs.toString();
    const res = await apiFetch<{ projects: ProjectRecord[] }>(
      `/api/projects${query ? `?${query}` : ""}`,
    );
    return res.projects.map(normalizeProject);
  },

  get: async (projectId: string) =>
    normalizeProject(await apiFetch<ProjectRecord>(`/api/projects/${projectId}`)),

  rename: async (projectId: string, title: string) =>
    normalizeProject(
      await apiFetch<ProjectRecord>(`/api/projects/${projectId}`, {
        method: "PATCH",
        body: JSON.stringify({ title }),
      }),
    ),

  startProcessing: async (projectId: string) =>
    normalizeProject(
      await apiFetch<ProjectRecord>(`/api/projects/${projectId}/process`, {
        method: "POST",
      }),
    ),

  retryProcessing: async (projectId: string) =>
    normalizeProject(
      await apiFetch<ProjectRecord>(`/api/projects/${projectId}/retry`, {
        method: "POST",
      }),
    ),

  listClips: async (projectId: string): Promise<ClipRecord[]> => {
    const res = await apiFetch<{ clips: ClipRecord[] }>(`/api/projects/${projectId}/clips`);
    return res.clips.map(normalizeClip);
  },

  getClip: async (projectId: string, clipId: string) =>
    normalizeClip(await apiFetch<ClipDetailRecord>(`/api/projects/${projectId}/clips/${clipId}`)),

  updateClip: async (projectId: string, clipId: string, body: ClipUpdatePayload) =>
    normalizeClip(
      await apiFetch<ClipDetailRecord>(`/api/projects/${projectId}/clips/${clipId}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      }),
    ),

  exportClip: async (projectId: string, clipId: string) => {
    const res = await apiFetch<ClipExportResponse>(
      `/api/projects/${projectId}/clips/${clipId}/export`,
      { method: "POST" },
    );
    return { ...res, clip: normalizeClip(res.clip) };
  },

  translateClipCaptions: async (
    projectId: string,
    clipId: string,
    targetLanguage: "en" | "ur" | "ar" | "hi",
  ) => {
    const res = await apiFetch<ClipExportResponse>(
      `/api/projects/${projectId}/clips/${clipId}/translate-captions`,
      {
        method: "POST",
        body: JSON.stringify({ target_language: targetLanguage, auto_export: true }),
      },
    );
    return { ...res, clip: normalizeClip(res.clip) };
  },

  delete: (projectId: string) =>
    apiFetch<{ message: string }>(`/api/projects/${projectId}`, {
      method: "DELETE",
    }),
};
