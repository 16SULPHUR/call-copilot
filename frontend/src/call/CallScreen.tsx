// Everything about one call. It decides which parts to show, and the parts are in the files next to it.
//
// Nothing about the call is worked out or remembered here. The backend sends the complete call, and
// this draws it.

import { useState } from "react";
import type { Call, Customer } from "../api/backend.ts";
import { useCompany } from "../company.ts";
import { FormPanel } from "../form/FormPanel.tsx";
import type { PhoneLine } from "../sandbox/usePhoneLine.ts";
import { SummaryPanel } from "../wrapup/SummaryPanel.tsx";
import { CallHeader } from "./CallHeader.tsx";
import { canPointAt, Pointing } from "./evidence.ts";
import { FindByOrder } from "./FindByOrder.tsx";
import { History } from "./History.tsx";
import { AllRules, NeededRules } from "./Policies.tsx";
import { Reasons } from "./Reasons.tsx";
import { SharedNumber } from "./SharedNumber.tsx";
import { Transcript } from "./Transcript.tsx";

type Props = {
  call: Call;
  line: PhoneLine | null; // null with a real phone, whose sound doesn't come through here
  onNext: (() => void) | null; // lets the next sample caller ring
};

export function CallScreen({ call, line, onNext }: Props) {
  // The field or rule you are pointing at. The conversation then shows which words it is based on.
  const [pointed, setPointed] = useState<string | null>(null);
  // A form you are working on stays on top when the call ends. In every other case the summary goes
  // first, and then it never gives up that place. The AI may open a form just after the call, and
  // if that pushed the summary down, a click on Skip could land on the form's Discard.
  const [summaryFirst, setSummaryFirst] = useState(false);
  if (!summaryFirst && call.summary && !formOpen(call)) setSummaryFirst(true);
  return (
    <Pointing value={setPointed}>
      <CallHeader call={call} line={line} onNext={onNext} />
      <div className="columns">
        <div className="left">
          <div className="work">
            {!summaryFirst && <FormPanel call={call} />}
            <SummaryPanel call={call} />
            {summaryFirst && <FormPanel call={call} />}
          </div>
          <div className="details">
            {call.customer ? (
              <KnownCaller call={call} customer={call.customer} />
            ) : (
              <NotKnownYet call={call} />
            )}
          </div>
        </div>
        <div className="right">
          <Transcript call={call} pointed={pointed && canPointAt(call, pointed) ? pointed : null} />
          <NeededRules call={call} />
        </div>
      </div>
    </Pointing>
  );
}

const formOpen = (call: Call) => call.draft?.status === "open";

/** After hanging up, who called only still matters if there is something left to finish. */
const canPickCustomer = (call: Call) =>
  call.status !== "ended" || formOpen(call) || call.summary?.status === "open";

function KnownCaller({ call, customer }: { call: Call; customer: Customer }) {
  const { things } = useCompany().profile;
  const others = call.same_number.filter((person) => person.id !== customer.id);
  return (
    <>
      <Reasons reasons={call.likely_reasons} />
      <AllRules call={call} />
      <History customer={customer} call={call} />
      {canPickCustomer(call) && (
        // Closed by default: rarely needed, but someone may be calling from another person's phone.
        // The key makes it a new, closed section again once a different customer is picked.
        <details key={customer.id} className="panel">
          <summary>Not {customer.name}?</summary>
          {others.length > 0 && (
            <SharedNumber callId={call.id} people={others} title="Also on this number" />
          )}
          <h2>Find someone else by {things.one} number</h2>
          <FindByOrder callId={call.id} />
        </details>
      )}
    </>
  );
}

function NotKnownYet({ call }: { call: Call }) {
  const { things } = useCompany().profile;
  if (!canPickCustomer(call)) return null;
  return (
    <>
      {call.caller === "shared" && (
        <SharedNumber callId={call.id} people={call.same_number} title="Who is calling?">
          Several customers use this number. Ask for a name, then pick.
        </SharedNumber>
      )}
      <section className="panel">
        <h2>Find the customer by {things.one} number</h2>
        <FindByOrder callId={call.id} />
      </section>
      <AllRules call={call} />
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
