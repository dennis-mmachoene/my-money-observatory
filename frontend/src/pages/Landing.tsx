/**
 * The public front page, for people who are not signed in. It says what the app does, shows it,
 * explains how data is handled, and offers one clear way in. No invented numbers or testimonials:
 * the preview is labelled as sample data, and every privacy claim matches docs/SECURITY.md.
 */
import {
  ArrowRight,
  BrainCircuit,
  FileUp,
  KeyRound,
  LineChart,
  Lock,
  MessageCircleQuestion,
  Search,
  ShieldCheck,
  Sparkles,
  Telescope,
  Trash2,
  UserRoundX,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { useAuth } from "../lib/useAuth";

export default function Landing() {
  const { mode } = useAuth();
  const start = mode === "supabase" ? "/sign-in" : "/";
  return (
    <div className="min-h-dvh bg-page">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-card focus:p-3">
        Skip to content
      </a>
      <Header start={start} />
      <main id="main">
        <Hero start={start} />
        <Features />
        <HowItWorks />
        <Privacy />
        <FinalCall start={start} />
      </main>
      <Footer start={start} />
    </div>
  );
}

function Logo({ light = false, compact = false }: { light?: boolean; compact?: boolean }) {
  return (
    <span className="flex min-w-0 items-center gap-2 whitespace-nowrap font-display text-base font-bold sm:text-lg">
      <span className={`grid size-9 place-items-center rounded-xl ${light ? "bg-brand text-on-brand" : "bg-forest text-brand"}`}>
        <Telescope aria-hidden size={20} />
      </span>
      {/* Below 380 px only the icon shows in the header, so "Get started" never falls off the screen. */}
      <span className={compact ? "hidden min-[380px]:inline" : ""}>My Money Observatory</span>
    </span>
  );
}

function Header({ start }: { start: string }) {
  return (
    <header className="sticky top-0 z-30 border-b border-white/10 bg-forest text-on-forest">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
        <Link to="/" aria-label="My Money Observatory, home" className="min-w-0">
          <Logo light compact />
        </Link>
        <nav aria-label="Page sections" className="hidden items-center gap-6 text-sm font-semibold text-on-forest-muted md:flex">
          <a href="#features" className="hover:text-on-forest">
            What it does
          </a>
          <a href="#how" className="hover:text-on-forest">
            How it works
          </a>
          <a href="#privacy" className="hover:text-on-forest">
            Privacy
          </a>
        </nav>
        <div className="flex shrink-0 items-center gap-2">
          <Link to={start} className="hidden min-h-11 items-center rounded-xl px-3 font-semibold hover:bg-white/10 sm:inline-flex">
            Sign in
          </Link>
          <Link to={start} className="inline-flex min-h-11 items-center whitespace-nowrap rounded-xl bg-brand px-3 font-semibold text-on-brand sm:px-4">
            Get started
          </Link>
        </div>
      </div>
    </header>
  );
}

function Hero({ start }: { start: string }) {
  return (
    <section aria-labelledby="hero-h" className="bg-forest text-on-forest">
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 pb-16 pt-12 sm:px-6 lg:grid-cols-[1.05fr_1fr] lg:pb-24 lg:pt-20">
        <div>
          <h1 id="hero-h" className="text-4xl font-bold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl">
            See where your money really goes.
          </h1>
          <p className="mt-5 max-w-xl text-lg text-on-forest-muted">
            Add your Capitec statements and get clear charts, answers in plain words, and categories that learn from you. Every figure is
            worked out from your own transactions and checked.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to={start} className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-brand px-5 text-lg font-semibold text-on-brand">
              Get started <ArrowRight aria-hidden size={20} />
            </Link>
            <a href="#how" className="inline-flex min-h-12 items-center rounded-xl border border-white/25 px-5 font-semibold hover:bg-white/10">
              See how it works
            </a>
          </div>
          <ul className="mt-10 grid gap-3 text-sm sm:grid-cols-3">
            <Trust icon={<Trash2 aria-hidden size={18} />}>Statement files are read, then discarded</Trust>
            <Trust icon={<UserRoundX aria-hidden size={18} />}>The AI never sees people's names</Trust>
            <Trust icon={<KeyRound aria-hidden size={18} />}>Download or delete everything, any time</Trust>
          </ul>
        </div>
        <Preview />
      </div>
    </section>
  );
}

function Trust({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2 text-on-forest-muted">
      <span className="mt-0.5 text-brand">{icon}</span>
      <span>{children}</span>
    </li>
  );
}

/** A picture of the app built from its own styles, filled with clearly labelled sample figures. */
function Preview() {
  const bars = [
    [70, 58],
    [72, 61],
    [70, 66],
    [74, 55],
    [71, 80],
    [76, 60],
    [72, 63],
    [78, 57],
  ];
  return (
    <figure aria-label="Example of the dashboard, with sample data" className="relative">
      <div className="rounded-3xl bg-page p-4 text-ink shadow-2xl ring-1 ring-black/5 sm:p-5">
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-2xl bg-forest p-4 text-on-forest">
            <p className="text-xs text-on-forest-muted">Balance</p>
            <p className="tabular mt-3 font-display text-2xl font-bold">R24 580</p>
            <p className="text-xs text-on-forest-muted">From your newest statement</p>
          </div>
          <div className="rounded-2xl border border-line bg-card p-4">
            <p className="text-xs text-muted">Left over this month</p>
            <p className="tabular mt-3 font-display text-2xl font-bold">R3 920</p>
            <p className="mt-1 inline-flex rounded-full bg-brand px-2 py-0.5 whitespace-nowrap text-xs font-semibold text-on-brand">Up 12%</p>
          </div>
        </div>
        <div className="mt-3 rounded-2xl border border-line bg-card p-4">
          <p className="text-sm font-semibold">Cashflow</p>
          <div aria-hidden className="mt-3 flex h-32 items-center justify-between gap-3 px-1">
            {bars.map(([inn, out], i) => (
              <div key={i} className="flex h-full w-full max-w-5 flex-col justify-center">
                <div className="flex h-1/2 items-end">
                  <div className="mb-px w-full rounded-t bg-[#65a30d]" style={{ height: `${inn}%` }} />
                </div>
                <div className="h-px bg-line" />
                <div className="flex h-1/2 items-start">
                  <div className="mt-px w-full rounded-b bg-[#047857]" style={{ height: `${out}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>
        <div className="mt-3 space-y-2 rounded-2xl border border-line bg-card p-4 text-sm">
          <p className="ml-auto w-fit rounded-2xl rounded-br-md bg-brand-soft px-3 py-2">Why was March so expensive?</p>
          <p className="flex gap-2">
            <span className="grid size-6 shrink-0 place-items-center rounded-lg bg-forest text-brand">
              <Telescope aria-hidden size={13} />
            </span>
            <span>Takeaways rose to R1 840, against an average of R960 in the three months before.</span>
          </p>
        </div>
      </div>
      <figcaption className="mt-3 text-center text-xs text-on-forest-muted">Example with sample data</figcaption>
    </figure>
  );
}

const FEATURES = [
  {
    icon: FileUp,
    title: "Any Capitec statement",
    text: "CSV or PDF, in any order. Overlapping statements are merged, so nothing is counted twice.",
  },
  {
    icon: LineChart,
    title: "Charts that answer a question",
    text: "Each chart says in words what it shows, and every one can be read as a table instead.",
  },
  {
    icon: BrainCircuit,
    title: "Categories that learn from you",
    text: "Correct a payment once and the app offers to do the same for every payment like it. It also retrains itself as you add statements.",
  },
  {
    icon: MessageCircleQuestion,
    title: "Ask in plain words",
    text: "“How am I doing this month?” Answers come from your own data, and amounts that cannot be checked are clearly marked.",
  },
  {
    icon: Search,
    title: "Search your money",
    text: "Type a shop, a person or a category and see how much went out, how often and when.",
  },
  {
    icon: Sparkles,
    title: "What's new, at a glance",
    text: "Spending this month against your usual, payments due soon, and anything that stands out.",
  },
];

function Features() {
  return (
    <section id="features" aria-labelledby="features-h" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24">
      <h2 id="features-h" className="max-w-2xl text-3xl font-bold tracking-tight sm:text-4xl">
        Everything you need to understand your money, and nothing you do not.
      </h2>
      <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, text }) => (
          <li key={title} className="rounded-2xl border border-line bg-card p-6">
            <span className="grid size-11 place-items-center rounded-xl bg-brand-soft text-brand-ink">
              <Icon aria-hidden size={22} />
            </span>
            <h3 className="mt-4 text-lg font-semibold">{title}</h3>
            <p className="mt-1 text-muted">{text}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

const STEPS = [
  { title: "Add a statement", text: "Download a statement from the Capitec app and drop it in. The file is read, then thrown away." },
  { title: "See the picture", text: "Where it went, what changed, what repeats, and what next month may look like." },
  { title: "Ask and adjust", text: "Ask questions, fix a category in one tap, and set goals the analyst keeps in mind." },
];

function HowItWorks() {
  return (
    <section id="how" aria-labelledby="how-h" className="border-y border-line bg-card">
      <div className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24">
        <h2 id="how-h" className="text-3xl font-bold tracking-tight sm:text-4xl">
          How it works
        </h2>
        <ol className="mt-10 grid gap-8 md:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.title} className="flex gap-4">
              <span className="grid size-10 shrink-0 place-items-center rounded-full bg-forest font-display font-bold text-brand">{i + 1}</span>
              <div>
                <h3 className="text-lg font-semibold">{s.title}</h3>
                <p className="mt-1 text-muted">{s.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

const PROMISES = [
  { icon: Trash2, title: "Files are not kept", text: "Your statement is read on the server, then discarded. Only the transactions are stored, never your full account number." },
  { icon: UserRoundX, title: "Names stay private", text: "When you ask a question, people you pay appear to the AI as “Person 1”, “Person 2”. It never sees their names." },
  { icon: Lock, title: "Only you can see your data", text: "Every request is checked against your sign-in, and the database refuses access to anyone but the app itself." },
  { icon: ShieldCheck, title: "Encrypted on the way", text: "Connections to the app and to the database are encrypted." },
  { icon: KeyRound, title: "Yours to take or delete", text: "Download everything kept about you, or delete it all, from the Your data screen." },
];

function Privacy() {
  return (
    <section id="privacy" aria-labelledby="privacy-h" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:py-24">
      <div className="grid gap-10 lg:grid-cols-[1fr_1.4fr]">
        <div>
          <h2 id="privacy-h" className="text-3xl font-bold tracking-tight sm:text-4xl">
            Built to be trusted with your statements.
          </h2>
          <p className="mt-4 text-muted">
            Bank statements are personal. Here is exactly what happens to yours. This is educational analysis of your own data, not
            financial, investment or tax advice.
          </p>
        </div>
        <ul className="grid gap-4 sm:grid-cols-2">
          {PROMISES.map(({ icon: Icon, title, text }, i) => (
            <li key={title} className={`flex gap-3 rounded-2xl border border-line bg-card p-5 ${i === PROMISES.length - 1 ? "sm:col-span-2" : ""}`}>
              <Icon aria-hidden size={22} className="mt-0.5 shrink-0 text-brand-ink" />
              <div>
                <h3 className="font-semibold">{title}</h3>
                <p className="mt-1 text-sm text-muted">{text}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

function FinalCall({ start }: { start: string }) {
  return (
    <section aria-labelledby="final-h" className="mx-auto max-w-6xl px-4 pb-16 sm:px-6 lg:pb-24">
      <div className="flex flex-col items-start justify-between gap-6 rounded-3xl bg-forest p-8 text-on-forest sm:p-12 lg:flex-row lg:items-center">
        <div>
          <h2 id="final-h" className="text-3xl font-bold tracking-tight">
            Start with one statement.
          </h2>
          <p className="mt-2 max-w-xl text-on-forest-muted">It takes a minute. Sign in with your email: there is no password to remember.</p>
        </div>
        <Link to={start} className="inline-flex min-h-12 shrink-0 items-center gap-2 rounded-xl bg-brand px-5 text-lg font-semibold text-on-brand">
          Get started <ArrowRight aria-hidden size={20} />
        </Link>
      </div>
    </section>
  );
}

function Footer({ start }: { start: string }) {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-8 text-sm text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <Logo />
        <p>Capitec statements for now. Educational analysis only, not financial advice.</p>
        <Link to={start} className="font-semibold text-brand-ink">
          Sign in
        </Link>
      </div>
    </footer>
  );
}
