import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Eye,
  Film,
  FolderOpen,
  LayoutGrid,
  List,
  Loader2,
  Pencil,
  Play,
  RotateCcw,
  Search,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "@/api/client";
import { projectsApi, type ProjectRecord } from "@/api/projectsApi";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button, buttonVariants } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { useToast } from "@/components/ui/ToastProvider";
import { cn, formatBytes } from "@/lib/utils";

const STATUS_FILTERS = [
  "All",
  "Uploaded",
  "Queued",
  "Transcribing",
  "Analyzing",
  "Generating Clips",
  "Completed",
  "Failed",
] as const;

const PIPELINE_STEPS = [
  "Uploaded",
  "Queued",
  "Transcribing",
  "Analyzing",
  "Generating Clips",
  "Completed",
] as const;

const ACTIVE_STATUSES = new Set(["Queued", "Transcribing", "Analyzing", "Generating Clips"]);

function PipelineStepper({ status }: { status: string }) {
  const currentIdx = PIPELINE_STEPS.indexOf(status as (typeof PIPELINE_STEPS)[number]);
  const isFailed = status === "Failed";

  return (
    <div className="flex flex-wrap items-center gap-1.5" aria-label={`Pipeline status: ${status}`}>
      {PIPELINE_STEPS.map((step, idx) => {
        const done = !isFailed && currentIdx >= idx;
        const active = !isFailed && status === step && ACTIVE_STATUSES.has(step);
        return (
          <span
            key={step}
            className={cn(
              "inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium",
              active
                ? "bg-teal-600 text-white"
                : done
                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                  : "bg-slate-100 text-slate-500",
            )}
          >
            {active && <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />}
            {done && !active && step === "Completed" && (
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
            )}
            {step}
          </span>
        );
      })}
    </div>
  );
}

