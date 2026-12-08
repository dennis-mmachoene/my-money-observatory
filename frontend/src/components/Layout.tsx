import { Activity, House, MessageCircleQuestion, ReceiptText, Search, Telescope, TrendingUp, Upload, UserRound, Wallet } from "lucide-react";
import type { ReactNode } from "react";
import { NavLink } from "react-router";
import { useAuth } from "../lib/useAuth";

const NAV = [
  { to: "/", label: "Home", icon: House },
  { to: "/spending", label: "Spending", icon: Wallet },
  { to: "/patterns", label: "Patterns", icon: Activity },
  { to: "/future", label: "Future", icon: TrendingUp },
  { to: "/transactions", label: "Transactions", icon: ReceiptText },
] as const;

function Brand() {
  return (
    <NavLink to="/" className="flex items-center gap-2 font-display text-lg font-bold">
      <span className="grid size-9 place-items-center rounded-xl bg-brand text-on-brand">
        <Telescope aria-hidden size={20} />
      </span>
      <span>
        <span className="sm:hidden">Observatory</span>
        <span className="hidden sm:inline">My Money Observatory</span>
      </span>
    </NavLink>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  const { mode } = useAuth();
  return (
    <div className="min-h-dvh lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-card focus:p-3">
        Skip to content
      </a>

      {/* Wide screens: navigation rail on the left. */}
      <aside className="hidden lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-64 lg:shrink-0 lg:flex-col lg:gap-6 lg:border-r lg:border-line lg:bg-card lg:p-5">
        <Brand />
        <nav aria-label="Main" className="flex flex-col gap-1">
          {NAV.map((n) => (
            <RailLink key={n.to} {...n} />
          ))}
          <RailLink to="/ask" label="Ask" icon={MessageCircleQuestion} />
          <RailLink to="/search" label="Search" icon={Search} />
        </nav>
        <div className="mt-auto flex flex-col gap-1 border-t border-line pt-4">
          <RailLink to="/upload" label="Add statements" icon={Upload} />
          <RailLink to="/account" label="Your data" icon={UserRound} />
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Phones and tablets: top bar. */}
        <header className="sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-line bg-page/95 px-4 py-2.5 backdrop-blur lg:hidden">
          <Brand />
          <div className="flex items-center gap-1">
            <NavLink
              to="/search"
              aria-label="Search"
              className={({ isActive }) =>
                `grid size-11 place-items-center rounded-xl ${isActive ? "bg-brand-soft text-brand-ink" : "hover:bg-brand-soft"}`
              }
            >
              <Search aria-hidden size={18} />
            </NavLink>
            <NavLink
              to="/ask"
              className={({ isActive }) =>
                `inline-flex min-h-11 items-center gap-1.5 rounded-xl px-3 font-semibold ${isActive ? "bg-brand-soft text-brand-ink" : "hover:bg-brand-soft"}`
              }
            >
              <MessageCircleQuestion aria-hidden size={18} />
              Ask
            </NavLink>
            <NavLink to="/upload" className="inline-flex min-h-11 items-center gap-1.5 rounded-xl bg-brand px-3 font-semibold text-on-brand">
              <Upload aria-hidden size={18} />
              <span>Add</span>
              <span className="sr-only">statements</span>
            </NavLink>
            <NavLink to="/account" aria-label="Your data" className="grid size-11 place-items-center rounded-xl hover:bg-brand-soft">
              <UserRound aria-hidden />
            </NavLink>
          </div>
        </header>

        {mode === "local" && (
          <aside aria-label="Local mode notice" className="bg-watch-soft px-4 py-2 text-sm text-watch">
            Local mode: sign-in is not set up, so this app uses the API's local dev user.
          </aside>
        )}

        <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 pb-28 pt-5 sm:px-6 lg:pb-10">
          {children}
        </main>
      </div>

      {/* Phones and tablets: bottom navigation. */}
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-5 border-t border-line bg-card pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {NAV.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              `flex min-h-16 flex-col items-center justify-center gap-0.5 text-xs font-semibold ${isActive ? "text-brand" : "text-muted"}`
            }
          >
            {({ isActive }) => (
              <>
                <span className={`grid h-8 w-14 place-items-center rounded-full ${isActive ? "bg-brand-soft" : ""}`}>
                  <Icon aria-hidden size={22} />
                </span>
                {label}
              </>
            )}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

function RailLink({ to, label, icon: Icon }: { to: string; label: string; icon: typeof House }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        `flex min-h-11 items-center gap-3 rounded-xl px-3 font-semibold ${isActive ? "bg-brand-soft text-brand-ink" : "text-muted hover:text-ink"}`
      }
    >
      <Icon aria-hidden size={20} />
      {label}
    </NavLink>
  );
}
