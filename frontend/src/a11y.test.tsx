/**
 * An automated accessibility scan (axe) of every screen, in the test suite so CI runs it on every
 * change. Two rules are off because jsdom has no CSS:
 * - color-contrast: jsdom cannot measure colour. The colour tokens in index.css were checked against
 *   WCAG AA separately (see docs/FRONTEND.md).
 * - landmark-unique: the phone menu and the wide-screen menu are both named "Main", and a browser only
 *   ever shows one of them; without CSS both exist at once.
 */
import { screen } from "@testing-library/react";
import axe from "axe-core";
import { describe, expect, it } from "vitest";
import App from "./App";
import { mockApi, renderApp } from "./test/utils";

const SCREENS: [string, RegExp][] = [
  ["/", /Your money at a glance/],
  ["/spending", /Spending and income/],
  ["/patterns", /./],
  ["/future", /Looking ahead/],
  ["/transactions", /Transactions/],
  ["/ask", /Ask about your money/],
  ["/search", /Search your money/],
  ["/upload", /Add statements/],
  ["/account", /Your data/],
  ["/welcome", /See where your money really goes/],
];

describe("Accessibility", () => {
  it.each(SCREENS)("%s has no axe violations", async (route, heading) => {
    mockApi();
    const { container } = renderApp(<App />, route);
    await screen.findAllByRole("heading", { level: 1, name: heading });
    const result = await axe.run(container, {
      rules: { "color-contrast": { enabled: false }, "landmark-unique": { enabled: false } },
    });
    const problems = result.violations.map((v) => `${v.id}: ${v.nodes.length} element(s), ${v.help}`);
    expect(problems).toEqual([]);
  });
});
