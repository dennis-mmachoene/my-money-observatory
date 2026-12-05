import { Mail, Telescope } from "lucide-react";
import { useState } from "react";
import { Button, Card } from "../components/ui";
import { useAuth } from "../lib/useAuth";

export default function SignIn() {
  const { sendMagicLink } = useAuth();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center px-4 py-10">
      <span className="grid size-12 place-items-center rounded-2xl bg-brand text-on-brand">
        <Telescope aria-hidden />
      </span>
      <h1 className="mt-4 text-3xl font-bold">My Money Observatory</h1>
      <p className="mt-1 text-muted">Your money, explained plainly.</p>
      <Card className="mt-6">
        {sent ? (
          <div role="status">
            <h2 className="text-lg font-semibold">Check your email</h2>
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
              if (problem) setError(problem);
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
                className="mt-1 min-h-11 w-full rounded-xl border border-line bg-card px-3"
              />
            </label>
            <Button type="submit" className="mt-4 w-full" disabled={busy}>
              <Mail aria-hidden size={18} /> {busy ? "Sending…" : "Email me a sign-in link"}
            </Button>
            {error && (
              <p role="alert" className="mt-3 text-concern">
                {error}
              </p>
            )}
            <p className="mt-4 text-sm text-muted">No password to remember. The link works once and expires after a short time.</p>
          </form>
        )}
      </Card>
      <p className="mt-6 text-sm text-muted">Educational analysis only. Not financial, investment or tax advice.</p>
    </main>
  );
}
