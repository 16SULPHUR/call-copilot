// The conversation so far, with the newest line at the bottom.

import { useLayoutEffect, useRef } from "react";
import type { Call, Line } from "../api/backend.ts";
import { duration } from "../format.ts";

// "You" is the support person, because this is their screen. The other side is called "Customer" and
// not by name: until someone has confirmed who is calling, the name is only our best guess.
export const SPEAKERS: Record<Line["speaker"], string> = { customer: "Customer", support: "You" };

const NOTHING_SAID: Record<Call["status"], string> = {
  ringing: "The conversation appears here when you answer.",
  active: "Listening…",
  ended: "Nothing was said.",
};

export function Transcript({ call }: { call: Call }) {
  const { transcript, answered_at } = call;
  const lines = useRef<HTMLOListElement>(null);
  // Whether to keep the newest line in view. It is a ref and not state, because changing it doesn't
  // change what is drawn.
  const following = useRef(true);

  // Runs each time this is drawn, just before the browser shows it, so nothing visibly jumps.
  useLayoutEffect(() => {
    if (lines.current && following.current) lines.current.scrollTop = lines.current.scrollHeight;
  });

  // Someone who scrolls up wants to read an earlier line, so stop pulling them down. Scrolling back
  // to the end starts it again. The 40 pixels are slack: "almost at the end" counts as the end.
  function noticeScrolling() {
    if (!lines.current) return;
    const { scrollHeight, scrollTop, clientHeight } = lines.current;
    following.current = scrollHeight - scrollTop - clientHeight < 40;
  }

  return (
    <section className="panel transcript">
      <h2>Conversation</h2>
      {transcript.length === 0 ? (
        <p className="small">{NOTHING_SAID[call.status]}</p>
      ) : (
        <ol ref={lines} onScroll={noticeScrolling}>
          {transcript.map((line) => (
            <li key={line.number} className={line.speaker}>
              <p className="small">
                {SPEAKERS[line.speaker]}
                {answered_at && ` · ${duration(answered_at, line.said_at)}`}
              </p>
              <p>{line.text}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
