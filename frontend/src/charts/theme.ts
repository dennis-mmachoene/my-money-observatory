/**
 * Chart colours. The categorical slots and their order come from the validated reference palette
 * (dataviz skill): they pass colour-blindness and normal-vision separation checks in both modes.
 * Light-mode slots 2-5 sit under 3:1 contrast on white, so every chart also offers a table view
 * and labels its series in words. Dark mode uses the same hues stepped for the dark surface.
 * SVG attributes cannot read CSS variables, so the active set is chosen in code.
 */
import { useSyncExternalStore } from "react";
import type { SpendingGroup } from "../lib/types";

const LIGHT = {
  series: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
  ink: "#14213d",
  muted: "#4f5b73",
  grid: "#e7e7e7",
  axis: "#c2c2c2",
  surface: "#ffffff",
  band: "#257de0",
};
const DARK = {
  series: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"],
  ink: "#eef1f7",
  muted: "#a7b0c2",
  grid: "#2c3445",
  axis: "#474747",
  surface: "#171c27",
  band: "#338ced",
};

export type ChartColors = typeof LIGHT;

const query = "(prefers-color-scheme: dark)";
function subscribe(cb: () => void) {
  const mq = window.matchMedia?.(query);
  mq?.addEventListener("change", cb);
  return () => mq?.removeEventListener("change", cb);
}
const isDark = () => Boolean(window.matchMedia?.(query).matches);

export function useChartColors(): ChartColors {
  const dark = useSyncExternalStore(subscribe, isDark, () => false);
  return dark ? DARK : LIGHT;
}

/** Fixed identity per spending group: the colour follows the group, never its rank. */
export const GROUP_SLOT: Record<SpendingGroup, number> = {
  essential: 0,
  obligation: 1,
  discretionary: 2,
  unclear: 3,
  fees: 4,
};

export const GROUP_LABEL: Record<SpendingGroup, string> = {
  essential: "Essentials",
  obligation: "Family support and debt",
  discretionary: "Lifestyle",
  unclear: "Cash and payments to people",
  fees: "Bank fees",
};
