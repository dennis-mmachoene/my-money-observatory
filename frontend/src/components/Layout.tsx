import {
  Activity,
  House,
  MessageCircleQuestion,
  PanelLeftClose,
  PanelLeftOpen,
  ReceiptText,
  Search,
  Telescope,
  TrendingUp,
  Upload,
  UserRound,
  Wallet,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink } from "react-router";
import { useAuth } from "../lib/useAuth";
import { ThemeSwitch } from "./ThemeSwitch";

const NAV = [
  { to: "/", label: "Home", icon: House },
  { to: "/spending", label: "Spending", icon: Wallet },
  { to: "/patterns", label: "Patterns", icon: Activity },
  { to: "/future", label: "Future", icon: TrendingUp },
  { to: "/transactions", label: "Transactions", icon: ReceiptText },
] as const;

function Brand({ folded = false, compact = false }: { folded?: boolean; compact?: boolean }) {
  return (
    <NavLink
      to="/"
      aria-label={folded ? "My Money Observatory, home" : undefined}
      className="flex min-w-0 items-center gap-2 font-display text-lg font-bold"
    >
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-forest text-brand">
        <Telescope aria-hidden size={20} />
      </span>
      <span className={folded ? "sr-only" : compact ? "sr-only sm:not-sr-only sm:truncate" : ""}>
        <span className="sm:hidden">Observatory</span>
        <span className="hidden sm:inline">My Money Observatory</span>
      </span>
    </NavLink>
  );
}

const RAIL_KEY = "mmo.rail";

function readFolded() {
  try {
    return window.localStorage.getItem(RAIL_KEY) === "folded";
  } catch {
    return false;
  }
}

export function Layout({ children }: { children: ReactNode }) {
  const { mode } = useAuth();
  const [folded, setFolded] = useState(readFolded);
  const toggle = () => {
    const next = !folded;
    setFolded(next);
    try {
      window.localStorage.setItem(RAIL_KEY, next ? "folded" : "open");
    } catch {
      // Not remembered, but still folds for this visit.
    }
  };
  return (
    <div className="min-h-dvh lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-card focus:p-3">
        Skip to content
      </a>

      {/* Wide screens: navigation rail on the left. It folds down to icons to give the page more room. */}
      <aside
        id="rail"
        aria-label="Menu"
        className={`hidden lg:sticky lg:top-0 lg:flex lg:h-dvh lg:shrink-0 lg:flex-col lg:gap-6 lg:overflow-y-auto lg:border-r lg:border-line lg:bg-card lg:py-5 ${
          folded ? "lg:w-20 lg:items-center lg:px-3" : "lg:w-64 lg:px-5"
        }`}
      >
        <div className={`flex gap-2 ${folded ? "flex-col items-center" : "items-center justify-between"}`}>
          <Brand folded={folded} />
          <button
            type="button"
            onClick={toggle}
            aria-expanded={!folded}
            aria-controls="rail"
            aria-label={folded ? "Open the menu" : "Fold the menu"}
            title={folded ? "Open the menu" : "Fold the menu"}
            className="grid size-10 shrink-0 place-items-center rounded-xl text-muted hover:bg-page hover:text-ink"
          >
            {folded ? <PanelLeftOpen aria-hidden size={20} /> : <PanelLeftClose aria-hidden size={20} />}
          </button>
        </div>
        <nav aria-label="Main" className="flex flex-col gap-1">
          {NAV.map((n) => (
            <RailLink key={n.to} {...n} folded={folded} />
          ))}
          <RailLink to="/ask" label="Ask" icon={MessageCircleQuestion} folded={folded} />
          <RailLink to="/search" label="Search" icon={Search} folded={folded} />
        </nav>
        <div className="mt-auto flex flex-col gap-1 border-t border-line pt-4">
          <RailLink to="/upload" label="Add statements" icon={Upload} folded={folded} />
          <RailLink to="/account" label="Your data" icon={UserRound} folded={folded} />
        </div>
        {folded ? <ThemeSwitch compact /> : <ThemeSwitch />}
        {!folded && <AskCard />}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Phones and tablets: top bar. */}
        <header className="sticky top-0 z-30 flex items-center justify-between gap-2 border-b border-line bg-page/95 px-4 py-2.5 backdrop-blur lg:hidden">
          {/* Narrow phones show icons only, so nothing is pushed off the screen; names stay for screen readers. */}
          <Brand compact />
          <div className="flex shrink-0 items-center gap-1">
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
                `inline-flex min-h-11 min-w-11 items-center justify-center gap-1.5 rounded-xl px-3 font-semibold ${isActive ? "bg-brand-soft text-brand-ink" : "hover:bg-brand-soft"}`
              }
            >
              <MessageCircleQuestion aria-hidden size={18} />
              <span className="sr-only sm:not-sr-only">Ask</span>
            </NavLink>
            <NavLink
              to="/upload"
              className="inline-flex min-h-11 min-w-11 items-center justify-center gap-1.5 rounded-xl bg-brand px-3 font-semibold text-on-brand"
            >
              <Upload aria-hidden size={18} />
              <span className="sr-only sm:not-sr-only">Add</span>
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

        <main id="main" className="mx-auto w-full max-w-6xl flex-1 px-4 pb-28 pt-5 sm:px-6 lg:px-8 lg:pb-10 lg:pt-8">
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
              `flex min-h-16 flex-col items-center justify-center gap-0.5 text-xs font-semibold ${isActive ? "text-brand-ink" : "text-muted"}`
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

function RailLink({ to, label, icon: Icon, folded = false }: { to: string; label: string; icon: typeof House; folded?: boolean }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      title={folded ? label : undefined}
      className={({ isActive }) =>
        `flex min-h-11 items-center gap-3 rounded-xl font-semibold ${folded ? "w-11 justify-center" : "px-3"} ${
          isActive ? "bg-brand text-on-brand" : "text-muted hover:bg-page hover:text-ink"
        }`
      }
    >
      <Icon aria-hidden size={20} className="shrink-0" />
      <span className={folded ? "sr-only" : ""}>{label}</span>
    </NavLink>
  );
}

/** A quiet way into the analyst, at the foot of the navigation rail. */
function AskCard() {
  return (
    <div className="rounded-2xl bg-forest p-4 text-on-forest">
      <p className="font-display font-semibold leading-snug">Ask about your money in plain words.</p>
      <p className="mt-1 text-sm text-on-forest-muted">Answers come from your own statements, checked figure by figure.</p>
      <NavLink to="/ask" className="mt-3 inline-flex min-h-11 items-center rounded-xl bg-brand px-4 text-sm font-semibold text-on-brand">
        Ask a question
      </NavLink>
    </div>
  );
}
