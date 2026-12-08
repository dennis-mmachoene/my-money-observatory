/**
 * The analyst's answers, formatted. Handles the small set of Markdown that Claude writes: headings
 * (# or a line that is only bold), bullet and numbered lists, paragraphs, and **bold**.
 * Everything is rendered as text: nothing from an answer ever becomes HTML.
 */
import type { ReactNode } from "react";

type Block =
  | { kind: "heading"; text: string }
  | { kind: "para"; lines: string[] }
  | { kind: "list"; ordered: boolean; items: string[] };

const BULLET = /^\s*(?:[-*•])\s+(.*)$/;
const NUMBER = /^\s*\d+[.)]\s+(.*)$/;
const HASH = /^\s*#{1,6}\s+(.*)$/;
const BOLD_LINE = /^\s*\*\*([^*]+)\*\*\s*:?\s*$/;

function parse(text: string): Block[] {
  const blocks: Block[] = [];
  const push = (b: Block) => blocks.push(b);
  for (const raw of text.replace(/\r/g, "").split("\n")) {
    const line = raw.trimEnd();
    const last = blocks[blocks.length - 1];
    if (!line.trim()) {
      if (last && last.kind !== "heading") push({ kind: "para", lines: [] }); // a blank line ends the block
      continue;
    }
    const heading = HASH.exec(line) ?? BOLD_LINE.exec(line);
    if (heading) {
      push({ kind: "heading", text: heading[1]!.replace(/\*\*/g, "").replace(/:\s*$/, "") });
      continue;
    }
    const bullet = BULLET.exec(line);
    const number = bullet ? null : NUMBER.exec(line);
    if (bullet || number) {
      const ordered = Boolean(number);
      const item = (bullet ?? number)![1]!;
      if (last?.kind === "list" && last.ordered === ordered) last.items.push(item);
      else push({ kind: "list", ordered, items: [item] });
      continue;
    }
    if (last?.kind === "para") last.lines.push(line.trim());
    else push({ kind: "para", lines: [line.trim()] });
  }
  return blocks.filter((b) => (b.kind === "para" ? b.lines.length > 0 : true));
}

/** Keep "R12 000.00" on one line. */
const keepAmountsTogether = (text: string) =>
  text.replace(/R\s?\d{1,3}(?: \d{3})+(?:\.\d{2})?/g, (m) => m.replace(/ /g, "\u00a0"));

function inline(raw: string): ReactNode[] {
  return keepAmountsTogether(raw)
    .split(/(\*\*[^*]+\*\*)/g)
    .map((part, i) => (part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong> : part));
}

export function RichText({ text }: { text: string }) {
  return (
    <div className="space-y-3 leading-relaxed">
      {parse(text).map((b, i) => {
        if (b.kind === "heading") {
          return (
            <p key={i} className="pt-1 font-display font-semibold text-ink">
              {inline(b.text)}
            </p>
          );
        }
        if (b.kind === "list") {
          const items = b.items.map((item, j) => (
            <li key={j} className="pl-1">
              {inline(item)}
            </li>
          ));
          return b.ordered ? (
            <ol key={i} className="list-decimal space-y-1.5 pl-5 marker:text-muted">
              {items}
            </ol>
          ) : (
            <ul key={i} className="list-disc space-y-1.5 pl-5 marker:text-brand-ink">
              {items}
            </ul>
          );
        }
        return (
          <p key={i}>
            {b.lines.map((l, j) => (
              <span key={j}>
                {j > 0 && <br />}
                {inline(l)}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
