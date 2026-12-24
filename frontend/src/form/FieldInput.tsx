// One field of the form: a list, a date, a time or some text, with the evidence below it.

import { useId, useState } from "react";
import { type DraftField, editField } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";

type Props = {
  callId: string;
  field: DraftField;
  evidence: string | null;
  nothingToPick: string; // shown when a list has no options
};

export function FieldInput({ callId, field, evidence, nothingToPick }: Props) {
  const id = useId();
  const { problem, run } = useAction();
  // What you typed, for as long as the backend doesn't have it. Without this, an update from the AI
  // would wipe out a half-written sentence. null means: show what the backend has.
  const [typed, setTyped] = useState<string | null>(null);
  const saved = field.value ?? "";
  if (typed === saved) setTyped(null); // the backend has it now
  const value = typed ?? saved;

  const save = (text: string) => run(() => editField(callId, field.name, text || null));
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

  return (
    <div className={field.type === "text" || field.type === "product" ? "wide" : undefined}>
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
