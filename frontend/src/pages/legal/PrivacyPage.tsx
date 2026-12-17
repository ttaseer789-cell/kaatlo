import { Link } from "react-router-dom";
import { Footer } from "@/components/landing/Footer";
import { Navbar } from "@/components/landing/Navbar";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";

export function PrivacyPage() {
  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar />
      <main className="flex-1 mx-auto w-full max-w-3xl px-4 py-12 sm:px-6">
        <Badge variant="warning" className="mb-3">
          Draft — Requires Legal Review Before Launch
        </Badge>
        <h1 className="text-3xl font-bold text-[#0B132B]">Privacy Policy (Draft)</h1>
        <p className="mt-2 text-sm text-slate-500">
          Status: Preliminary product draft requiring legal review before commercial launch.
        </p>

        <Alert variant="warning" className="mt-6" title="Legal Review Notice">
          This draft documents Kaatlo&apos;s privacy-by-design commitments and must
          be reviewed by legal counsel prior to launch.
        </Alert>

        <div className="mt-8 space-y-6 rounded-2xl border border-slate-200 bg-white p-6 text-sm leading-relaxed text-slate-700 sm:p-8">
          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">1. Data We Store</h2>
            <p className="mt-2">
              When you create an account and upload videos, Kaatlo stores your
              account email, hashed password, project metadata, uploaded source
              videos, extracted audio, transcripts, generated clips, and billing
              usage logs (processing minutes and AI/transcription run metrics).
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">
              2. No AI Model Training on User Videos
            </h2>
            <p className="mt-2">
              <strong>Uploaded videos, audio tracks, transcripts, and exported clips are never used to train AI or speech models.</strong>{" "}
              Media is stored in private object storage buckets and accessed only
              via short-lived signed URLs for your account.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">
              3. Retention &amp; Real Deletion
            </h2>
            <p className="mt-2">
              Media files remain stored while your project is active so you can
              re-edit captions and re-export clips. Deleting a project immediately
              triggers permanent deletion of its original video, extracted audio,
              clips, and exports from object storage. Deleting your account
              permanently removes your personal records and all associated files.
            </p>
          </section>
        </div>

        <div className="mt-6 text-sm">
          <Link to="/terms" className="font-semibold text-teal-700 hover:underline">
            Read Terms of Service (Draft) &rarr;
          </Link>
        </div>
      </main>
      <Footer />
    </div>
  );
}
