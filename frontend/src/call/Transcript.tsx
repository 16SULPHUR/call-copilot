// The conversation so far, with the newest line at the bottom.

import { useEffect, useLayoutEffect, useRef } from "react";
import type { Call, Line } from "../api/backend.ts";
import { duration } from "../format.ts";
import { evidenceIn, highlight } from "./evidence.ts";

// "You" is the support person, because this is their screen. The other side is called "Customer" and
// not by name: until someone has confirmed who is calling, the name is only our best guess.
export const SPEAKERS: Record<Line["speaker"], string> = { customer: "Customer", support: "You" };

const NOTHING_SAID: Record<Call["status"], string> = {
  ringing: "The conversation appears here when you answer.",
  active: "Listening…",
  ended: "Nothing was said.",
};

type Props = {
  call: Call;
  /** The field you are pointing at. Its words are marked more strongly. */
  pointed?: string | null;
};

export function Transcript({ call, pointed = null }: Props) {
  const { transcript, answered_at } = call;
  const evidence = evidenceIn(call);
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

  // Pointing at a field brings the sentence behind it into view.
  useEffect(() => {
    if (!pointed) return;
    lines.current
      ?.querySelector("mark.strong")
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [pointed]);

  return (
    <section className="panel transcript">
      <header className="panel-top">
        <h2>Conversation</h2>
        {evidence.length > 0 && (
          <p className="small">
            <mark>Marked</mark> is what the AI used
          </p>
        )}
      </header>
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
              <p>
                {highlight(
                  line.text,
                  evidence.filter((piece) => piece.line === line.number),
                  pointed,
                ).map((piece, index) =>
                  piece.mark ? (
                    <mark key={index} className={piece.strong ? "strong" : undefined}>
                      {piece.text}
                    </mark>
                  ) : (
                    piece.text
                  ),
                )}
              </p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
