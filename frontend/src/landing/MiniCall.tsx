// A short call that plays by itself on the first page. Nothing here is real: no backend, no AI. It only
// shows, in twenty seconds, what the real thing does.

import { useEffect, useState } from "react";
import { Icon } from "../shell/Icon.tsx";

type Line = { you?: true; text: string; mark?: string; english: string };

const LINES: Line[] = [
  {
    text: "Mixer grinder mangwaya tha, das din ho gaye, abhi tak nahi aaya.",
    mark: "das din ho gaye, abhi tak nahi aaya",
    english: "I ordered a mixer grinder. It has been ten days, and it still isn't here.",
  },
  { you: true, text: "Aapko delivery chahiye ya refund?", english: "Would you like the delivery or a refund?" },
  {
    text: "Refund nahi, bas jaldi bhej dijiye.",
    mark: "Refund nahi, bas jaldi bhej dijiye",
    english: "No refund, just send it quickly.",
  },
  { you: true, text: "Isi number pe call karein?", english: "Shall we call you on this number?" },
  {
    text: "Haan, isi number pe. Shaam ko paanch baje ke baad.",
    mark: "Shaam ko paanch baje ke baad",
    english: "Yes, this number. In the evening, after five.",
  },
];

/** `after` is how many lines must have been said before the value is known. */
const FIELDS = [
  { label: "Topic", value: "Late delivery", after: 1 },
  { label: "Product", value: "Mixer grinder", after: 1 },
  { label: "Customer wants", value: "Fast delivery, no refund", after: 3 },
  { label: "Call back after", value: "5:00 pm", after: 5 },
];

// Each line takes two steps: first it is said, and a moment later the form reacts.
const STEPS = LINES.length * 2;
const STEP_MS = 1500;
const REST_STEPS = 4; // stay on the finished form for a while before starting again

export function MiniCall() {
  // Somebody who asked their computer for less motion sees the finished form right away.
  const [calm] = useState(() => matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [playing, setPlaying] = useState(!calm);
  const [step, setStep] = useState(calm ? STEPS : 1);

  useEffect(() => {
    if (!playing) return;
    const ticking = setInterval(() => setStep((now) => (now + 1) % (STEPS + REST_STEPS)), STEP_MS);
    return () => clearInterval(ticking);
  }, [playing]);

  const said = Math.min(LINES.length, Math.ceil(step / 2));
  const understood = Math.floor(step / 2);
  const done = step >= STEPS;

  return (
    <figure className={`mini ${playing ? "playing" : ""}`}>
      <div className="mini-top">
        <div>
          <span>{done ? "Call ended" : "On call"}</span>
          <strong>Sunita Rao</strong>
        </div>
        <span className="mini-wave" aria-hidden="true">
          {Array.from({ length: 14 }, (_, index) => (
            <i key={index} />
          ))}
        </span>
        <button
          type="button"
          aria-label={playing ? "Pause the example" : "Play the example"}
          onClick={() => setPlaying(!playing)}
        >
          <Icon name={playing ? "pause" : "play"} />
        </button>
      </div>
      <div className="mini-body">
        <ol>
          {/* All lines are always there, so the page doesn't jump while they appear. */}
          {LINES.map((line, index) => (
            <li key={line.text} className={`${line.you ? "you" : ""} ${index < said ? "" : "later"}`}>
              <span className="small">{line.you ? "You" : "Customer"}</span>
              <p>{index < understood ? marked(line) : line.text}</p>
              <p className="small">{line.english}</p>
            </li>
          ))}
        </ol>
        <div className="mini-form">
          <strong>Complaint</strong>
          <dl>
            {FIELDS.map(({ label, value, after }) => (
              <div key={label} className={understood >= after ? "filled" : ""}>
                <dt>{label}</dt>
                <dd>{understood >= after ? value : "\u00a0"}</dd>
              </div>
            ))}
          </dl>
          <span className={`mini-approve ${done ? "ready" : ""}`}>{done ? "Approve" : "Listening…"}</span>
        </div>
      </div>
      <figcaption>An example with a made-up customer. Yellow is what the AI wrote, and why.</figcaption>
    </figure>
  );
}

function marked({ text, mark }: Line) {
  if (!mark) return text;
  const [before, after] = text.split(mark);
  return (
    <>
      {before}
      <mark>{mark}</mark>
      {after}
    </>
  );
}
