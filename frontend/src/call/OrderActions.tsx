// What the support person can do to one order without leaving the call, such as cancelling it.
//
// The first click only shows what will happen. The second one does it. The AI can't click here, and it
// can't suggest it either: this changes something in the company's real system.

import { useState } from "react";
import { type Call, doAction, type PossibleAction } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";

export function OrderActions({ call, number }: { call: Call; number: string }) {
  const possible = call.actions.filter((action) => action.order_number === number);
  const done = call.done.filter((action) => action.order_number === number);
  return (
    <>
      {done.map((action) => (
        <p key={action.done_at} className="done-line">
          {action.result}
        </p>
      ))}
      {possible.length > 0 && (
        <div className="choices">
          {possible.map((action) => (
            <ActionButton key={action.name} callId={call.id} action={action} />
          ))}
        </div>
      )}
    </>
  );
}

function ActionButton({ callId, action }: { callId: string; action: PossibleAction }) {
  const [asking, setAsking] = useState(false);
  const { busy, problem, run } = useAction();
  const { name, label, warning, order_number } = action;
  if (!asking) {
    return (
      <button type="button" onClick={() => setAsking(true)}>
        {label}
      </button>
    );
  }
  return (
    <fieldset className="ask">
      <legend className="for-screen-readers">{label}</legend>
      <p>{warning}</p>
      <div className="choices">
        {/* "No" comes first, where the first button was. So a double click changes nothing. */}
        <button type="button" disabled={busy} onClick={() => setAsking(false)}>
          No, leave it
        </button>
        <button
          type="button"
          className="stop"
          disabled={busy}
          onClick={() => run(() => doAction(callId, name, order_number))}
        >
          {busy ? "One moment…" : `Yes, ${label.charAt(0).toLowerCase()}${label.slice(1)}`}
        </button>
      </div>
      {problem && <p role="alert">{problem}</p>}
    </fieldset>
  );
}
