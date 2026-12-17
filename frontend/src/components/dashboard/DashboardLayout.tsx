import {
  CreditCard,
  FolderKanban,
  HelpCircle,
  LayoutDashboard,
  LogOut,
  Menu,
  PlusCircle,
  Settings,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { KaatloLogo } from "@/components/brand/KaatloLogo";
import { Badge } from "@/components/ui/Badge";
import { useAuth } from "@/context/AuthContext";
import { cn } from "@/lib/utils";

const SIDEBAR_ITEMS = [
  { label: "Overview", to: "/dashboard", icon: LayoutDashboard, end: true },
  { label: "My Projects", to: "/dashboard/projects", icon: FolderKanban, end: false },
  { label: "Create New Project", to: "/dashboard/new", icon: PlusCircle, end: false },
  { label: "Usage & Billing", to: "/dashboard/billing", icon: CreditCard, end: false },
  { label: "Settings", to: "/dashboard/settings", icon: Settings, end: false },
  { label: "Help & Support", to: "/dashboard/help", icon: HelpCircle, end: false },
];

function SidebarNav({
  onNavigate,
  onSignOut,
  userName,
  userEmail,
}: {
  onNavigate?: () => void;
  onSignOut: () => void;
  userName: string;
  userEmail: string;
}) {
  return (
    <div className="flex h-full flex-col justify-between bg-[#0B132B] px-4 py-5 text-slate-200">
      <div>
        <Link to="/" onClick={onNavigate} className="block px-2">
          <KaatloLogo variant="light" />
        </Link>

        <nav aria-label="Dashboard navigation" className="mt-8 space-y-1">
          {SIDEBAR_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={onNavigate}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-teal-600 text-white shadow-xs"
                      : "text-slate-300 hover:bg-white/10 hover:text-white",
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t border-white/10 pt-4">
        <div className="rounded-xl bg-white/5 px-3 py-2.5 text-xs text-slate-300">
          <p className="truncate font-semibold text-white">{userName}</p>
          <p className="mt-0.5 truncate text-slate-400">{userEmail}</p>
        </div>
        <button
          type="button"
          onClick={onSignOut}
          className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-medium text-slate-300 hover:bg-white/10 hover:text-white transition-colors cursor-pointer"
        >
          <LogOut className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>Sign Out</span>
        </button>
      </div>
    </div>
  );
}

export function DashboardLayout({ children }: { children?: ReactNode }) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  async function handleSignOut() {
    await logout();
    navigate("/login", { replace: true });
  }

  const userName = user?.full_name ?? "Creator";
  const userEmail = user?.email ?? "";

  return (
    <div className="min-h-screen bg-slate-50 lg:grid lg:grid-cols-[260px_1fr]">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-slate-900 focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white focus:shadow-lg"
      >
        Skip to main content
      </a>
      {/* Desktop sidebar */}
      <aside className="hidden lg:block lg:sticky lg:top-0 lg:h-screen">
        <SidebarNav
          onSignOut={handleSignOut}
          userName={userName}
          userEmail={userEmail}
        />
      </aside>

      {/* Mobile slide-over drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => setDrawerOpen(false)}
            aria-hidden="true"
          />
          <div className="relative z-10 w-72 max-w-[85vw] h-full shadow-2xl">
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              aria-label="Close sidebar"
              className="absolute right-3 top-4 rounded-lg p-1.5 text-slate-300 hover:bg-white/10 hover:text-white cursor-pointer"
            >
              <X className="h-5 w-5" />
            </button>
            <SidebarNav
              onNavigate={() => setDrawerOpen(false)}
              onSignOut={handleSignOut}
              userName={userName}
              userEmail={userEmail}
            />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-col">
        {/* Top bar */}
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/95 px-4 py-3 backdrop-blur-sm sm:px-6">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open dashboard menu"
              className="inline-flex lg:hidden items-center justify-center rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>
            <Badge variant="teal" className="capitalize">
              {user?.plan_tier ?? "free"} plan
            </Badge>
            {user && !user.is_email_verified && (
              <Link to="/verify-email">
                <Badge variant="warning">Email unverified — Verify to upload</Badge>
              </Link>
            )}
          </div>

          <div className="flex items-center gap-3 text-xs text-slate-600">
            <span className="hidden sm:inline">Signed in as {userName}</span>
          </div>
        </header>

        <main id="main-content" className="flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-6xl">{children ?? <Outlet />}</div>
        </main>
      </div>
    </div>
  );
}
