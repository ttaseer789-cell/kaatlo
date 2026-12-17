import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { projectsApi, type ClipDetailRecord } from "@/api/projectsApi";
import { ToastProvider } from "@/components/ui/ToastProvider";
import { ClipEditorPage } from "@/pages/dashboard/ClipEditorPage";

const getClipMock = vi.fn();
const updateClipMock = vi.fn();
const exportClipMock = vi.fn();
const translateClipCaptionsMock = vi.fn();

vi.mock("@/api/projectsApi", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/api/projectsApi")>();
  return {
    ...actual,
    projectsApi: {
      ...actual.projectsApi,
      getClip: (...args: unknown[]) => getClipMock(...args),
      updateClip: (...args: unknown[]) => updateClipMock(...args),
      exportClip: (...args: unknown[]) => exportClipMock(...args),
      translateClipCaptions: (...args: unknown[]) => translateClipCaptionsMock(...args),
    },
  };
});

function makeClip(overrides: Partial<ClipDetailRecord> = {}): ClipDetailRecord {
  return {
    id: "clip-1",
    project_id: "proj-1",
    clip_index: 1,
    title: "Test Clip",
    start_seconds: 0.0,
    end_seconds: 10.0,
    duration_seconds: 10.0,
    sentence_start_idx: 0,
    sentence_end_idx: 2,
    value_score: 90,
    score_breakdown: {},
    selection_reason: "Complete thought",
    key_takeaway: "Key lesson",
    context_risk: "none",
    context_reason: "Self-contained",
    context_suggested_fix: null,
    context_auto_fix_applied: false,
    transcript_excerpt: "and here is the opening line second separate line",
    captions_json: [
      { start: 0.0, end: 2.1, text: "and here is the opening line" },
      { start: 2.5, end: 5.0, text: "second separate line" },
    ],
    caption_style: {
      preset: "high_contrast_box",
      font_size: 58,
      primary_color: "#FFFFFF",
      background_color: "#0F172A",
      position: "bottom",
      framing_mode: "auto",
      rtl_override: null,
    },
    framing_mode: "auto",
    full_video_note: "Full video available",
    end_card_text: null,
    video_url: "/api/storage/download/clip.mp4?sig=1",
    srt_url: "/api/storage/download/clip.srt?sig=1",
    vtt_url: "/api/storage/download/clip.vtt?sig=1",
    created_at: new Date().toISOString(),
    project_title: "Demo Project",
    source_duration_seconds: 60,
    source_width: 1920,
    source_height: 1080,
    source_video_url: "/api/storage/download/source.mp4?sig=1",
    detected_language: "en",
    language_probability: 0.99,
    transcript_warning: null,
    user_plan_tier: "free",
    ...overrides,
  };
}

function renderEditor() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MemoryRouter initialEntries={["/dashboard/projects/proj-1/clips/clip-1"]}>
          <Routes>
            <Route
              path="/dashboard/projects/:projectId/clips/:clipId"
              element={<ClipEditorPage />}
            />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

function setVideoTime(_container: HTMLElement, timeSec: number) {
  const video = screen.getByTestId("clip-preview-video") as HTMLVideoElement;
  expect(video).not.toBeNull();
  Object.defineProperty(video, "currentTime", {
    value: timeSec,
    configurable: true,
  });
  fireEvent.timeUpdate(video);
}

