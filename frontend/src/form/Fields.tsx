// All fields of a form or a summary, each with the words it is based on.

import type { Call, DraftField } from "../api/backend.ts";
import { SPEAKERS } from "../call/Transcript.tsx";
import { useCompany } from "../company.ts";
import { duration } from "../format.ts";
import { FieldInput } from "./FieldInput.tsx";

type Props = {
  call: Call;
  fields: DraftField[];
  /** Sends one changed field to the backend. */
  save: (name: string, value: string | null) => Promise<unknown>;
};

export function Fields({ call, fields, save }: Props) {
  const { things } = useCompany().profile;
  return (
    <div className="fields">
      {fields.map((field) => (
        <FieldInput
          // React keeps an input, and what is typed in it, for as long as its key stays the same.
          // So notes survive a change to another form. What they have from us must not survive a change to
          // another customer.
          key={field.type === "item" ? `item of ${call.customer?.id}` : field.name}
          field={field}
          save={(value) => save(field.name, value)}
          evidence={evidence(call, field)}
          nothingToPick={call.customer ? `No ${things.many}` : "Pick the customer first"}
        />
      ))}
    </div>
  );
}

/** Where a value comes from: the words the AI heard, or you. */
function evidence(call: Call, field: DraftField): string | null {
  if (field.source === "person") return field.value ? "Filled in by you" : "Emptied by you";
  const line = call.transcript.find(({ number }) => number === field.line);
  if (!line || !call.answered_at) return null;
  return `“${field.quote}” · ${SPEAKERS[line.speaker]}, ${duration(call.answered_at, line.said_at)}`;
}

/** What is on the screen at this moment, read from the inputs themselves. So what gets saved is
 *  exactly what you see, even if an update from the AI is on its way right now. */
export function onScreen(button: HTMLButtonElement): Record<string, string> {
  return Object.fromEntries(new FormData(button.form ?? undefined)) as Record<string, string>;
}
