/**
 * Sign-in with Supabase (email magic link). If the Supabase settings are not provided,
 * the app runs in local mode: no sign-in, and the API treats you as its dev user.
 * Only the publishable key is used; it is safe in the browser.
 */
import type { Session, SupabaseClient } from "@supabase/supabase-js";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { supabase } from "./supabase";
import { AuthContext, type AuthState } from "./useAuth";

export function AuthProvider({ children, client = supabase }: { children: ReactNode; client?: SupabaseClient | null }) {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(Boolean(client));

  useEffect(() => {
    if (!client) return;
    client.auth.getSession().then(({ data }) => {
      setSession(data.session);
      setLoading(false);
    });
    const { data } = client.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, [client]);

  const value = useMemo<AuthState>(
    () => ({
      mode: client ? "supabase" : "local",
      session,
      loading,
      email: session?.user.email ?? null,
      async sendMagicLink(email: string) {
        if (!client) return "Sign-in is not set up.";
        const { error } = await client.auth.signInWithOtp({
          email,
          options: { emailRedirectTo: window.location.origin },
        });
        return error ? error.message : null;
      },
      async signOut() {
        await client?.auth.signOut();
      },
    }),
    [client, session, loading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
