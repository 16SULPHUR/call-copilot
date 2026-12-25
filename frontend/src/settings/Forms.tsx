// The forms: pick one on the left, change it on the right.

import { useState } from "react";
import { type FormField, getTicketFields, type ProfileForm, type TicketField } from "../api/backend.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { useCompany } from "../company.ts";
import { moved, replaced, temporaryName, withLabels, without, withNames } from "./change.ts";
import { FieldEditor } from "./FieldEditor.tsx";
import type { PartProps } from "./SettingsPage.tsx";

export function Forms({ profile, change }: PartProps) {
  const [chosen, setChosen] = useState(0);
  const { forms } = profile;
  const form = forms[chosen] ?? forms[0];

  function add() {
    const kind = temporaryName(forms.map((one) => one.kind));
    const notes: FormField = {
      ...EMPTY,
      name: "notes",
      label: "Notes",
      meaning: "Anything else a colleague needs, in one or two short sentences",
    };
    // Other forms may have notes as well. The same name has to mean the same thing everywhere.
    const known = forms.flatMap((one) => one.fields).find((field) => field.name === "notes");
    change({
      forms: [
        ...forms,
        {
          kind,
          label: "New form",
          use_when: "Describe in one sentence when this form is needed",
          fields: [known?.type === "text" ? known : notes],
          subject: "New form",
          fallback: false,
          show_facts: [],
        },
      ],
    });
    setChosen(forms.length);
  }

  return (
    <div className="editor">
      <ul className="pick">
        {forms.map((one, index) => (
          <li key={one.kind}>
            <button type="button" aria-pressed={one === form} onClick={() => setChosen(index)}>
              {one.label || "No name"}
            </button>
          </li>
        ))}
        <li>
          <button type="button" className="quiet" onClick={add}>
            Add a form
          </button>
        </li>
      </ul>
      {form && (
        <FormEditor
          key={form.kind}
          form={form}
          others={forms.filter((one) => one !== form)}
          onChange={(next) => change({ forms: replaced(forms, forms.indexOf(form), next) })}
          onRemove={
            forms.length > 1
              ? () => {
                  change({ forms: without(forms, forms.indexOf(form)) });
                  setChosen(0);
                }
              : null
          }
        />
      )}
    </div>
  );
}

/** Where every new field starts. */
const EMPTY: FormField = {
  name: "",
  label: "",
  type: "text",
  meaning: "",
  required: false,
  options: [],
  due: false,
  ticket_field: null,
  needs_quote: true,
  said_by: null,
};

type EditorProps = {
  form: ProfileForm;
  others: ProfileForm[];
  onChange: (form: ProfileForm) => void;
  onRemove: (() => void) | null;
};

function FormEditor({ form, others, onChange, onRemove }: EditorProps) {
  const { help_desk } = useCompany();
  const { data: theirs, problem } = useLoaded(getTicketFields, "ticket fields");
  const [opened, setOpened] = useState<string | null>(null);
  const { fields } = form;
  const set = (some: Partial<ProfileForm>) => onChange({ ...form, ...some });
  const free = (theirs ?? []).filter((one) => !fields.some((field) => field.ticket_field === one.name));

  function add(from: Partial<FormField>) {
    const taken = [form, ...others].flatMap((one) => one.fields.map((field) => field.name));
    const field = { ...EMPTY, ...from, name: temporaryName(taken) };
    set({ fields: [...fields, field] });
    setOpened(field.name);
  }

  return (
    <section className="panel stack">
      <label>
        Name
        <input value={form.label} maxLength={60} onChange={(event) => set({ label: event.target.value })} />
      </label>
      <label>
        When is it needed?
        <textarea
          rows={2}
          maxLength={400}
          value={form.use_when}
          onChange={(event) => set({ use_when: event.target.value })}
        />
        <span className="small">The AI opens this form when what it hears fits this sentence.</span>
      </label>

      <div>
        <h2>Fields</h2>
        <ol className="field-list">
          {fields.map((field, index) => (
            <FieldEditor
              key={field.name}
              field={field}
              isOpen={opened === field.name}
              onToggle={() => setOpened(opened === field.name ? null : field.name)}
              hasItem={fields.some((one) => one.type === "item" && one !== field)}
              theirs={theirs ?? []}
              onChange={(next) => set({ fields: replaced(fields, index, next) })}
              onMove={{
                up: index > 0 ? () => set({ fields: moved(fields, index, -1) }) : null,
                down: index < fields.length - 1 ? () => set({ fields: moved(fields, index, 1) }) : null,
              }}
              onRemove={fields.length > 1 ? () => set({ fields: without(fields, index) }) : null}
            />
          ))}
        </ol>
        <div className="choices">
          <button type="button" onClick={() => add({ label: "New field" })}>
            Add a field
          </button>
          {free.length > 0 && (
            <select
              aria-label={`Add a field from ${help_desk}`}
              value=""
              onChange={(event) => {
                const one = free.find(({ name }) => name === event.target.value);
                if (one) add(fromHelpDesk(one));
              }}
            >
              <option value="">Add a field from {help_desk}…</option>
              {free.map((one) => (
                <option key={one.name} value={one.name}>
                  {one.label}
                </option>
              ))}
            </select>
          )}
        </div>
        {problem && <p role="alert">{problem}</p>}
      </div>

      <label>
        Title of the request
        <input
          value={withLabels(form)}
          onChange={(event) => set({ subject: withNames(event.target.value, fields) })}
        />
        <span className="small">
          Put a field between curly brackets to use its value:{" "}
          {fields.map(({ label }) => `{${label}}`).join(" ")}
        </span>
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={form.fallback}
          onChange={(event) => set({ fallback: event.target.checked })}
        />
        Only for when no other form fits
      </label>
      {onRemove && (
        <button type="button" className="quiet remove" onClick={onRemove}>
          Remove this form
        </button>
      )}
    </section>
  );
}

/** A field of theirs as a field of ours. Only the sentence for the AI is still missing. */
function fromHelpDesk({ name, label, type, options }: TicketField): Partial<FormField> {
  return {
    label: label.slice(0, 60),
    type,
    options: Object.entries(options).map(([value, text]) => ({ value, label: text })),
    ticket_field: name,
  };
}
