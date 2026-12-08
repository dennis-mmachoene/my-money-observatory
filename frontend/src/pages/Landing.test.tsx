import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import App from "../App";
import { mockApi, renderApp } from "../test/utils";
import { friendlySignInError } from "../lib/signInErrors";
import SignIn from "./SignIn";

describe("Landing", () => {
  it("can be previewed in local mode at /welcome", async () => {
    mockApi();
    renderApp(<App />, "/welcome");
    expect(await screen.findByRole("heading", { level: 1, name: "See where your money really goes." })).toBeInTheDocument();
    // One main action, repeated, all pointing the same way. In local mode there is no sign-in, so it opens the app.
    for (const link of screen.getAllByRole("link", { name: /Get started/ })) expect(link).toHaveAttribute("href", "/");
    expect(screen.getByText("Example with sample data")).toBeInTheDocument();
    const privacy = screen.getByRole("region", { name: "Built to be trusted with your statements." });
    expect(within(privacy).getByRole("heading", { name: "Names stay private" })).toBeInTheDocument();
    // No dashboard menu on the front page.
    expect(screen.queryByRole("navigation", { name: "Main" })).not.toBeInTheDocument();
  });
});

describe("SignIn", () => {
  it("asks for an email and explains there is no password", () => {
    renderApp(<SignIn />, "/sign-in");
    expect(screen.getByRole("heading", { level: 1, name: "Sign in or create an account" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Email address" })).toBeRequired();
    expect(screen.getByRole("button", { name: /Email me a sign-in link/ })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back" })).toHaveAttribute("href", "/");
  });
});

describe("Menu", () => {
  it("folds to icons, keeps every link named, and remembers the choice", async () => {
    mockApi();
    const user = userEvent.setup();
    renderApp(<App />, "/");
    const rail = await screen.findByRole("complementary", { name: "Menu" });
    await user.click(within(rail).getByRole("button", { name: "Fold the menu" }));
    expect(within(rail).getByRole("button", { name: "Open the menu" })).toHaveAttribute("aria-expanded", "false");
    expect(within(rail).getByRole("link", { name: "Spending" })).toBeInTheDocument();
    expect(window.localStorage.getItem("mmo.rail")).toBe("folded");
    await user.click(within(rail).getByRole("button", { name: "Open the menu" }));
    expect(window.localStorage.getItem("mmo.rail")).toBe("open");
  });

  it("switches between device, light and dark", async () => {
    mockApi();
    const user = userEvent.setup();
    renderApp(<App />, "/");
    const look = within(await screen.findByRole("complementary", { name: "Menu" })).getByRole("group", { name: "Look" });
    await user.click(within(look).getByRole("button", { name: "Dark" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(within(look).getByRole("button", { name: "Dark" })).toHaveAttribute("aria-pressed", "true");
    await user.click(within(look).getByRole("button", { name: "Device" }));
  });
});

describe("Sign-in errors", () => {
  it("explains the email limit in plain words", () => {
    expect(friendlySignInError("email rate limit exceeded")).toMatch(/^Too many sign-in emails/);
    expect(friendlySignInError("Something else")).toBe("Something else");
  });
});
