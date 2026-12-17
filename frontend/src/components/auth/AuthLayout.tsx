import { ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { KaatloLogo } from "@/components/brand/KaatloLogo";
import { Badge } from "@/components/ui/Badge";

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export function AuthLayout({ title, subtitle, children }: AuthLayoutProps) {
  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-12 bg-slate-50">
      {/* Left editorial brand panel */}
      <div className="hidden lg:flex lg:col-span-5 flex-col justify-between bg-[#0B132B] p-10 text-white">
        <Link to="/" aria-label="Kaatlo home">
          <KaatloLogo variant="light" showTagline />
        </Link>

        <div className="max-w-md space-y-5">
          <Badge variant="teal" className="bg-teal-500/15 text-teal-200 border-teal-400/30">
            Impact-First Video Repurposing
          </Badge>
          <h2 className="text-3xl font-bold leading-tight text-white">
            Clips that keep the full meaning.
          </h2>
          <p className="text-sm leading-relaxed text-slate-300">
            Upload your long videos, get value-ranked vertical clips with transparent
            context-safety checks, and export accessible captions in English, Urdu,
            Hindi, and Arabic.
          </p>
          <div className="rounded-2xl border border-white/10 bg-white/5 p-4 text-xs text-slate-300 flex items-start gap-3">
            <ShieldCheck className="h-4 w-4 text-teal-400 shrink-0 mt-0.5" aria-hidden="true" />
            <span>
              Your uploaded videos remain private, are never used to train AI models,
              and are permanently deleted when you delete a project or account.
            </span>
          </div>
        </div>

        <div className="flex items-center gap-4 text-xs text-slate-400">
          <Link to="/terms" className="hover:text-white">
            Terms (Draft)
          </Link>
          <Link to="/privacy" className="hover:text-white">
            Privacy (Draft)
          </Link>
          <Link to="/dashboard" className="hover:text-teal-300">
            Dashboard UI Preview
          </Link>
        </div>
      </div>

      {/* Right form panel */}
      <main className="lg:col-span-7 flex flex-col items-center justify-center px-4 py-10 sm:px-8">
        <div className="mb-6 lg:hidden">
          <Link to="/">
            <KaatloLogo />
          </Link>
        </div>

        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xs sm:p-8">
          <div className="mb-6">
            <h1 className="text-2xl font-bold text-[#0B132B]">{title}</h1>
            <p className="mt-1.5 text-sm text-slate-600">{subtitle}</p>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