describe("ClipEditorPage caption cue timing isolation and multilingual RTL", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("isolates edited cue text to its start-end window without bleeding and saves updated cues", async () => {
    const initialClip = makeClip();
    getClipMock.mockResolvedValue(initialClip);
    updateClipMock.mockImplementation(async (_pId, _cId, payload) => ({
      ...initialClip,
      captions_json: payload.captions_json,
    }));
    exportClipMock.mockImplementation(async () => ({
      clip: {
        ...initialClip,
        captions_json: [
          { start: 0.0, end: 2.1, text: "EDITED CUE ONE" },
          { start: 2.5, end: 5.0, text: "second separate line" },
        ],
      },
      export_meta: {
        width: 1080,
        height: 1920,
        duration_seconds: 10,
        contrast_ratio: 15,
        contrast_warning: null,
        is_rtl: false,
        font_used: "Segoe UI",
        crop_strategy: "manual_fit_blur",
        watermarked: true,
      },
    }));

    const { container } = renderEditor();

    const cue1Input = (await screen.findByLabelText("Caption cue 1")) as HTMLInputElement;
    const cue2Input = screen.getByLabelText("Caption cue 2") as HTMLInputElement;
    expect(cue1Input.value).toBe("and here is the opening line");
    expect(cue2Input.value).toBe("second separate line");

    // Edit cue 1 only — cue 2 must remain unchanged
    fireEvent.change(cue1Input, { target: { value: "EDITED CUE ONE" } });
    expect(cue1Input.value).toBe("EDITED CUE ONE");
    expect(cue2Input.value).toBe("second separate line");

    // 1.0s falls within Cue 1 (0.0-2.1s)
    setVideoTime(container, 1.0);
    expect(screen.getByTestId("live-caption-overlay").textContent).toBe("EDITED CUE ONE");

    // 2.3s falls in the gap between Cue 1 and Cue 2 -> NO caption rendered
    setVideoTime(container, 2.3);
    expect(screen.queryByTestId("live-caption-overlay")).toBeNull();

    // 3.2s falls within Cue 2 (2.5-5.0s) -> shows Cue 2, NOT Cue 1 bleed
    setVideoTime(container, 3.2);
    expect(screen.getByTestId("live-caption-overlay").textContent).toBe("second separate line");

    // 6.5s is past all cues -> NO caption rendered
    setVideoTime(container, 6.5);
    expect(screen.queryByTestId("live-caption-overlay")).toBeNull();

    // Save -> sends exact timestamps and isolated cue text AND triggers MP4 re-export so video updates
    fireEvent.click(screen.getByRole("button", { name: /save changes/i }));
    await waitFor(() => expect(updateClipMock).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(exportClipMock).toHaveBeenCalledTimes(1));
    const savedPayload = updateClipMock.mock.calls[0][2];
    expect(savedPayload.captions_json).toEqual([
      { start: 0.0, end: 2.1, text: "EDITED CUE ONE" },
      { start: 2.5, end: 5.0, text: "second separate line" },
    ]);
    expect(projectsApi.updateClip).toBeDefined();
  });

  it("translates captions to another language and applies RTL/font updates to the exported video", async () => {
    const initialClip = makeClip();
    const translatedClip = makeClip({
      detected_language: "en",
      captions_json: [
        { start: 0.0, end: 2.1, text: "یہ ابتدائی سطر ہے" },
        { start: 2.5, end: 5.0, text: "دوسری الگ سطر" },
      ],
      caption_style: {
        ...initialClip.caption_style,
        caption_language: "ur",
        rtl_override: true,
      },
    });
    getClipMock.mockResolvedValue(initialClip);
    translateClipCaptionsMock.mockResolvedValue({
      clip: translatedClip,
      export_meta: {
        width: 1080,
        height: 1920,
        duration_seconds: 10,
        contrast_ratio: 15,
        contrast_warning: null,
        is_rtl: true,
        font_used: "Noto Nastaliq Urdu",
        crop_strategy: "auto_fit_blur",
        watermarked: true,
      },
    });

    const { container } = renderEditor();
    await screen.findByLabelText("Caption cue 1");

    fireEvent.change(screen.getByLabelText("Target caption language"), {
      target: { value: "ur" },
    });
    fireEvent.click(screen.getByRole("button", { name: /translate & apply/i }));

    await waitFor(() =>
      expect(translateClipCaptionsMock).toHaveBeenCalledWith("proj-1", "clip-1", "ur"),
    );
    const updatedCue1 = (await screen.findByLabelText("Caption cue 1")) as HTMLInputElement;
    expect(updatedCue1.value).toBe("یہ ابتدائی سطر ہے");
    expect(updatedCue1.getAttribute("dir")).toBe("rtl");
    expect(screen.getByText(/Caption Text \(Urdu \(UR\) · RTL\)/i)).toBeTruthy();

    setVideoTime(container, 1.0);
    const overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.textContent).toBe("یہ ابتدائی سطر ہے");
    expect(overlay.getAttribute("dir")).toBe("rtl");
  });

  it("renders Urdu and Arabic RTL with appropriate script fonts, and Hindi/English LTR without clipping", async () => {
    const urduText = "پہلے بنیادی اصول مضبوط کریں۔";
    const arabicText = "مرحبا بكم في هذا الدرس";
    const hindiText = "पहले बुनियादी सिद्धांत सीखें।";
    const englishText = "Clear English takeaway";

    const multiClip = makeClip({
      detected_language: "en", // Even if Whisper detected 'en', cue script auto-detection must work
      captions_json: [
        { start: 0.0, end: 2.0, text: urduText },
        { start: 2.5, end: 4.5, text: arabicText },
        { start: 5.0, end: 7.0, text: hindiText },
        { start: 7.5, end: 9.5, text: englishText },
      ],
    });
    getClipMock.mockResolvedValue(multiClip);

    const { container } = renderEditor();

    const cue1 = await screen.findByLabelText("Caption cue 1");
    const cue2 = screen.getByLabelText("Caption cue 2");
    const cue3 = screen.getByLabelText("Caption cue 3");
    const cue4 = screen.getByLabelText("Caption cue 4");

    expect(cue1.getAttribute("dir")).toBe("rtl");
    expect(cue1.className).toContain("font-rtl-urdu");

    expect(cue2.getAttribute("dir")).toBe("rtl");
    expect(cue2.className).toContain("font-rtl-arabic");

    expect(cue3.getAttribute("dir")).toBe("ltr");
    expect(cue3.className).toContain("font-ltr-devanagari");

    expect(cue4.getAttribute("dir")).toBe("ltr");

    // Live overlay checks across cue windows
    setVideoTime(container, 1.0);
    let overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.textContent).toBe(urduText);
    expect(overlay.getAttribute("dir")).toBe("rtl");
    expect(overlay.className).toContain("font-rtl-urdu");
    expect(overlay.className).toContain("break-words");

    setVideoTime(container, 3.5);
    overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.textContent).toBe(arabicText);
    expect(overlay.getAttribute("dir")).toBe("rtl");
    expect(overlay.className).toContain("font-rtl-arabic");

    setVideoTime(container, 6.0);
    overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.textContent).toBe(hindiText);
    expect(overlay.getAttribute("dir")).toBe("ltr");
    expect(overlay.className).toContain("font-ltr-devanagari");

    setVideoTime(container, 8.5);
    overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.textContent).toBe(englishText);
    expect(overlay.getAttribute("dir")).toBe("ltr");
  });

  it("shows English (EN) · LTR when transcript is English Latin even if stale detected_language was 'hi'", async () => {
    const enClipWithStaleHi = makeClip({
      detected_language: "hi",
      language_probability: 0.37,
      captions_json: [
        { start: 0.0, end: 2.5, text: "So, these are the disadvantages of tuning computer science." },
      ],
    });
    getClipMock.mockResolvedValue(enClipWithStaleHi);

    const { container } = renderEditor();

    const cue1 = await screen.findByLabelText("Caption cue 1");
    expect(screen.getByText(/Caption Text \(English \(EN\) · LTR\)/i)).toBeTruthy();
    expect(screen.queryByText(/Caption Text \(Hindi \(HI\)/i)).toBeNull();
    expect(cue1.getAttribute("dir")).toBe("ltr");

    setVideoTime(container, 1.0);
    const overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.getAttribute("dir")).toBe("ltr");
    expect(overlay.getAttribute("data-caption-script")).toBe("en");
  });

  it("prioritizes ASR detected_language for Urdu vs Arabic and keeps surrounding metadata UI LTR", async () => {
    const urduSharedChars = "یہ موضوع بہت اہم ہے";
    const urClip = makeClip({
      detected_language: "ur",
      title: "Understanding the nature of the subject",
      key_takeaway:
        "The speaker emphasizes the importance of understanding the core characteristics of the topic.",
      full_video_note: "Watch the full video for complete context and discussion.",
      captions_json: [{ start: 0.0, end: 2.0, text: urduSharedChars }],
    });
    getClipMock.mockResolvedValue(urClip);

    const { container } = renderEditor();

    const cue1 = await screen.findByLabelText("Caption cue 1");
    expect(screen.getByText(/Caption Text \(Urdu \(UR\) · RTL\)/i)).toBeTruthy();
    expect(cue1.getAttribute("dir")).toBe("rtl");
    expect(cue1.className).toContain("font-rtl-urdu");

    // English metadata inputs remain LTR even on an Urdu video
    expect(screen.getByLabelText("Clip title").getAttribute("dir")).toBe("ltr");
    expect(
      screen.getByLabelText(/Optional one-line key takeaway/i).getAttribute("dir"),
    ).toBe("ltr");
    expect(screen.getByLabelText("Description link-back text").getAttribute("dir")).toBe("ltr");

    setVideoTime(container, 1.0);
    const overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.getAttribute("dir")).toBe("rtl");
    expect(overlay.getAttribute("data-caption-script")).toBe("ur");
  });

  it("selects Arabic (AR) · RTL via ASR language code when detected_language is 'ar'", async () => {
    const arClip = makeClip({
      detected_language: "ar",
      captions_json: [{ start: 0.0, end: 2.0, text: "هذا درس مفيد جدا" }],
    });
    getClipMock.mockResolvedValue(arClip);

    const { container } = renderEditor();
    const cue1 = await screen.findByLabelText("Caption cue 1");
    expect(screen.getByText(/Caption Text \(Arabic \(AR\) · RTL\)/i)).toBeTruthy();
    expect(cue1.getAttribute("dir")).toBe("rtl");
    expect(cue1.className).toContain("font-rtl-arabic");

    setVideoTime(container, 1.0);
    const overlay = screen.getByTestId("live-caption-overlay");
    expect(overlay.getAttribute("dir")).toBe("rtl");
    expect(overlay.className).toContain("font-rtl-arabic");
  });

  it("shows Hindi (HI) · LTR when Devanagari transcript is present", async () => {
    const hiClip = makeClip({
      detected_language: "hi",
      captions_json: [{ start: 0.0, end: 2.0, text: "पहले बुनियादी सिद्धांत सीखें।" }],
    });
    getClipMock.mockResolvedValue(hiClip);

    renderEditor();
    const cue1 = await screen.findByLabelText("Caption cue 1");
    expect(screen.getByText(/Caption Text \(Hindi \(HI\) · LTR\)/i)).toBeTruthy();
    expect(cue1.getAttribute("dir")).toBe("ltr");
    expect(cue1.className).toContain("font-ltr-devanagari");
  });
});
