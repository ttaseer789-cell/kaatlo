import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { type ClipRecord, type ProjectRecord } from "@/api/projectsApi";
import { ToastProvider } from "@/components/ui/ToastProvider";
import { ProjectClipsPage } from "@/pages/dashboard/ProjectClipsPage";

const getProjectMock = vi.fn();
const listClipsMock = vi.fn();

vi.mock("@/api/projectsApi", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/projectsApi")>();
  return {
    ...actual,
    projectsApi: {
      ...actual.projectsApi,
      get: (...args: unknown[]) => getProjectMock(...args),
      listClips: (...args: unknown[]) => listClipsMock(...args),
    },
  };
});

function renderProjectClips() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={["/dashboard/projects/proj-ur/clips"]}>
          <Routes>
            <Route
              path="/dashboard/projects/:projectId/clips"
              element={<ProjectClipsPage />}
            />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("ProjectClipsPage RTL scoping and language badge regression", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("isolates RTL to Urdu caption text only while keeping Key takeaway, Full video line, and English punctuation LTR", async () => {
    const project: ProjectRecord = {
      id: "proj-ur",
      title: "Screen Recording 2026-11-29",
      original_filename: "rec.mp4",
      content_type: "video/mp4",
      file_size_bytes: 1024,
      duration_seconds: 30,
      video_width: 1920,
      video_height: 1080,
      language_preference: "ar",
      ownership_confirmed: true,
      status: "Completed",
      error_message: null,
      detected_language: "ur",
      language_probability: 0.92,
      language_confidence: 0.92,
      transcript_warning: null,
      ai_provider_used: "openai_compatible",
      ai_model_used: "gemini-3.1-flash-lite",
      processing_attempts: 1,
      transcription_seconds: 1.2,
      llm_calls: 2,
      processing_minutes_billed: 0.5,
      status_history: [],
      clips_count: 1,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      preview_url: null,
    };

    const clip: ClipRecord = {
      id: "clip-ur-1",
      project_id: "proj-ur",
      clip_index: 1,
      title: "Understanding the nature of the subject",
      start_seconds: 0,
      end_seconds: 12,
      duration_seconds: 12,
      sentence_start_idx: 0,
      sentence_end_idx: 1,
      value_score: 88,
      score_breakdown: {},
      selection_reason: "Complete explanation of the core idea.",
      key_takeaway:
        "The speaker emphasizes the importance of understanding the core characteristics of the topic.",
      context_risk: "none",
      context_reason: "Self-contained.",
      context_suggested_fix: null,
      context_auto_fix_applied: false,
      transcript_excerpt: "پہلے بنیادی اصول مضبوط کریں۔",
      captions_json: [{ start: 0, end: 2.5, text: "پہلے بنیادی اصول مضبوط کریں۔" }],
      caption_style: {},
      framing_mode: "auto",
      full_video_note: "Watch the full video for complete context and discussion.",
      end_card_text: null,
      video_url: "/api/storage/clip.mp4",
      srt_url: "/api/storage/clip.srt",
      vtt_url: "/api/storage/clip.vtt",
      created_at: new Date().toISOString(),
    };

    getProjectMock.mockResolvedValue(project);
    listClipsMock.mockResolvedValue([clip]);

    renderProjectClips();

    // Header badge reflects ASR 'ur' (Urdu), never project preference 'ar' or 'hi'
    expect(await screen.findByText(/Detected: Urdu \(UR\) \(92%\)/i)).toBeTruthy();

    // English Key takeaway & Full video line stay LTR so trailing '.' stays on the right
    const takeawayText = screen.getByText(
      "The speaker emphasizes the importance of understanding the core characteristics of the topic.",
    );
    expect(takeawayText.getAttribute("dir")).toBe("ltr");
    expect(takeawayText.parentElement?.getAttribute("dir")).toBe("ltr");

    const fullLineText = screen.getByText(
      "Watch the full video for complete context and discussion.",
    );
    expect(fullLineText.getAttribute("dir")).toBe("ltr");

    // Caption Excerpt outer box stays LTR; ONLY the Urdu text <p> itself gets dir="rtl" + font-rtl-urdu
    const urduExcerpt = screen.getByText("پہلے بنیادی اصول مضبوط کریں۔");
    expect(urduExcerpt.getAttribute("dir")).toBe("rtl");
    expect(urduExcerpt.className).toContain("font-rtl-urdu");
    expect(urduExcerpt.parentElement?.getAttribute("dir")).toBe("ltr");
  });

  it("never displays Hindi (HI) for English Latin transcripts even if detected_language was low-confidence 'hi'", async () => {
    const project: ProjectRecord = {
      id: "proj-en",
      title: "VID-20250511-WA0004",
      original_filename: "vid.mp4",
      content_type: "video/mp4",
      file_size_bytes: 1024,
      duration_seconds: 15,
      video_width: 1280,
      video_height: 720,
      language_preference: "auto",
      ownership_confirmed: true,
      status: "Completed",
      error_message: null,
      detected_language: "hi",
      language_probability: 0.37,
      language_confidence: 0.37,
      transcript_warning: null,
      ai_provider_used: "openai_compatible",
      ai_model_used: "gemini-3.1-flash-lite",
      processing_attempts: 1,
      transcription_seconds: 1.0,
      llm_calls: 2,
      processing_minutes_billed: 0.25,
      status_history: [],
      clips_count: 1,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      preview_url: null,
    };

    const clip: ClipRecord = {
      id: "clip-en-1",
      project_id: "proj-en",
      clip_index: 1,
      title: "Disadvantages of Computer Science",
      start_seconds: 0,
      end_seconds: 6,
      duration_seconds: 6,
      sentence_start_idx: 0,
      sentence_end_idx: 0,
      value_score: 80,
      score_breakdown: {},
      selection_reason: "Clear explanation.",
      key_takeaway: "Understand tradeoffs.",
      context_risk: "none",
      context_reason: "Self-contained.",
      context_suggested_fix: null,
      context_auto_fix_applied: false,
      transcript_excerpt: "So, these are the disadvantages of tuning computer science.",
      captions_json: [
        { start: 0, end: 3.0, text: "So, these are the disadvantages of tuning computer science." },
      ],
      caption_style: {},
      framing_mode: "auto",
      full_video_note: "Watch the full video.",
      end_card_text: null,
      video_url: "/api/storage/clip.mp4",
      srt_url: "/api/storage/clip.srt",
      vtt_url: "/api/storage/clip.vtt",
      created_at: new Date().toISOString(),
    };

    getProjectMock.mockResolvedValue(project);
    listClipsMock.mockResolvedValue([clip]);

    renderProjectClips();

    expect(await screen.findByText(/Detected: English \(EN\)/i)).toBeTruthy();
    expect(screen.queryByText(/Hindi \(HI\)/i)).toBeNull();
    const excerpt = screen.getByText(
      "So, these are the disadvantages of tuning computer science.",
    );
    expect(excerpt.getAttribute("dir")).toBe("ltr");
  });
});
