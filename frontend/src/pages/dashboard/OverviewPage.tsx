import { useQuery } from "@tanstack/react-query";
import { Clock, Film, FolderPlus, Layers, ShieldCheck, UploadCloud } from "lucide-react";
import { Link } from "react-router-dom";
import { billingApi } from "@/api/billingApi";
import { projectsApi } from "@/api/projectsApi";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { buttonVariants } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

export function OverviewPage() {
  const { user } = useAuth();
  const projectsQuery = useQuery({
    queryKey: ["projects", "overview"],
    queryFn: () => projectsApi.list(),
  });
  const billingQuery = useQuery({
    queryKey: ["billing", "summary"],
    queryFn: () => billingApi.getSummary(),
  });

  const projects = projectsQuery.data ?? [];
  const summary = billingQuery.data;
  const isLoading = projectsQuery.isLoading || billingQuery.isLoading;

  const allowance = summary?.current_period_allowance_minutes ?? 30;
  const carriedOver = summary?.carried_over_minutes ?? 0;
  const totalBudget = allowance + carriedOver;
  const usedMinutes =
    summary?.total_used_minutes ??
    (summary?.carried_over_used_minutes ?? 0) + (summary?.current_period_used_minutes ?? 0);
  const remainingMinutes = summary?.total_remaining_minutes ?? 30;
  const carriedRemaining = summary?.carried_over_remaining_minutes ?? 0;
  const currentRemaining = summary?.current_period_remaining_minutes ?? 30;
  const usagePct = Math.min(100, Math.round((usedMinutes / Math.max(0.01, totalBudget)) * 100));

  const completedCount = projects.filter((p) => p.status === "Completed").length;
  const failedCount = projects.filter((p) => p.status === "Failed").length;
  const pendingCount = projects.filter(
    (p) => p.status === "Uploaded" || p.status === "Uploading",
  ).length;
  const inProgressCount = Math.max(0, projects.length - completedCount - failedCount - pendingCount);
  const breakdownParts: string[] = [];
  if (inProgressCount > 0) breakdownParts.push(`${inProgressCount} processing`);
  if (pendingCount > 0) breakdownParts.push(`${pendingCount} awaiting processing`);
  if (failedCount > 0) breakdownParts.push(`${failedCount} failed`);
  const projectsSubtitle =
    projects.length === 0
      ? "No projects in workspace yet"
      : completedCount === projects.length
        ? `${projects.length} of ${projects.length} workspace project${projects.length === 1 ? "" : "s"} completed`
        : `${projects.length} total in workspace · ${breakdownParts.join(", ")}`;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">
            Welcome back, {user?.full_name.split(" ")[0] || "Creator"}
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Turn long-form recordings into value-ranked, context-safe vertical Shorts.
          </p>
        </div>
        <Link
          to="/dashboard/new"
          className={cn(buttonVariants({ variant: "primary", size: "md" }))}
        >
          <UploadCloud className="h-4 w-4" aria-hidden="true" />
          Upload Video
        </Link>
      </div>

      {user && !user.is_email_verified && (
        <Alert variant="warning" title="Verify your email to unlock uploads">
          Free-tier accounts require email verification before uploading videos.{" "}
          <Link to="/verify-email" className="font-semibold underline">
            Open verification page
          </Link>
          .
        </Alert>
      )}

      {projectsQuery.isError && (
        <Alert variant="error" title="Could not load projects">
          Check that the backend API is running and refresh the page.
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {isLoading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Card key={i} className="p-5 space-y-3">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-8 w-20" />
              <Skeleton className="h-3 w-36" />
            </Card>
          ))
        ) : (
          <>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center justify-between">
                  <span>Completed Videos</span>
                  <Film className="h-4 w-4 text-teal-600" aria-hidden="true" />
                </CardDescription>
                <CardTitle className="text-3xl font-extrabold">
                  {completedCount}{" "}
                  <span className="text-base font-medium text-slate-400">
                    / {projects.length}
                  </span>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-slate-500">{projectsSubtitle}</p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center justify-between">
                  <span>Minutes Used (Period)</span>
                  <Clock className="h-4 w-4 text-violet-600" aria-hidden="true" />
                </CardDescription>
                <CardTitle className="text-3xl font-extrabold">
                  {usedMinutes.toFixed(2)}{" "}
                  <span className="text-base font-medium text-slate-400">min</span>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-teal-600 transition-all"
                    style={{ width: `${usagePct}%` }}
                  />
                </div>
                <p className="mt-1.5 text-xs text-slate-500">
                  {usagePct}% of {totalBudget.toFixed(0)}-min period budget
                  {carriedOver > 0 ? ` (${allowance.toFixed(0)}m + ${carriedOver.toFixed(0)}m carried)` : ""}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center justify-between">
                  <span>Remaining Minutes</span>
                  <Layers className="h-4 w-4 text-emerald-600" aria-hidden="true" />
                </CardDescription>
                <CardTitle className="text-3xl font-extrabold">
                  {remainingMinutes.toFixed(2)}{" "}
                  <span className="text-base font-medium text-slate-400">min</span>
                </CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-slate-500">
                  Carried-over: {carriedRemaining.toFixed(2)}m · Current:{" "}
                  {currentRemaining.toFixed(2)}m
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription className="flex items-center justify-between">
                  <span>Current Plan</span>
                  <ShieldCheck className="h-4 w-4 text-[#0B132B]" aria-hidden="true" />
                </CardDescription>
                <CardTitle className="text-2xl font-extrabold capitalize">
                  {summary?.plan_name ?? user?.plan_tier ?? "Free"} Tier
                </CardTitle>
              </CardHeader>
              <CardContent>
                <Link
                  to="/dashboard/billing"
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  Manage rollover &amp; plan &rarr;
                </Link>
              </CardContent>
            </Card>
          </>
        )}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-5 flex flex-col justify-between">
          <CardHeader>
            <CardTitle>Quick Upload</CardTitle>
            <CardDescription>
              Upload your own MP4 or MOV recording. Files are validated with ffprobe
              and stored privately.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-2xl border-2 border-dashed border-slate-200 bg-slate-50 p-6 text-center">
              <UploadCloud className="mx-auto h-8 w-8 text-teal-600" aria-hidden="true" />
              <p className="mt-2 text-sm font-semibold text-[#0B132B]">
                Ready to upload a video?
              </p>
              <p className="mt-1 text-xs text-slate-500">
                MP4 &amp; MOV only · Auto-detect, English, Urdu, Hindi, Arabic
              </p>
              <Link
                to="/dashboard/new"
                className={cn(buttonVariants({ variant: "primary", size: "sm" }), "mt-4")}
              >
                Choose Video File
              </Link>
            </div>
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <div>
              <CardTitle>Recent Projects</CardTitle>
              <CardDescription>
                Your uploaded videos stored in your private workspace.
              </CardDescription>
            </div>
            <Link
              to="/dashboard/projects"
              className="text-xs font-semibold text-teal-700 hover:underline"
            >
              View all
            </Link>
          </CardHeader>

          <CardContent>
            {isLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={i} className="h-14 w-full" />
                ))}
              </div>
            ) : projects.length === 0 ? (
              <div className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-6 text-center">
                <FolderPlus className="mx-auto h-7 w-7 text-slate-400" aria-hidden="true" />
                <p className="mt-2 text-sm font-semibold text-[#0B132B]">
                  No projects yet
                </p>
                <p className="mt-1 text-xs text-slate-600">
                  Upload an MP4 or MOV video to create your first project.
                </p>
                <Link
                  to="/dashboard/new"
                  className={cn(buttonVariants({ variant: "primary", size: "sm" }), "mt-4")}
                >
                  Create New Project
                </Link>
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {projects.slice(0, 4).map((proj) => (
                  <div
                    key={proj.id}
                    className="flex flex-wrap items-center justify-between gap-3 py-3"
                  >
                    <div>
                      <p className="text-sm font-semibold text-[#0B132B]">{proj.title}</p>
                      <p className="text-xs text-slate-500">
                        {proj.original_filename} ·{" "}
                        {proj.duration_seconds ? `${proj.duration_seconds.toFixed(1)}s` : "Probing"} ·{" "}
                        {proj.language_preference}
                      </p>
                    </div>
                    <Badge variant={proj.status === "Completed" ? "safe" : "teal"}>
                      {proj.status}
                    </Badge>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
