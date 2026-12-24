// Everything about one call. It decides which parts to show, and the parts are in the files next to it.
//
// Nothing about the call is worked out or remembered here. The backend sends the complete call, and
// this draws it.

import type { Call, Customer } from "../api/backend.ts";
import { FormPanel } from "../form/FormPanel.tsx";
import { CallHeader } from "./CallHeader.tsx";
import { FindByOrder } from "./FindByOrder.tsx";
import { History } from "./History.tsx";
import { Reasons } from "./Reasons.tsx";
import { SharedNumber } from "./SharedNumber.tsx";
import { Transcript } from "./Transcript.tsx";

export function CallScreen({ call }: { call: Call }) {
  return (
    <>
      <CallHeader call={call} />
      <div className="columns">
        <div className="left">
          <FormPanel call={call} />
          <div className="details">
            {call.customer ? (
              <KnownCaller call={call} customer={call.customer} />
            ) : (
              <NotKnownYet call={call} />
            )}
          </div>
        </div>
        <Transcript call={call} />
      </div>
    </>
  );
}

/** After hanging up, who called only still matters if there is a form to finish. */
const canPickCustomer = (call: Call) => call.status !== "ended" || call.draft?.status === "open";

function KnownCaller({ call, customer }: { call: Call; customer: Customer }) {
  const others = call.same_number.filter((person) => person.id !== customer.id);
  return (
    <>
      <Reasons reasons={call.likely_reasons} />
      <History customer={customer} />
      {canPickCustomer(call) && (
        // Closed by default: rarely needed, but someone may be calling from another person's phone.
        // The key makes it a new, closed section again once a different customer is picked.
        <details key={customer.id} className="panel">
          <summary>Not {customer.name}?</summary>
          {others.length > 0 && (
            <SharedNumber callId={call.id} people={others} title="Also on this number" />
          )}
          <h2>Find someone else by order number</h2>
          <FindByOrder callId={call.id} />
        </details>
      )}
    </>
  );
}

function NotKnownYet({ call }: { call: Call }) {
  if (!canPickCustomer(call)) return null;
  return (
    <>
      {call.caller === "shared" && (
        <SharedNumber callId={call.id} people={call.same_number} title="Who is calling?">
          Several customers use this number. Ask for a name, then pick.
        </SharedNumber>
      )}
      <section className="panel">
        <h2>Find the customer by order number</h2>
        <FindByOrder callId={call.id} />
      </section>
    </>
  );
}

/** What to call the caller when we may not know their name. */
export function callerName(call: Call): string {
  if (call.customer) return call.customer.name;
  switch (call.caller) {
    case "shared":
      return "Shared number";
    case "hidden":
      return "Hidden number";
    default:
      return "New caller";
  }
}
