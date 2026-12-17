import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileVideo, ShieldCheck, UploadCloud, XCircle } from "lucide-react";
import { useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "@/api/client";
import { uploadVideoDirect } from "@/api/uploadsApi";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Input, Label } from "@/components/ui/Input";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { formatBytes } from "@/lib/utils";

const ALLOWED_EXTENSIONS = [".mp4", ".mov"];

export function NewProjectPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | undefined>();
  const [projectName, setProjectName] = useState("");
  const [language, setLanguage] = useState<"auto" | "en" | "ur" | "hi" | "ar">("auto");
  const [ownedConfirmed, setOwnedConfirmed] = useState(false);
  const [formError, setFormError] = useState<string | undefined>();
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);

  const abortRef = useRef<AbortController | null>(null);

  function validateAndSelectFile(selected: File | null) {
    setFormError(undefined);
    if (!selected) return;
    const lower = selected.name.toLowerCase();
    const validExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      setFile(null);
      setFileError(
        "Only MP4 and MOV video files are accepted. YouTube or social links are not supported.",
      );
      return;
    }
    setFileError(undefined);
    setFile(selected);
    if (!projectName.trim()) {
      setProjectName(selected.name.replace(/\.(mp4|mov)$/i, ""));
    }
  }

  function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    validateAndSelectFile(e.target.files?.[0] ?? null);
  }

  function handleCancelUpload() {
    abortRef.current?.abort();
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!user?.is_email_verified) {
      setFormError("Please verify your email address before uploading videos.");
      return;
    }
    if (!file) {
      setFormError("Select an MP4 or MOV file first.");
      return;
    }
    if (!ownedConfirmed) {
      setFormError("Confirm that you own this video or have permission to use it.");
      return;
    }

    setFormError(undefined);
    setUploading(true);
    setProgress(0);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const created = await uploadVideoDirect({
        file,
        title: projectName.trim() || undefined,
        languagePreference: language,
        ownershipConfirmed: ownedConfirmed,
        signal: controller.signal,
        onProgress: setProgress,
      });

      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      pushToast({
        kind: "success",
        title: "Video uploaded & verified",
        description: `${created.title} (${created.duration_seconds?.toFixed(1) ?? "?"}s)`,
      });
      navigate("/dashboard/projects");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setFormError("Upload cancelled and temporary chunks cleaned up.");
      } else if (err instanceof ApiError || err instanceof Error) {
        setFormError(err.message);
      } else {
        setFormError("Upload failed. Please try again.");
      }
    } finally {
      setUploading(false);
      abortRef.current = null;
    }
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">
          Create New Project
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Direct multipart upload to private storage with real ffprobe validation.
        </p>
      </div>

      {user && !user.is_email_verified && (
        <Alert variant="warning" title="Email verification required">
          Verify your email address before uploading.{" "}
          <Link to="/verify-email" className="font-semibold underline">
            Open verification screen
          </Link>
          .
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Upload Source Video</CardTitle>
          <CardDescription>
            MP4 and MOV files only (no YouTube or social media links). Uploaded
            videos remain private and are never used for model training.
          </CardDescription>
        </CardHeader>

        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            {formError && <Alert variant="error">{formError}</Alert>}
            {fileError && <Alert variant="error">{fileError}</Alert>}

            <label
              htmlFor="video-upload-input"
              className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50/70 px-6 py-10 text-center transition-colors hover:border-teal-500 hover:bg-teal-50/30 cursor-pointer"
            >
              <UploadCloud className="h-9 w-9 text-teal-600" aria-hidden="true" />
              <span className="mt-3 text-sm font-semibold text-[#0B132B]">
                Click to select an MP4 or MOV file
              </span>
              <span className="mt-1 text-xs text-slate-500">
                Free tier: up to 500 MB / 30 min · Paid plans: up to 5 GB / 3 hours
              </span>
              <input
                id="video-upload-input"
                type="file"
                accept=".mp4,.mov,video/mp4,video/quicktime"
                onChange={handleFileChange}
                disabled={uploading}
                className="sr-only"
              />
            </label>

            {file && (
              <div className="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3 text-sm">
                <div className="flex items-center gap-3 min-w-0">
                  <FileVideo className="h-5 w-5 text-emerald-700 shrink-0" aria-hidden="true" />
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-[#0B132B]">{file.name}</p>
                    <p className="text-xs text-slate-600">{formatBytes(file.size)}</p>
                  </div>
                </div>
                <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" aria-hidden="true" />
              </div>
            )}

            {uploading && (
              <div className="space-y-2 rounded-xl border border-teal-200 bg-teal-50/60 p-4">
                <div className="flex items-center justify-between text-xs font-semibold text-teal-900">
                  <span>
                    {progress < 99
                      ? `Uploading directly to storage... ${progress}%`
                      : "Validating video & audio streams with ffprobe..."}
                  </span>
                  <button
                    type="button"
                    onClick={handleCancelUpload}
                    className="inline-flex items-center gap-1 text-rose-700 hover:underline cursor-pointer"
                  >
                    <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                    Cancel
                  </button>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-teal-100">
                  <div
                    className="h-full rounded-full bg-teal-600 transition-all"
                    style={{ width: `${progress}%` }}
                  />
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor="project-name">Project name (optional)</Label>
                <Input
                  id="project-name"
                  value={projectName}
                  onChange={(e) => setProjectName(e.target.value)}
                  disabled={uploading}
                  placeholder="e.g. Week 4 Physics Lecture"
                />
              </div>

              <div>
                <Label htmlFor="spoken-language">Spoken language</Label>
                <select
                  id="spoken-language"
                  value={language}
                  disabled={uploading}
                  onChange={(e) =>
                    setLanguage(e.target.value as "auto" | "en" | "ur" | "hi" | "ar")
                  }
                  className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
                >
                  <option value="auto">Auto-detect (Default)</option>
                  <option value="en">English</option>
                  <option value="ur">Urdu (RTL captions)</option>
                  <option value="hi">Hindi</option>
                  <option value="ar">Arabic (RTL captions)</option>
                </select>
                <p className="mt-1 text-[11px] text-slate-500">
                  Spoken audio language for speech recognition. To generate captions in another
                  language, use <strong>Translate &amp; Apply</strong> in any clip&apos;s editor.
                </p>
              </div>
            </div>

            <label className="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-800 cursor-pointer">
              <input
                type="checkbox"
                checked={ownedConfirmed}
                disabled={uploading}
                onChange={(e) => setOwnedConfirmed(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-slate-300 text-teal-600 focus:ring-teal-600"
              />
              <span>
                <strong>I own this video or have permission to use it.</strong>{" "}
                <span className="block text-xs text-slate-600 mt-0.5">
                  See our{" "}
                  <Link to="/terms" className="text-teal-700 underline">
                    Terms (Draft)
                  </Link>{" "}
                  regarding ownership and copyright complaints.
                </span>
              </span>
            </label>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <span className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                <ShieldCheck className="h-4 w-4 text-teal-600" aria-hidden="true" />
                Private storage · Real deletion supported
              </span>
              <Button type="submit" size="lg" disabled={uploading}>
                {uploading ? "Uploading..." : "Upload Video"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
