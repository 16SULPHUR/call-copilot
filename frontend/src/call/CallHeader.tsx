// The top of the call: its state, who it is, and the buttons to answer and end it.

import { useEffect, useState } from "react";
import { answer, type Call, end } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { day, duration } from "../format.ts";
import { SoundWave } from "../sandbox/SoundWave.tsx";
import type { PhoneLine } from "../sandbox/usePhoneLine.ts";
import { callerName } from "./CallScreen.tsx";

type Props = { call: Call; line: PhoneLine | null; onNext: (() => void) | null };

export function CallHeader({ call, line, onNext }: Props) {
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
      {line && call.status === "active" && <SoundWave loudness={line.loudness} />}
      <div className="actions">
        {call.status === "ringing" && (
          <button type="button" className="go" data-key="answer" disabled={busy} onClick={() => run(() => answer(call.id))}>
            Answer
          </button>
        )}
        {call.status !== "ended" && (
          <button type="button" className="stop" data-key="hang-up" disabled={busy} onClick={() => run(() => end(call.id))}>
            {call.status === "ringing" ? "Decline" : "End call"}
          </button>
        )}
        {call.status === "ended" && onNext && finished(call) && (
          <button type="button" className="next" onClick={onNext}>
            Next call
          </button>
        )}
      </div>
      {customer && call.status !== "ended" && (
        <p className="confirm">
          Our best match, not proof. Confirm who you are speaking to before sharing details.
        </p>
      )}
      {line?.listening && (
        <p className="confirm">
          <strong>Your microphone is on.</strong> The customer can hear you. Greet them first.
        </p>
      )}
      {line && !line.audible && call.status !== "ended" && (
        <p className="confirm">Click anywhere on the page to hear the call.</p>
      )}
      {(problem ?? line?.problem) && <p role="alert">{problem ?? line?.problem}</p>}
    </section>
  );
}

const finished = (call: Call) => call.draft?.status !== "open" && call.summary?.status !== "open";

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
