import { ArrowLeft, KeyRound, Mail, Telescope, Trash2, UserRoundX } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Button } from "../components/ui";
import { friendlySignInError } from "../lib/signInErrors";
import { useAuth } from "../lib/useAuth";

export default function SignIn() {
  const { sendMagicLink } = useAuth();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <div className="grid min-h-dvh bg-page lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-forest p-12 text-on-forest lg:flex">
        <Link to="/" className="flex items-center gap-2 font-display text-lg font-bold">
          <span className="grid size-9 place-items-center rounded-xl bg-brand text-on-brand">
            <Telescope aria-hidden size={20} />
          </span>
          My Money Observatory
        </Link>
        <div>
          <p className="max-w-md text-4xl font-bold leading-tight tracking-tight">See where your money really goes.</p>
          <ul className="mt-8 space-y-4 text-on-forest-muted">
            <li className="flex gap-3">
              <Trash2 aria-hidden size={20} className="shrink-0 text-brand" /> Statement files are read, then discarded.
            </li>
            <li className="flex gap-3">
              <UserRoundX aria-hidden size={20} className="shrink-0 text-brand" /> The AI never sees people's names.
            </li>
            <li className="flex gap-3">
              <KeyRound aria-hidden size={20} className="shrink-0 text-brand" /> Download or delete everything, any time.
            </li>
          </ul>
        </div>
        <p className="text-sm text-on-forest-muted">Educational analysis only. Not financial, investment or tax advice.</p>
      </aside>

      <main className="flex flex-col justify-center px-4 py-10 sm:px-10">
        <div className="mx-auto w-full max-w-md">
          <Link to="/" className="inline-flex min-h-11 items-center gap-1 font-semibold text-brand-ink">
            <ArrowLeft aria-hidden size={18} /> Back
          </Link>
          <span className="mt-6 grid size-12 place-items-center rounded-2xl bg-forest text-brand lg:hidden">
            <Telescope aria-hidden />
          </span>
          <h1 className="mt-4 text-3xl font-bold tracking-tight">Sign in or create an account</h1>
          <p className="mt-1 text-muted">Enter your email and we will send you a link. There is no password to remember.</p>

          <div className="mt-8 rounded-3xl border border-line bg-card p-6 sm:p-8">
            {sent ? (
              <div role="status">
                <span className="grid size-11 place-items-center rounded-xl bg-brand-soft text-brand-ink">
                  <Mail aria-hidden size={22} />
                </span>
                <h2 className="mt-4 text-xl font-semibold">Check your email</h2>
                <p className="mt-1 text-muted">We sent a sign-in link to {email}. Open it on this device to continue.</p>
                <Button variant="quiet" className="mt-4" onClick={() => setSent(false)}>
                  Use a different email
                </Button>
              </div>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setBusy(true);
                  setError(null);
                  const problem = await sendMagicLink(email.trim());
                  setBusy(false);
                  if (problem) setError(friendlySignInError(problem));
                  else setSent(true);
                }}
              >
                <label className="block">
                  <span className="font-semibold">Email address</span>
                  <input
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="mt-1 min-h-12 w-full rounded-xl border border-line bg-card px-3"
                  />
                </label>
                <Button type="submit" className="mt-4 min-h-12 w-full" disabled={busy}>
                  <Mail aria-hidden size={18} /> {busy ? "Sending…" : "Email me a sign-in link"}
                </Button>
                {error && (
                  <p role="alert" className="mt-3 text-concern">
                    {error}
                  </p>
                )}
                <p className="mt-4 text-sm text-muted">The link works once and expires after a short time.</p>
              </form>
            )}
          </div>
          <p className="mt-6 text-sm text-muted lg:hidden">Educational analysis only. Not financial, investment or tax advice.</p>
        </div>
      </main>
    </div>
  );
}
