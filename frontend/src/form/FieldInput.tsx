// One field of a form or a summary: a list, a date, a time or some text, with the evidence below it.

import { useContext, useId, useState } from "react";
import type { DraftField } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { Pointing } from "../call/evidence.ts";

type Props = {
  field: DraftField;
  save: (value: string | null) => Promise<unknown>;
  evidence: string | null;
  nothingToPick: string; // shown when a list has no options
};

export function FieldInput({ field, save: send, evidence, nothingToPick }: Props) {
  const id = useId();
  const pointAt = useContext(Pointing);
  const { problem, run } = useAction();
  // Only what the AI wrote is based on something in the conversation.
  const evidenceFor = field.source === "ai" ? field.name : null;
  // What you typed, for as long as the backend doesn't have it. Without this, an update from the AI
  // would wipe out a half-written sentence. null means: show what the backend has.
  const [typed, setTyped] = useState<string | null>(null);
  const saved = field.value ?? "";
  if (typed === saved) setTyped(null); // the backend has it now
  const value = typed ?? saved;

  const save = (text: string) => run(() => send(text || null));
  const input = {
    id,
    name: field.name,
    value,
    "aria-describedby": `${id}-below`,
    onChange: (event: { target: { value: string } }) => setTyped(event.target.value),
    // Save when you leave the field, not at every letter.
    onBlur: () => {
      if (typed !== null) void save(typed);
    },
  };

  // Yellow means: the AI wrote this, and nobody has changed it.
  const byAi = field.source === "ai" && saved !== "" && typed === null;
  const classes = [(field.type === "text" || field.type === "item") && "wide", byAi && "by-ai"];
  return (
    <div
      className={classes.filter(Boolean).join(" ")}
      onMouseEnter={() => pointAt(evidenceFor)}
      onMouseLeave={() => pointAt(null)}
      onFocus={() => pointAt(evidenceFor)}
      onBlur={() => pointAt(null)}
    >
      <label htmlFor={id}>
        <span>
          {field.label}
          {field.required && !value && <span className="needed"> · needed</span>}
        </span>
      </label>
      {field.type === "text" ? (
        <textarea {...input} rows={1} maxLength={500} />
      ) : field.type === "date" || field.type === "time" ? (
        <input {...input} type={field.type} />
      ) : (
        <select
          {...input}
          // Picking from a list is a complete answer, so save it right away.
          onBlur={undefined}
          onChange={(event) => {
            setTyped(event.target.value);
            void save(event.target.value);
          }}
        >
          <option value="">{field.options.length > 0 ? "–" : nothingToPick}</option>
          {field.options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
      <div id={`${id}-below`}>
        {problem ? <p role="alert">{problem}</p> : evidence && <p className="small">{evidence}</p>}
      </div>
    </div>
  );
}
