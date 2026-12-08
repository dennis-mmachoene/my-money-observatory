import { Monitor, Moon, Sun } from "lucide-react";
import { setThemeChoice, useThemeChoice, type ThemeChoice } from "../lib/theme";

const OPTIONS: { value: ThemeChoice; label: string; icon: typeof Sun }[] = [
  { value: "system", label: "Device", icon: Monitor },
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

/** Three-way choice: follow the device, always light, or always dark. */
export function ThemeSwitch({ compact = false }: { compact?: boolean }) {
  const choice = useThemeChoice();
  if (compact) {
    // Folded rail: one button that moves to the next option.
    const i = Math.max(0, OPTIONS.findIndex((o) => o.value === choice));
    const { icon: Icon, label } = OPTIONS[i]!;
    const next = OPTIONS[(i + 1) % OPTIONS.length]!;
    return (
      <button
        type="button"
        onClick={() => setThemeChoice(next.value)}
        title={`Look: ${label}. Switch to ${next.label.toLowerCase()}`}
        aria-label={`Look: ${label}. Switch to ${next.label.toLowerCase()}`}
        className="grid size-11 place-items-center rounded-xl text-muted hover:bg-page hover:text-ink"
      >
        <Icon aria-hidden size={20} />
      </button>
    );
  }
  return (
    <div role="group" aria-label="Look" className="grid grid-cols-3 gap-1 rounded-xl bg-page p-1">
      {OPTIONS.map(({ value, label, icon: Icon }) => {
        const on = value === choice;
        return (
          <button
            key={value}
            type="button"
            aria-pressed={on}
            onClick={() => setThemeChoice(value)}
            className={`flex min-h-10 items-center justify-center gap-1 rounded-lg px-1 text-[13px] font-semibold ${
              on ? "bg-card text-ink shadow-sm ring-1 ring-line" : "text-muted hover:text-ink"
            }`}
          >
            <Icon aria-hidden size={15} className="shrink-0" />
            {label}
          </button>
        );
      })}
    </div>
  );
}
