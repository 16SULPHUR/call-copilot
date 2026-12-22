// Everything about one call. It decides which parts to show, and the parts are in the files next to it.
//
// Nothing about the call is worked out or remembered here. The backend sends the complete call, and
// this draws it.

import type { Call } from "../api/backend.ts";
import { CallHeader } from "./CallHeader.tsx";
import { FindByOrder } from "./FindByOrder.tsx";
import { History } from "./History.tsx";
import { Reasons } from "./Reasons.tsx";
import { SharedNumber } from "./SharedNumber.tsx";

export function CallScreen({ call }: { call: Call }) {
  const { customer } = call;
  const open = call.status !== "ended";
  const others = call.same_number.filter((person) => person.id !== customer?.id);

  if (!customer) {
    return (
      <>
        <CallHeader call={call} />
        {open && call.caller === "shared" && (
          <SharedNumber callId={call.id} people={others} title="Who is calling?">
            Several customers use this number. Ask for a name, then pick.
          </SharedNumber>
        )}
        {open && (
          <section className="panel">
            <h2>Find the customer by order number</h2>
            <FindByOrder callId={call.id} />
          </section>
        )}
      </>
    );
  }

  return (
    <>
      <CallHeader call={call} />
      <Reasons reasons={call.likely_reasons} />
      <History customer={customer} />
      {open && (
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
