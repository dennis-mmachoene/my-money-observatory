import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RichText } from "./RichText";

describe("RichText", () => {
  it("turns Claude's headings and lists into real headings and lists, even without blank lines", () => {
    const text = "Overall, fine.\n\n**December so far:**\n- Spent R5 638.82\n- Income R160.00\n\n1. First\n2. Second";
    render(<RichText text={text} />);
    expect(screen.getByText("December so far")).toBeInTheDocument();
    const [bullets, numbers] = screen.getAllByRole("list");
    expect(within(bullets!).getAllByRole("listitem").map((li) => li.textContent?.replace(/\u00a0/g, " "))).toEqual([
      "Spent R5 638.82",
      "Income R160.00",
    ]);
    expect(numbers!.tagName).toBe("OL");
    expect(screen.queryByText(/\*\*/)).not.toBeInTheDocument();
  });

  it("never renders HTML from an answer", () => {
    const { container } = render(<RichText text={'<img src=x onerror="alert(1)"> and **bold**'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x");
    expect(container.querySelector("strong")?.textContent).toBe("bold");
  });
});