export function ProjectsPage() {
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("All");
  const [layout, setLayout] = useState<"grid" | "list">("grid");

  const [renameTarget, setRenameTarget] = useState<ProjectRecord | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<ProjectRecord | null>(null);
  const [previewProject, setPreviewProject] = useState<ProjectRecord | null>(null);

  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const { data: projects = [], isLoading, isError } = useQuery({
    queryKey: ["projects", query, statusFilter],
    queryFn: () => projectsApi.list({ search: query, status: statusFilter }),
    refetchInterval: (q) => {
      const list = q.state.data ?? [];
      return list.some((p) => ACTIVE_STATUSES.has(p.status)) ? 2500 : false;
    },
  });

  const renameMutation = useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) =>
      projectsApi.rename(id, title),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      setRenameTarget(null);
      pushToast({ kind: "success", title: "Project renamed", description: updated.title });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Rename failed",
        description: err instanceof ApiError ? err.message : "Could not rename project.",
      });
    },
  });

  const retryMutation = useMutation({
    mutationFn: (id: string) => projectsApi.retryProcessing(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      pushToast({
        kind: "info",
        title: "Processing queued",
        description: "Running transcription and AI analysis in the background.",
      });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Could not retry",
        description: err instanceof ApiError ? err.message : "Retry request failed.",
      });
    },
  });

  const startMutation = useMutation({
    mutationFn: (id: string) => projectsApi.startProcessing(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      pushToast({
        kind: "info",
        title: "Processing started",
        description: "Tracking status updates automatically.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => projectsApi.delete(id),
    onSuccess: (res) => {
      void queryClient.invalidateQueries({ queryKey: ["projects"] });
      setDeleteTarget(null);
      pushToast({ kind: "success", title: "Project deleted", description: res.message });
    },
    onError: (err) => {
      pushToast({
        kind: "warning",
        title: "Delete failed",
        description: err instanceof ApiError ? err.message : "Could not delete project.",
      });
    },
  });

  async function handleInspect(proj: ProjectRecord) {
    try {
      const full = await projectsApi.get(proj.id);
      setPreviewProject(full);
    } catch {
      pushToast({ kind: "warning", title: "Could not load project preview" });
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">My Projects</h1>
          <p className="mt-1 text-sm text-slate-600">
            Track AI processing, retry failed runs, inspect generated clips, or delete files.
          </p>
        </div>
        <Link
          to="/dashboard/new"
          className={cn(buttonVariants({ variant: "primary", size: "md" }))}
        >
          <UploadCloud className="h-4 w-4" aria-hidden="true" />
          New Project
        </Link>
      </div>

      {isError && (
        <Alert variant="error" title="Failed to load projects">
          Unable to reach the Kaatlo API. Refresh or check your connection.
        </Alert>
      )}

      {/* Search + Layout toggle */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full sm:max-w-sm">
          <Search
            className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400"
            aria-hidden="true"
          />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search projects by title or filename..."
            aria-label="Search projects"
            className="pl-9"
          />
        </div>

        <div className="inline-flex self-start rounded-lg border border-slate-200 bg-white p-1">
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

      {/* Status filter pills */}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by status">
        {STATUS_FILTERS.map((st) => (
          <button
            key={st}
            type="button"
            onClick={() => setStatusFilter(st)}
            aria-pressed={statusFilter === st}
            className={cn(
              "rounded-full border px-3 py-1 text-xs font-medium transition-colors cursor-pointer",
              statusFilter === st
                ? "border-teal-600 bg-teal-50 text-teal-900"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50",
            )}
          >
            {st}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i} className="p-5 space-y-3">
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-8 w-full" />
            </Card>
          ))}
        </div>
      ) : projects.length === 0 ? (
        <Card className="p-10 text-center">
          <FolderOpen className="mx-auto h-10 w-10 text-slate-400" aria-hidden="true" />
          <h2 className="mt-3 text-lg font-bold text-[#0B132B]">
            {query || statusFilter !== "All"
              ? "No matching projects"
              : "No projects uploaded yet"}
          </h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-600">
            {query || statusFilter !== "All"
              ? "Clear your search or select 'All' to view your projects."
              : "Upload an MP4 or MOV file to create your first project."}
          </p>
          <div className="mt-5">
            <Link
              to="/dashboard/new"
              className={cn(buttonVariants({ variant: "primary", size: "md" }))}
            >
              Create New Project
            </Link>
          </div>
        </Card>
      ) : (
        <div
          className={cn(
            layout === "grid"
              ? "grid grid-cols-1 gap-4 md:grid-cols-2"
              : "flex flex-col gap-3",
          )}
        >
          {projects.map((proj) => (
            <Card key={proj.id} className="p-5 flex flex-col justify-between gap-4">
              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge
                    variant={
                      proj.status === "Completed"
                        ? "safe"
                        : proj.status === "Failed"
                          ? "danger"
                          : "teal"
                    }
                  >
                    {proj.status}
                  </Badge>
                  <span className="text-xs text-slate-500">
                    {new Date(proj.created_at).toLocaleDateString()}
                  </span>
                </div>

                <div>
                  <h2 className="text-base font-bold text-[#0B132B]">{proj.title}</h2>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {proj.original_filename} · {formatBytes(proj.file_size_bytes)}
                    {proj.duration_seconds ? ` · ${proj.duration_seconds.toFixed(1)}s` : ""}
                    {proj.video_width && proj.video_height
                      ? ` · ${proj.video_width}×${proj.video_height}`
                      : ""}
                    {proj.detected_language
                      ? ` · Lang: ${proj.detected_language} (${Math.round((proj.language_probability ?? 0) * 100)}%)`
                      : ""}
                  </p>
                </div>

                <PipelineStepper status={proj.status} />

                {proj.transcript_warning && (
                  <Alert variant="warning" className="py-2.5 px-3 text-xs">
                    {proj.transcript_warning}
                  </Alert>
                )}

                {proj.status === "Failed" && proj.error_message && (
                  /busy|high demand|temporarily unavailable|503|429/i.test(
                    proj.error_message,
                  ) ? (
                    <Alert
                      variant="warning"
                      title="AI service temporarily busy"
                      className="py-2.5 px-3 text-xs"
                    >
                      {proj.error_message}
                    </Alert>
                  ) : (
                    <Alert variant="error" className="py-2.5 px-3 text-xs">
                      {proj.error_message}
                    </Alert>
                  )
                )}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3">
                <div className="flex flex-wrap items-center gap-2">
                  {proj.status === "Completed" && (
                    <Link
                      to={`/dashboard/projects/${proj.id}/clips`}
                      className={cn(buttonVariants({ variant: "primary", size: "sm" }))}
                    >
                      <Film className="h-3.5 w-3.5" aria-hidden="true" />
                      View Clips ({proj.clips_count})
                    </Link>
                  )}
                  {proj.status === "Failed" && (
                    <Button
                      size="sm"
                      disabled={retryMutation.isPending}
                      onClick={() => retryMutation.mutate(proj.id)}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      Retry Processing
                    </Button>
                  )}
                  {proj.status === "Uploaded" && (
                    <Button
                      size="sm"
                      disabled={startMutation.isPending}
                      onClick={() => startMutation.mutate(proj.id)}
                    >
                      <Play className="h-3.5 w-3.5" aria-hidden="true" />
                      Start Processing
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleInspect(proj)}
                  >
                    <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                    Source
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => {
                      setRenameTarget(proj);
                      setNewTitle(proj.title);
                    }}
                  >
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    Rename
                  </Button>
                </div>

                <Button
                  variant="ghost"
                  size="sm"
                  className="text-rose-700 hover:bg-rose-50 hover:text-rose-800"
                  onClick={() => setDeleteTarget(proj)}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Delete
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Rename dialog */}
      <Dialog
        open={Boolean(renameTarget)}
        onClose={() => setRenameTarget(null)}
        title="Rename Project"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!renameTarget || !newTitle.trim()) return;
            renameMutation.mutate({ id: renameTarget.id, title: newTitle.trim() });
          }}
          className="space-y-4"
        >
          <div>
            <Label htmlFor="rename-input">Project title</Label>
            <Input
              id="rename-input"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              placeholder="Enter project title"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setRenameTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" disabled={renameMutation.isPending}>
              {renameMutation.isPending ? "Saving..." : "Save Title"}
            </Button>
          </div>
        </form>
      </Dialog>

      {/* Delete confirmation dialog */}
      <Dialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        title="Delete Project Permanently?"
        description="This permanently removes the original video, extracted audio, clips, and exports from storage."
      >
        <Alert variant="warning" className="mb-4">
          Deleting <strong>{deleteTarget?.title}</strong> cannot be undone.
        </Alert>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button
            variant="danger"
            disabled={deleteMutation.isPending}
            onClick={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
          >
            {deleteMutation.isPending ? "Deleting..." : "Delete Permanently"}
          </Button>
        </div>
      </Dialog>

      {/* Source video preview modal */}
      <Dialog
        open={Boolean(previewProject)}
        onClose={() => setPreviewProject(null)}
        title={previewProject?.title ?? "Project Preview"}
        description={`${previewProject?.original_filename ?? ""} · Status: ${previewProject?.status ?? ""}`}
        className="max-w-2xl"
      >
        {previewProject?.preview_url ? (
          <video
            src={previewProject.preview_url}
            controls
            className="w-full max-h-[360px] rounded-xl bg-black"
          />
        ) : (
          <Alert variant="info">
            Video preview URL is unavailable for this project status.
          </Alert>
        )}
      </Dialog>
    </div>
  );
}
