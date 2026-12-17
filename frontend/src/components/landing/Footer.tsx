import { Link } from "react-router-dom";
import { SUPPORT_EMAIL } from "@/api/supportApi";
import { KaatloLogo } from "@/components/brand/KaatloLogo";
import { useSupportContact } from "@/components/support/SupportContactProvider";

export function Footer() {
  const { openSupportModal } = useSupportContact();
  return (
    <footer className="border-t border-slate-200 bg-[#0B132B] text-slate-300">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 gap-8 md:grid-cols-4">
          <div className="md:col-span-2">
            <KaatloLogo variant="light" showTagline />
            <p className="mt-4 max-w-sm text-sm leading-relaxed text-slate-400">
              Long videos in, ready-to-post Shorts out. Built to keep full
              meaning, protect context, and make captions accessible across
              English, Urdu, Hindi, and Arabic.
            </p>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-white">
              Product
            </h3>
            <ul className="mt-3 space-y-2 text-sm">
              <li>
                <a href="/#features" className="hover:text-white transition-colors">
                  Features
                </a>
              </li>
              <li>
                <a href="/#how-it-works" className="hover:text-white transition-colors">
                  How It Works
                </a>
              </li>
              <li>
                <a href="/#pricing" className="hover:text-white transition-colors">
                  Pricing
                </a>
              </li>
              <li>
                <Link to="/dashboard" className="hover:text-white transition-colors">
                  Creator Dashboard Preview
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-white">
              Legal &amp; Support
            </h3>
            <ul className="mt-3 space-y-2 text-sm">
              <li>
                <Link to="/terms" className="hover:text-white transition-colors">
                  Terms of Service (Draft)
                </Link>
              </li>
              <li>
                <Link to="/privacy" className="hover:text-white transition-colors">
                  Privacy Policy (Draft)
                </Link>
              </li>
              <li>
                <Link to="/dashboard/help" className="hover:text-white transition-colors">
                  Help &amp; Copyright Contact
                </Link>
              </li>
              <li>
                <button
                  type="button"
                  onClick={() => openSupportModal("support")}
                  className="hover:text-white transition-colors cursor-pointer text-left"
                >
                  {SUPPORT_EMAIL}
                </button>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-start justify-between gap-3 border-t border-white/10 pt-6 text-xs text-slate-400 sm:flex-row sm:items-center">
          <p>&copy; {new Date().getFullYear()} Kaatlo. All rights reserved.</p>
          <p>
            Terms and Privacy pages are product drafts requiring legal review before launch.
          </p>
        </div>
      </div>
    </footer>
  );
}
