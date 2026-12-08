/** Supabase's own messages are technical; say the common ones in plain words. */
export function friendlySignInError(problem: string): string {
  if (/rate limit/i.test(problem)) {
    return "Too many sign-in emails were sent in the last hour. Wait a while and try again, or use the newest link already in your inbox.";
  }
  if (/invalid.*email|email.*invalid/i.test(problem)) return "That email address does not look right. Check it and try again.";
  return problem;
}
