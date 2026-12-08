/** Search helpers shared by the search box and the search page. */
export const MAX_QUERY = 100;
const QUESTION = /\?\s*$|^(how|what|why|when|where|which|who|am|do|did|does|is|are|can|could|should|will|would|have|has)\b/i;

/** Mirrors the server's check, so a question can go straight to the analyst. */
export function looksLikeQuestion(text: string): boolean {
  return QUESTION.test(text.trim()) && text.trim().split(/\s+/).length >= 3;
}
