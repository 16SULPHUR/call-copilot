// The top of the call: its state, who it is, and the buttons to answer and end it.

import { useEffect, useState } from "react";
import { answer, type Call, end } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { day, duration } from "../format.ts";
import { callerName } from "./CallScreen.tsx";

export function CallHeader({ call }: { call: Call }) {
  const { busy, problem, run } = useAction();
  const { customer } = call;
  const facts = [
    call.phone,
    customer?.city,
    customer?.languages && `Speaks ${customer.languages}`,
    customer?.email_hint,
    customer && `Customer since ${day(customer.customer_since)}`,
  ].filter(Boolean); // leaves out what we don't know

  return (
    <section className={`caller ${call.status}`}>
      <div>
        <p className="state">
          <CallState call={call} />
        </p>
        <h1>{callerName(call)}</h1>
        <p>{facts.join(" · ")}</p>
      </div>
      <div className="actions">
        {call.status === "ringing" && (
          <button type="button" className="go" disabled={busy} onClick={() => run(() => answer(call.id))}>
            Answer
          </button>
        )}
        {call.status !== "ended" && (
          <button type="button" className="stop" disabled={busy} onClick={() => run(() => end(call.id))}>
            {call.status === "ringing" ? "Decline" : "End call"}
          </button>
        )}
      </div>
      {customer && call.status !== "ended" && (
        <p className="confirm">
          Our best match, not proof. Confirm who you are speaking to before sharing details.
        </p>
      )}
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}

function CallState({ call }: { call: Call }) {
  if (call.status === "ringing") return "Ringing";
  if (!call.answered_at) return "Not answered";
  if (!call.ended_at) return <Timer since={call.answered_at} />;
  return `Ended after ${duration(call.answered_at, call.ended_at)}`;
}

/** Counts up once a second. Separate, so that only this text is redrawn and not the whole call. */
function Timer({ since }: { since: string }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const ticking = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(ticking);
  }, []);
  return `On call ${duration(since, now)}`;
}
