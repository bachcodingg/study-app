import { render } from "@testing-library/react";
import katex from "katex";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";
import { Rich } from "./Rich";

test("paragraphs, parts on their own line, maths and emphasis", () => {
  const { container } = render(
    <Rich text={"Packets weigh 500 g\non average.\n(a) Below $494$?\n(b) Above?\n\n*Table:* $\\Phi(1.5) = 0.9332$"} />,
  );
  const paragraphs = container.querySelectorAll("p");
  expect(paragraphs).toHaveLength(2);
  const lines = paragraphs[0].querySelectorAll(":scope > span");
  expect([...lines].map((l) => l.textContent?.slice(0, 12))).toEqual(["Packets weig", "(a) Below 49", "(b) Above?"]);
  expect(paragraphs[1].querySelector("em")?.textContent).toBe("Table:");
  expect(container.querySelectorAll(".katex")).toHaveLength(2);
});

test("text is text, never HTML", () => {
  const { container } = render(<Rich text={"<img src=x onerror=alert(1)> and $<b>$"} />);
  expect(container.querySelector("img")).toBeNull();
  expect(container.querySelector("b")).toBeNull();
});

test("every formula in the question bank renders", () => {
  const dir = join(__dirname, "..", "..", "questions");
  const failures: string[] = [];
  let formulas = 0;
  for (const file of readdirSync(dir).filter((f) => f.endsWith(".yaml"))) {
    const text = readFileSync(join(dir, file), "utf-8");
    for (const match of text.matchAll(/\$\$([^$]+)\$\$|\$([^$\n]+)\$/g)) {
      const tex = match[1] ?? match[2];
      formulas += 1;
      try {
        katex.renderToString(tex, { throwOnError: true });
      } catch (e) {
        failures.push(`${file}: ${tex}: ${(e as Error).message}`);
      }
    }
  }
  expect(failures).toEqual([]);
  expect(formulas).toBeGreaterThan(100);
});
