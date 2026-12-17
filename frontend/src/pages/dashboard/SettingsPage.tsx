import { AlertTriangle, CheckCircle2, Lock, Shield, Trash2, User } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { authApi } from "@/api/authApi";
import { ApiError } from "@/api/client";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/Card";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/context/AuthContext";
import { calculateContrastRatio, cn } from "@/lib/utils";

type SettingsTab = "profile" | "captions" | "security" | "privacy";

const TABS: Array<{ id: SettingsTab; label: string }> = [
  { id: "profile", label: "Profile" },
  { id: "captions", label: "Caption Defaults & RTL" },
  { id: "security", label: "Password & Security" },
  { id: "privacy", label: "Data & Privacy" },
];

export function SettingsPage() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const { pushToast } = useToast();

  const [activeTab, setActiveTab] = useState<SettingsTab>("captions");
  const [displayName, setDisplayName] = useState(user?.full_name ?? "");
  const [defaultLang, setDefaultLang] = useState<"en" | "ur" | "hi" | "ar">(
    (user?.default_caption_language as "en" | "ur" | "hi" | "ar") || "ur",
  );
  const [sampleText, setSampleText] = useState("بنیادی اصول ہمیشہ کام آتے ہیں۔");
  const [textColor, setTextColor] = useState(
    user?.default_caption_style?.primary_color ?? "#FFFFFF",
  );
  const [bgColor, setBgColor] = useState(
    user?.default_caption_style?.background_color ?? "#0F172A",
  );

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [deletingAccount, setDeletingAccount] = useState(false);

  const isRtl = defaultLang === "ur" || defaultLang === "ar";
  const contrast = calculateContrastRatio(textColor, bgColor);
  const lowContrast = contrast < 4.5;

  function handleLanguageSwitch(lang: "en" | "ur" | "hi" | "ar") {
    setDefaultLang(lang);
    if (lang === "ur") setSampleText("بنیادی اصول ہمیشہ کام آتے ہیں۔");
    else if (lang === "ar") setSampleText("المبادئ الأساسية تدوم دائماً.");
    else if (lang === "hi") setSampleText("बुनियादी सिद्धांत हमेशा काम आते हैं।");
    else setSampleText("Core principles always stay relevant.");
  }

  async function saveProfile(e: React.FormEvent) {
    e.preventDefault();
    if (displayName.trim().length < 2) return;
    setSaving(true);
    try {
      const updated = await authApi.updateProfile({ full_name: displayName.trim() });
      setUser(updated);
      pushToast({ kind: "success", title: "Profile updated" });
    } catch (err) {
      pushToast({
        kind: "warning",
        title: "Save failed",
        description: err instanceof ApiError ? err.message : "Could not update profile.",
      });
    } finally {
      setSaving(false);
    }
  }

  async function saveCaptionDefaults() {
    setSaving(true);
    try {
      const updated = await authApi.updateProfile({
        default_caption_language: defaultLang,
        default_caption_style: {
          preset: "high_contrast_box",
          primary_color: textColor,
          background_color: bgColor,
          position: "bottom",
        },
      });
      setUser(updated);
      pushToast({ kind: "success", title: "Caption defaults saved" });
    } catch (err) {
      pushToast({
        kind: "warning",
        title: "Save failed",
        description: err instanceof ApiError ? err.message : "Could not save defaults.",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleChangePassword(e: React.FormEvent) {
    e.preventDefault();
    if (!currentPassword || newPassword.length < 8) {
      pushToast({
        kind: "warning",
        title: "Check password fields",
        description: "Enter your current password and a new password of at least 8 characters.",
      });
      return;
    }
    setSaving(true);
    try {
      const res = await authApi.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      pushToast({ kind: "success", title: "Password changed", description: res.message });
    } catch (err) {
      pushToast({
        kind: "warning",
        title: "Password update failed",
        description: err instanceof ApiError ? err.message : "Could not change password.",
      });
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteAccount() {
    setDeletingAccount(true);
    try {
      await authApi.deleteAccount();
      setUser(null);
      setDeleteDialogOpen(false);
      pushToast({
        kind: "success",
        title: "Account permanently deleted",
        description: "All user records and uploaded media files were removed.",
      });
      navigate("/", { replace: true });
    } catch (err) {
      pushToast({
        kind: "warning",
        title: "Account deletion failed",
        description: err instanceof ApiError ? err.message : "Could not delete account.",
      });
    } finally {
      setDeletingAccount(false);
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-[#0B132B] sm:text-3xl">Settings</h1>
        <p className="mt-1 text-sm text-slate-600">
          Manage your account profile, RTL caption accessibility defaults, security, and data deletion.
        </p>
      </div>

      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-3" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={activeTab === t.id}
            onClick={() => setActiveTab(t.id)}
            className={cn(
              "rounded-lg px-3.5 py-2 text-sm font-medium transition-colors cursor-pointer",
              activeTab === t.id
                ? "bg-[#0B132B] text-white"
                : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === "profile" && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <User className="h-4 w-4 text-teal-600" aria-hidden="true" />
              Profile Details
            </CardTitle>
            <CardDescription>Signed in as {user?.email}</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={saveProfile} className="space-y-4">
              <div className="max-w-md">
                <Label htmlFor="settings-name">Display name</Label>
                <Input
                  id="settings-name"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                />
              </div>
              <Button type="submit" disabled={saving}>
                {saving ? "Saving..." : "Save Profile"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {activeTab === "captions" && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>Default Caption Language &amp; RTL Contrast Checker</CardTitle>
                <CardDescription>
                  Test right-to-left (RTL) input and WCAG 2.1 contrast warnings live.
                </CardDescription>
              </div>
              <Badge variant={lowContrast ? "warning" : "safe"}>
                Contrast: {contrast}:1
              </Badge>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <Label htmlFor="caption-lang">Default language</Label>
                <select
                  id="caption-lang"
                  value={defaultLang}
                  onChange={(e) =>
                    handleLanguageSwitch(e.target.value as "en" | "ur" | "hi" | "ar")
                  }
                  className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
                >
                  <option value="en">English (LTR)</option>
                  <option value="ur">Urdu (RTL)</option>
                  <option value="ar">Arabic (RTL)</option>
                  <option value="hi">Hindi (LTR)</option>
                </select>
              </div>

              <div>
                <Label htmlFor="caption-fg">Text color</Label>
                <div className="flex items-center gap-2">
                  <input
                    id="caption-fg"
                    type="color"
                    value={textColor}
                    onChange={(e) => setTextColor(e.target.value)}
                    className="h-10 w-12 rounded border border-slate-300 cursor-pointer"
                  />
                  <Input
                    value={textColor}
                    onChange={(e) => setTextColor(e.target.value)}
                    aria-label="Caption text hex color"
                  />
                </div>
              </div>

              <div>
                <Label htmlFor="caption-bg">Box background</Label>
                <div className="flex items-center gap-2">
                  <input
                    id="caption-bg"
                    type="color"
                    value={bgColor}
                    onChange={(e) => setBgColor(e.target.value)}
                    className="h-10 w-12 rounded border border-slate-300 cursor-pointer"
                  />
                  <Input
                    value={bgColor}
                    onChange={(e) => setBgColor(e.target.value)}
                    aria-label="Caption background hex color"
                  />
                </div>
              </div>
            </div>

            <div>
              <Label htmlFor="caption-rtl-input">
                Caption text preview ({isRtl ? "RTL active" : "LTR active"})
              </Label>
              <Input
                id="caption-rtl-input"
                dir={isRtl ? "rtl" : "ltr"}
                value={sampleText}
                onChange={(e) => setSampleText(e.target.value)}
                className={cn(
                  defaultLang === "ur" && "font-rtl-urdu text-base py-3 h-12",
                  defaultLang === "ar" && "font-rtl-arabic text-base",
                )}
              />
            </div>

            <div className="rounded-xl bg-slate-900 p-6 text-center">
              <span
                dir={isRtl ? "rtl" : "ltr"}
                style={{ color: textColor, backgroundColor: bgColor }}
                className={cn(
                  "inline-block rounded-lg px-4 py-2 text-base font-semibold shadow-sm",
                  defaultLang === "ur" && "font-rtl-urdu text-lg",
                  defaultLang === "ar" && "font-rtl-arabic text-lg",
                )}
              >
                {sampleText || "Caption preview"}
              </span>
            </div>

            {lowContrast ? (
              <Alert variant="warning" title={`Contrast warning (${contrast}:1)`}>
                <div className="flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 text-amber-700 shrink-0" />
                  <span>
                    Below WCAG AA 4.5:1 readability threshold. Choose higher contrast colors.
                  </span>
                </div>
              </Alert>
            ) : (
              <Alert variant="success" title={`Contrast passed (${contrast}:1)`}>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />
                  <span>Meets WCAG AA accessibility contrast for burned-in captions.</span>
                </div>
              </Alert>
            )}

            <Button onClick={saveCaptionDefaults} disabled={saving}>
              {saving ? "Saving..." : "Save Caption Defaults"}
            </Button>
          </CardContent>
        </Card>
      )}

      {activeTab === "security" && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-teal-600" aria-hidden="true" />
              Password &amp; Session Security
            </CardTitle>
            <CardDescription>
              Passwords are hashed with Argon2id and sessions use httpOnly cookies with CSRF protection.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleChangePassword} className="space-y-4 max-w-md">
              <div>
                <Label htmlFor="curr-pw">Current password</Label>
                <Input
                  id="curr-pw"
                  type="password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
              </div>
              <div>
                <Label htmlFor="new-pw">New password</Label>
                <Input
                  id="new-pw"
                  type="password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters"
                />
              </div>
              <Button type="submit" disabled={saving}>
                {saving ? "Updating..." : "Update Password"}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {activeTab === "privacy" && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-teal-600" aria-hidden="true" />
              Data Ownership &amp; Real Deletion
            </CardTitle>
            <CardDescription>
              Uploaded videos are never used to train AI models. Deleting your account
              permanently deletes every source video, asset, and database record.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-3">
            <Button variant="danger" onClick={() => setDeleteDialogOpen(true)}>
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              Delete Account Permanently
            </Button>
          </CardContent>
        </Card>
      )}

      <Dialog
        open={deleteDialogOpen}
        onClose={() => setDeleteDialogOpen(false)}
        title="Delete Account Permanently?"
        description="This permanently deletes your account, all projects, and all uploaded videos from storage."
      >
        <Alert variant="warning" className="mb-4">
          This action is irreversible and removes all files from storage immediately.
        </Alert>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setDeleteDialogOpen(false)}>
            Cancel
          </Button>
          <Button variant="danger" disabled={deletingAccount} onClick={handleDeleteAccount}>
            {deletingAccount ? "Deleting..." : "Confirm Account Deletion"}
          </Button>
        </div>
      </Dialog>
    </div>
  );
}
