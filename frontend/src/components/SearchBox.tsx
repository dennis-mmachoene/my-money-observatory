import { Search as SearchIcon } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router";
import { looksLikeQuestion, MAX_QUERY } from "../lib/search";

/** The search box used on Home and on this page. Questions go to the analyst; anything else is searched. */
export function SearchBox({ initial = "", autoFocus = false }: { initial?: string; autoFocus?: boolean }) {
  const [text, setText] = useState(initial);
  const navigate = useNavigate();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const q = text.trim();
    if (q.length < 2) return;
    navigate(looksLikeQuestion(q) ? `/ask?q=${encodeURIComponent(q)}` : `/search?q=${encodeURIComponent(q)}`);
  };
  return (
    <form role="search" onSubmit={submit} className="flex gap-2">
      <label className="relative flex-1">
        <span className="sr-only">Search your money or ask a question</span>
        <SearchIcon aria-hidden className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={18} />
        <input
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={MAX_QUERY}
          autoFocus={autoFocus}
          placeholder="A shop, a person, or a question"
          className="min-h-12 w-full rounded-xl border border-line bg-card pl-10 pr-3"
        />
      </label>
      <button type="submit" className="min-h-12 rounded-xl bg-brand px-4 font-semibold text-on-brand">
        Search
      </button>
    </form>
  );
}
