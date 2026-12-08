/**
 * Chart colours. The categorical slots and their order come from the validated reference palette
 * (dataviz skill): they pass colour-blindness and normal-vision separation checks in both modes.
 * Light-mode slots 2-5 sit under 3:1 contrast on white, so every chart also offers a table view
 * and labels its series in words. Dark mode uses the same hues stepped for the dark surface.
 * SVG attributes cannot read CSS variables, so the active set is chosen in code.
 */
import { useTheme } from "../lib/theme";
import type { SpendingGroup } from "../lib/types";

const LIGHT = {
  series: ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
  ink: "#0f241d",
  muted: "#4f6159",
  grid: "#e7e7e7",
  axis: "#c2c2c2",
  surface: "#ffffff",
  band: "#257de0",
  /** Money in (lime) and money out (forest): validated pair, and always also above/below the line. */
  moneyIn: "#65a30d",
  moneyOut: "#047857",
  /** Shares of spending, largest first: one green ramp, always listed in words beside the ring. */
  ramp: ["#163d32", "#1f6447", "#2f8a4a", "#65a30d", "#a3e635"],
  other: "#cfd8d3",
};
const DARK = {
  series: ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"],
  ink: "#e8f0ec",
  muted: "#a1b5ac",
  grid: "#23342d",
  axis: "#474747",
  surface: "#121d19",
  band: "#338ced",
  moneyIn: "#6fae22",
  moneyOut: "#00876a",
  ramp: ["#d9f99d", "#a3e635", "#6fae22", "#00876a", "#1f6447"],
  other: "#3a4a43",
};

export type ChartColors = typeof LIGHT;

export function useChartColors(): ChartColors {
  return useTheme() === "dark" ? DARK : LIGHT;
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
