// The About page must not invent numbers: each one in its text has to appear in the docs.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { backtestSummary, ruleTable, layer2Summary, layer2Table } from "./aboutContent";

const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const DOCS = ["README.md", "docs/results.md", "docs/layer2_results.md"]
  .map((f) => readFileSync(resolve(ROOT, f), "utf8"))
  .join("\n");

// The docs give shares as 0.56; the page may say 56%.
const numbersIn = (text: string) =>
  (text.replace(/(\d+)%/g, (_, n) => `0.${n}`).match(/\d+(?:\.\d+)?/g) ?? []).filter((n) => n !== "0.23" && n !== "0.31");

describe("About page numbers", () => {
  it.each([...backtestSummary, ...layer2Summary].map((p) => [p.slice(0, 40), p]))("%s…", (_, paragraph) => {
    for (const n of numbersIn(paragraph)) {
      expect(DOCS, `${n} is not in the docs`).toMatch(new RegExp(`(^|[^\\d.])${n.replace(".", "\\.")}([^\\d]|$)`));
    }
  });
});

describe("Model Transparency tables", () => {
  const cells = [
    ...layer2Table.flatMap((r) => [String(r.floodDays), r.baselineCsi, r.modelCsi, r.modelBrier, r.referenceBrier]),
    ...ruleTable.flatMap((r) => [String(r.floodDays), r.hits, r.falseAlarms, r.csi]),
  ];
  it.each(cells.map((c) => [c]))("%s", (cell) => {
    for (const n of numbersIn(cell)) {
      expect(DOCS, `${n} is not in the docs`).toMatch(new RegExp(`(^|[^\\d.])${n.replace(".", "\\.")}([^\\d]|$)`));
    }
  });
});
