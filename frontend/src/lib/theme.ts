/**
 * Light or dark look. "system" follows the device; "light" and "dark" are the person's own choice,
 * remembered in this browser only. The page reads `data-theme` on <html>, which is always set to the
 * look in use, so CSS and charts never disagree.
 */
import { useSyncExternalStore } from "react";

export type ThemeChoice = "system" | "light" | "dark";
export type Theme = "light" | "dark";

const KEY = "mmo.theme";
const DEVICE_DARK = "(prefers-color-scheme: dark)";
const listeners = new Set<() => void>();

function readChoice(): ThemeChoice {
  try {
    const saved = window.localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark" || saved === "system") return saved;
  } catch {
    // Storage can be blocked (private windows, strict settings). Fall back to the device.
  }
  return "system";
}

let choice: ThemeChoice = typeof window === "undefined" ? "system" : readChoice();

function deviceTheme(): Theme {
  return typeof window !== "undefined" && window.matchMedia?.(DEVICE_DARK).matches ? "dark" : "light";
}

function resolve(): Theme {
  return choice === "system" ? deviceTheme() : choice;
}

let current: Theme = resolve();

function apply() {
  current = resolve();
  if (typeof document !== "undefined") {
    document.documentElement.dataset.theme = current;
    document.documentElement.style.colorScheme = current;
  }
  listeners.forEach((l) => l());
}

/** Run once at start-up, before the first render, so the page never flashes the wrong look. */
export function startTheme() {
  apply();
  window.matchMedia?.(DEVICE_DARK).addEventListener?.("change", () => {
    if (choice === "system") apply();
  });
}

export function setThemeChoice(next: ThemeChoice) {
  choice = next;
  try {
    if (next === "system") window.localStorage.removeItem(KEY);
    else window.localStorage.setItem(KEY, next);
  } catch {
    // Not saved, but still applied for this visit.
  }
  apply();
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

/** The look in use right now: "light" or "dark". */
export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, () => current, () => "light");
}

/** What the person picked: "system", "light" or "dark". */
export function useThemeChoice(): ThemeChoice {
  return useSyncExternalStore(subscribe, () => choice, () => "system");
}
