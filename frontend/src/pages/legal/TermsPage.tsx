import { Link } from "react-router-dom";
import { SUPPORT_EMAIL } from "@/api/supportApi";
import { Footer } from "@/components/landing/Footer";
import { Navbar } from "@/components/landing/Navbar";
import { useSupportContact } from "@/components/support/SupportContactProvider";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Badge";

export function TermsPage() {
  const { openSupportModal } = useSupportContact();

  return (
    <div className="min-h-screen flex flex-col bg-slate-50">
      <Navbar />
      <main className="flex-1 mx-auto w-full max-w-3xl px-4 py-12 sm:px-6">
        <Badge variant="warning" className="mb-3">
          Draft — Requires Legal Review Before Launch
        </Badge>
        <h1 className="text-3xl font-bold text-[#0B132B]">Terms of Service (Draft)</h1>
        <p className="mt-2 text-sm text-slate-500">
          Status: Preliminary product draft for review by qualified legal counsel before production launch.
        </p>

        <Alert variant="warning" className="mt-6" title="Legal Review Notice">
          This document is a placeholder draft outlining Kaatlo&apos;s core creator
          ownership and copyright rules. It must be reviewed by legal counsel prior
          to commercial launch.
        </Alert>

        <div className="mt-8 space-y-6 rounded-2xl border border-slate-200 bg-white p-6 text-sm leading-relaxed text-slate-700 sm:p-8">
          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">
              1. Content Ownership &amp; Permission Rule
            </h2>
            <p className="mt-2">
              You retain 100% ownership of the videos, audio, transcripts, and
              exported clips you create on Kaatlo. By uploading a file, you
              represent and warrant that{" "}
              <strong>you own the video or have explicit permission to use and repurpose it</strong>.
              Uploading third-party videos without authorization is prohibited.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">
              2. Direct File Uploads Only
            </h2>
            <p className="mt-2">
              Kaatlo only accepts direct MP4 and MOV uploads and does not fetch
              videos from external social media URLs.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">
              3. Copyright Complaints &amp; Takedown Process
            </h2>
            <p className="mt-2">
              If you believe content processed through Kaatlo infringes your
              copyright, send a written notice identifying the copyrighted work,
              relevant project or clip reference, and your contact information via{" "}
              <button
                type="button"
                onClick={() => openSupportModal("copyright")}
                className="text-teal-700 underline cursor-pointer"
              >
                {SUPPORT_EMAIL}
              </button>
              . Verified notices will be reviewed promptly and infringing files
              removed from storage.
            </p>
          </section>

          <section>
            <h2 className="text-lg font-bold text-[#0B132B]">
              4. Billing &amp; One-Click Cancellation
            </h2>
            <p className="mt-2">
              Paid subscriptions renew monthly until cancelled. You may cancel at
              any time in one click from Usage &amp; Billing. Unused monthly
              minutes roll over once into the following billing period and expire
              at the end of that period.
            </p>
          </section>
        </div>

        <div className="mt-6 text-sm">
          <Link to="/privacy" className="font-semibold text-teal-700 hover:underline">
            Read Privacy Policy (Draft) &rarr;
          </Link>
        </div>
      </main>
      <Footer />
    </div>
  );
}
