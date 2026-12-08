import { describe, expect, it } from "vitest";
import { setThemeChoice, startTheme } from "./theme";

describe("theme", () => {
  it("follows the device until a choice is made, then remembers it", () => {
    startTheme();
    // jsdom has no dark device setting, so "system" means light.
    expect(document.documentElement.dataset.theme).toBe("light");
    setThemeChoice("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(window.localStorage.getItem("mmo.theme")).toBe("dark");
    setThemeChoice("system");
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(window.localStorage.getItem("mmo.theme")).toBeNull();
  });
});
