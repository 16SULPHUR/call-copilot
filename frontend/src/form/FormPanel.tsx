// The form that fills itself in during a call. The AI proposes, but only a click on Approve saves it.

import type { MouseEvent } from "react";
import {
  approveForm,
  type Call,
  chooseForm,
  type Draft,
  discardForm,
  editField,
  type RequestKind,
} from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { Fields, onScreen } from "./Fields.tsx";

export const TITLES: Record<RequestKind, string> = {
  return: "Return",
  repair: "Technician visit", // to repair or to install something
  complaint: "Complaint",
  callback: "Call back",
};
const KINDS = Object.keys(TITLES) as RequestKind[];

export function FormPanel({ call }: { call: Call }) {
  if (!call.answered_at) return null; // still ringing, or nobody answered
  if (call.draft?.status === "open") return <OpenForm call={call} draft={call.draft} />;
  return <NoForm call={call} />;
}

function NoForm({ call }: { call: Call }) {
  const { busy, problem, run } = useAction();
  const { draft } = call;
  return (
    <section className="panel form">
      <h2>Form</h2>
      {draft?.status === "approved" && (
        <p className="saved">
          {TITLES[draft.kind]} saved as {draft.reference}.
        </p>
      )}
      {draft?.status === "discarded" && <p>Discarded. Nothing was saved.</p>}
      {!draft && call.ai_problem && call.status !== "ended" && <p className="warning">{call.ai_problem}</p>}
      <p className="small">
        {draft
          ? "Start another one:"
          : call.ai_problem || call.status === "ended"
            ? "Start one yourself:"
            : "Opens by itself once it is clear what the customer needs. Or start one yourself:"}
      </p>
      <div className="choices">
        {KINDS.map((kind) => (
          <button
            key={kind}
            type="button"
            disabled={busy}
            onClick={() => run(() => chooseForm(call.id, kind))}
          >
            {TITLES[kind]}
          </button>
        ))}
      </div>
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}

function OpenForm({ call, draft }: { call: Call; draft: Draft }) {
  const { busy, problem, run } = useAction();

  function approve(event: MouseEvent<HTMLButtonElement>) {
    const values = onScreen(event.currentTarget);
    void run(() => approveForm(call.id, draft.kind, values));
  }

  return (
    // Pressing Enter in a field would normally submit a form. Here only the button may do that.
    <form className="panel form" onSubmit={(event) => event.preventDefault()}>
      {/* The buttons are above the fields on purpose. Leaving a field can change the text below it,
          and a button further down could then move away just as you click it. */}
      <div className="form-top">
        <select
          aria-label="Kind of form"
          value={draft.kind}
          disabled={busy}
          onChange={(event) => {
            const kind = event.target.value as RequestKind;
            void run(() => chooseForm(call.id, kind));
          }}
        >
          {KINDS.map((kind) => (
            <option key={kind} value={kind}>
              {TITLES[kind]}
            </option>
          ))}
        </select>
        <button type="button" className="quiet" disabled={busy} onClick={() => run(() => discardForm(call.id))}>
          Discard
        </button>
        <button type="button" className="main" data-key="finish" disabled={busy} onClick={approve}>
          Approve
        </button>
      </div>
      {problem && <p role="alert">{problem}</p>}
      {call.ai_problem && <p className="warning">{call.ai_problem}</p>}
      {draft.remarks.map((remark) => (
        <p key={remark} className="remark">
          {remark}
        </p>
      ))}
      <Fields
        call={call}
        fields={draft.fields}
        save={(name, value) => editField(call.id, name, value)}
      />
    </form>
  );
}
