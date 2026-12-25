// Marking the words that the AI used, inside a sentence.

import { expect, test } from "vitest";
import { evidenceIn, highlight } from "../src/call/evidence.ts";
import { makeCall, makeDraft, makeSummary } from "./fakes.ts";

const quote = (words: string, field = "topic") => ({ field, line: 1, quote: words });
/** Marked words in [brackets], and the ones you point at in [[two]]. */
const show = (...parts: Parameters<typeof highlight>) =>
  highlight(...parts)
    .map(({ text, mark, strong }) => (strong ? `[[${text}]]` : mark ? `[${text}]` : text))
    .join("");

test("marks the words, whatever their capitals", () => {
  expect(show("Haan. Shaam ko, isi number pe.", [quote("shaam ko")], null)).toBe(
    "Haan. [Shaam ko], isi number pe.",
  );
  expect(show("Haan.", [], null)).toBe("Haan.");
});

test("marks the whole sentence when the words can't be found letter by letter", () => {
  expect(show("Haan, kal subah", [quote("haan kal")], null)).toBe("[Haan, kal subah]");
});

test("words used for two fields are written only once", () => {
  const both = [quote("ten days late", "a"), quote("days late, a refund", "b")];
  expect(show("It is ten days late, a refund please", both, null)).toBe(
    "It is [ten days late][, a refund] please",
  );
  expect(show("It is ten days late", [quote("ten days late"), quote("days")], null)).toBe(
    "It is [ten days late]",
  );
});

test("the field you point at stands out, even inside another one", () => {
  const both = [quote("ten days late", "a"), quote("days", "b")];
  expect(show("It is ten days late", both, "b")).toBe("It is [[ten days late]]");
  expect(show("Yes, ten days", [quote("Yes", "a"), quote("ten days", "b")], "b")).toBe(
    "[Yes], [[ten days]]",
  );
});

test("only what the AI wrote is evidence, and not from a form that was thrown away", () => {
  const byAi = { value: "x", source: "ai", quote: "Hello", line: 1 } as const;
  const mine = { value: "y", source: "person", quote: null, line: null } as const;
  const draft = makeDraft({}, { topic: byAi, wish: mine });
  const summary = makeSummary({}, { promise: { ...byAi, line: 2 } });
  expect(evidenceIn(makeCall({ draft, summary })).map(({ field, line }) => [field, line])).toEqual([
    ["topic", 1],
    ["promise", 2],
  ]);
  expect(evidenceIn(makeCall({ draft: { ...draft, status: "discarded" } }))).toEqual([]);
});
