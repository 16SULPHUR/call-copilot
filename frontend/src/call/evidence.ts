// Connects the conversation to what the AI made of it: which words did it use for which field, or for
// which of the company's rules?
//
// The backend sends each value with the words it is based on, and the line they were said in. Here they
// are collected, so that Transcript.tsx can mark them like with a highlighter.

import { createContext } from "react";
import type { Call } from "../api/backend.ts";

export type Evidence = { field: string; line: number; quote: string };

export function evidenceIn(call: Call): Evidence[] {
  const fields = [
    ...(call.draft && call.draft.status !== "discarded" ? call.draft.fields : []),
    ...(call.summary && call.summary.status !== "skipped" ? call.summary.fields : []),
  ];
  const rules = call.policies.flatMap(({ name, line, quote }) =>
    line && quote ? [{ field: policyKey(name), line, quote }] : [],
  );
  const filled = fields.flatMap((field) => {
    const { name, source, line, quote } = field;
    return source === "ai" && line && quote ? [{ field: name, line, quote }] : [];
  });
  return [...filled, ...rules];
}

/** A rule and a field may have the same name, so rules get something in front of it. */
export const policyKey = (name: string) => `rule:${name}`;

/** Whether this field or rule is on the screen to be worked on. A form that is saved takes its fields with it,
 *  and then nobody notices that the mouse has left them. */
export function canPointAt(call: Call, name: string): boolean {
  if (call.policies.some((policy) => policyKey(policy.name) === name)) return true;
  return [call.draft, call.summary].some(
    (form) => form?.status === "open" && form.fields.some((field) => field.name === name),
  );
}

/** Cuts a sentence into marked and plain pieces. `pointed` is the field you are pointing at. */
export function highlight(text: string, evidence: Evidence[], pointed: string | null) {
  const marks = evidence
    .map(({ field, quote }) => {
      const start = text.toLowerCase().indexOf(quote.toLowerCase());
      // Not found letter by letter, for example because of a comma. Then mark the whole sentence.
      return start < 0
        ? { start: 0, end: text.length, strong: field === pointed }
        : { start, end: start + quote.length, strong: field === pointed };
    })
    .sort((one, other) => one.start - other.start || other.end - one.end);

  const pieces: { text: string; mark: boolean; strong: boolean }[] = [];
  let done = 0;
  for (const [index, { start, end }] of marks.entries()) {
    if (end <= done) continue; // inside the previous mark
    const from = Math.max(start, done);
    if (from > done) pieces.push({ text: text.slice(done, from), mark: false, strong: false });
    const strong = marks.some((mark, other) => mark.strong && (other === index || overlaps(mark, from, end)));
    pieces.push({ text: text.slice(from, end), mark: true, strong });
    done = end;
  }
  if (done < text.length) pieces.push({ text: text.slice(done), mark: false, strong: false });
  return pieces;
}

const overlaps = (mark: { start: number; end: number }, start: number, end: number) =>
  mark.start < end && mark.end > start;

/** Tells the conversation which field or rule you are pointing at. CallScreen.tsx fills this in. */
export const Pointing = createContext<(name: string | null) => void>(() => {});
