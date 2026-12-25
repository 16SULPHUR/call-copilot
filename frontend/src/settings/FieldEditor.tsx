// One field of a form. Closed it is a line in the list, and opened you can change everything about it.

import type { FormField, TicketField } from "../api/backend.ts";
import { useCompany } from "../company.ts";
import { words } from "../format.ts";
import { replaced, temporaryName, without } from "./change.ts";

type Props = {
  field: FormField;
  isOpen: boolean;
  onToggle: () => void;
  hasItem: boolean; // another field already asks what the call is about
  theirs: TicketField[];
  onChange: (field: FormField) => void;
  onMove: { up: (() => void) | null; down: (() => void) | null };
  onRemove: (() => void) | null;
};

export function FieldEditor({ field, isOpen, onToggle, hasItem, theirs, onChange, onMove, onRemove }: Props) {
  const { profile, help_desk } = useCompany();
  const set = (some: Partial<FormField>) => onChange({ ...field, ...some });
  const types: Record<FormField["type"], string> = {
    item: `One of the customer's ${profile.things.item}s`,
    choice: "One answer from a list",
    date: "A day",
    time: "A time",
    text: "A short text",
  };
  // Its values have to be ones that the help desk knows, so they can't be changed here.
  const linked = theirs.find((one) => one.name === field.ticket_field);
  const about = [types[field.type], field.required && "needed", linked && `also in ${help_desk}`];

  return (
    <li>
      <button type="button" className="field-line" aria-expanded={isOpen} onClick={onToggle}>
        <strong>{field.label || "No name"}</strong>
        <span className="small">{about.filter(Boolean).join(" · ")}</span>
      </button>
      {isOpen && (
        <div className="stack">
          <label>
            Name
            <input
              value={field.label}
              maxLength={60}
              onChange={(event) => set({ label: event.target.value })}
            />
          </label>
          <label>
            What belongs here?
            <textarea
              rows={2}
              maxLength={400}
              value={field.meaning}
              placeholder="For example: The floor the customer lives on"
              onChange={(event) => set({ meaning: event.target.value })}
            />
            <span className="small">One sentence for the AI. It fills in the field if somebody says it.</span>
          </label>
          <label>
            Kind of answer
            <select
              value={field.type}
              disabled={Boolean(field.ticket_field)}
              onChange={(event) => {
                const type = event.target.value as FormField["type"];
                set({ type, options: type === "choice" ? field.options : [], due: false });
              }}
            >
              {(Object.keys(types) as FormField["type"][])
                .filter((type) => type !== "item" || !hasItem)
                .map((type) => (
                  <option key={type} value={type}>
                    {types[type]}
                  </option>
                ))}
            </select>
          </label>
          {field.type === "choice" && <Answers field={field} set={set} fixed={Boolean(field.ticket_field)} />}
          <label className="check">
            <input
              type="checkbox"
              checked={field.required}
              onChange={(event) => set({ required: event.target.checked })}
            />
            Has to be filled in before approving
          </label>
          {field.type === "date" && (
            <label className="check">
              <input
                type="checkbox"
                checked={field.due}
                onChange={(event) => set({ due: event.target.checked })}
              />
              The request is due on this day
            </label>
          )}
          {field.ticket_field && (
            <p className="small">
              Also fills in “{linked?.label ?? words(field.ticket_field)}” in {help_desk}.{" "}
              <button type="button" className="quiet" onClick={() => set({ ticket_field: null })}>
                Stop that
              </button>
            </p>
          )}
          <div className="choices">
            <button type="button" disabled={!onMove.up} onClick={() => onMove.up?.()}>
              Move up
            </button>
            <button type="button" disabled={!onMove.down} onClick={() => onMove.down?.()}>
              Move down
            </button>
            {onRemove && (
              <button type="button" className="quiet remove" onClick={onRemove}>
                Remove this field
              </button>
            )}
          </div>
        </div>
      )}
    </li>
  );
}

type AnswersProps = { field: FormField; set: (some: Partial<FormField>) => void; fixed: boolean };

function Answers({ field: { options }, set, fixed }: AnswersProps) {
  const add = () => {
    const value = temporaryName(options.map((option) => option.value));
    set({ options: [...options, { value, label: "" }] });
  };
  return (
    <fieldset className="answers">
      <legend>Answers to choose from</legend>
      {options.map((option, index) => (
        <div key={option.value} className="answer">
          <input
            aria-label={`Answer ${index + 1}`}
            value={option.label}
            maxLength={60}
            disabled={fixed}
            onChange={(event) =>
              set({ options: replaced(options, index, { ...option, label: event.target.value }) })
            }
          />
          {!fixed && (
            <button
              type="button"
              className="quiet"
              aria-label={`Remove answer ${index + 1}`}
              onClick={() => set({ options: without(options, index) })}
            >
              Remove
            </button>
          )}
        </div>
      ))}
      {!fixed && (
        <button type="button" onClick={add}>
          Add an answer
        </button>
      )}
    </fieldset>
  );
}
