import { useMutation } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { ApiError } from "@/api/client";
import { SUPPORT_EMAIL, supportApi, type SupportTopic } from "@/api/supportApi";
import { TurnstileWidget } from "@/components/auth/TurnstileWidget";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Input, Label } from "@/components/ui/Input";
import { useToast } from "@/components/ui/ToastProvider";
import { useAuth } from "@/context/AuthContext";

interface SupportContactContextValue {
  openSupportModal: (topic?: SupportTopic) => void;
}

const SupportContactContext = createContext<SupportContactContextValue>({
  openSupportModal: () => undefined,
});

export function useSupportContact() {
  return useContext(SupportContactContext);
}

export function SupportContactProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const { pushToast } = useToast();

  const [open, setOpen] = useState(false);
  const [topic, setTopic] = useState<SupportTopic>("support");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null);
  const [turnstileReset, setTurnstileReset] = useState(0);
  const [formError, setFormError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const turnstileEnabled = Boolean(
    (
      window.__KAATLO_CONFIG__?.turnstileSiteKey ??
      import.meta.env.VITE_TURNSTILE_SITE_KEY ??
      ""
    ).trim(),
  );

  const openSupportModal = useCallback(
    (initialTopic: SupportTopic = "support") => {
      setTopic(initialTopic);
      setName((prev) => prev || user?.full_name || "");
      setEmail((prev) => prev || user?.email || "");
      setFormError(null);
      setSuccessMsg(null);
      setOpen(true);
    },
    [user?.email, user?.full_name],
  );

  const submitMutation = useMutation({
    mutationFn: () =>
      supportApi.sendContact({
        name: name.trim(),
        email: email.trim(),
        message: message.trim(),
        topic,
        turnstile_token: turnstileToken,
      }),
    onSuccess: (res) => {
      setFormError(null);
      setSuccessMsg(res.message);
      setMessage("");
      setTurnstileReset((v) => v + 1);
      pushToast({ kind: "success", title: "Message sent", description: res.message });
    },
    onError: (err) => {
      setTurnstileReset((v) => v + 1);
      setFormError(
        err instanceof ApiError
          ? err.message
          : "Unable to send your message right now. Please try again shortly.",
      );
    },
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    setSuccessMsg(null);

    if (name.trim().length < 2) {
      setFormError("Please enter your name (at least 2 characters).");
      return;
    }
    if (!email.trim() || !email.includes("@")) {
      setFormError("Please enter a valid email address so we can reply.");
      return;
    }
    if (message.trim().length < 10) {
      setFormError("Please describe your question or copyright notice (at least 10 characters).");
      return;
    }
    if (turnstileEnabled && !turnstileToken) {
      setFormError("Please complete the human verification challenge before submitting.");
      return;
    }

    submitMutation.mutate();
  }

  return (
    <SupportContactContext.Provider value={{ openSupportModal }}>
      {children}

      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title={topic === "copyright" ? "Copyright Complaint" : "Contact Support"}
        description={`Send a direct message to ${SUPPORT_EMAIL}. We will reply to your email address.`}
      >
        {successMsg ? (
          <div className="space-y-4">
            <Alert variant="success" title="Message received">
              {successMsg}
            </Alert>
            <div className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setSuccessMsg(null)}>
                Send another message
              </Button>
              <Button onClick={() => setOpen(false)}>Done</Button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4" noValidate>
            {formError && <Alert variant="error">{formError}</Alert>}

            <div>
              <Label htmlFor="support-topic">Topic</Label>
              <select
                id="support-topic"
                value={topic}
                disabled={submitMutation.isPending}
                onChange={(e) => setTopic(e.target.value as SupportTopic)}
                className="flex h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20"
              >
                <option value="support">Contact Support</option>
                <option value="copyright">Copyright Complaint / Takedown</option>
              </select>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <Label htmlFor="support-name">Name</Label>
                <Input
                  id="support-name"
                  value={name}
                  disabled={submitMutation.isPending}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Your full name"
                  required
                />
              </div>

              <div>
                <Label htmlFor="support-email">Email</Label>
                <Input
                  id="support-email"
                  type="email"
                  value={email}
                  disabled={submitMutation.isPending}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  required
                />
              </div>
            </div>

            <div>
              <Label htmlFor="support-message">Message</Label>
              <textarea
                id="support-message"
                rows={4}
                value={message}
                disabled={submitMutation.isPending}
                onChange={(e) => setMessage(e.target.value)}
                placeholder={
                  topic === "copyright"
                    ? "Identify the copyrighted work, the project or clip reference, and your contact details."
                    : "How can we help?"
                }
                required
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-teal-600 focus:outline-none focus:ring-2 focus:ring-teal-600/20 disabled:bg-slate-50"
              />
            </div>

            {turnstileEnabled && (
              <TurnstileWidget
                onTokenChange={setTurnstileToken}
                resetSignal={turnstileReset}
                action="support_contact"
              />
            )}

            <div className="flex items-center justify-end gap-2 pt-1">
              <Button
                type="button"
                variant="outline"
                disabled={submitMutation.isPending}
                onClick={() => setOpen(false)}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={submitMutation.isPending || (turnstileEnabled && !turnstileToken)}
              >
                {submitMutation.isPending ? "Sending..." : "Submit"}
              </Button>
            </div>
          </form>
        )}
      </Dialog>
    </SupportContactContext.Provider>
  );
}
