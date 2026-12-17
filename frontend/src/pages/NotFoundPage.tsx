import { Link } from "react-router-dom";
import { KaatloLogo } from "@/components/brand/KaatloLogo";
import { buttonVariants } from "@/components/ui/Button";
import { cn } from "@/lib/utils";

export function NotFoundPage() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-slate-50 px-4 text-center">
      <KaatloLogo size="lg" />
      <h1 className="mt-6 text-3xl font-bold text-[#0B132B]">Page not found</h1>
      <p className="mt-2 max-w-md text-sm text-slate-600">
        The route you opened does not exist. Return to the Kaatlo landing page or
        explore the Creator Dashboard UI.
      </p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <Link to="/" className={cn(buttonVariants({ variant: "primary", size: "md" }))}>
          Back to Home
        </Link>
        <Link
          to="/dashboard"
          className={cn(buttonVariants({ variant: "outline", size: "md" }))}
        >
          Open Dashboard Preview
        </Link>
      </div>
    </div>
  );
}
