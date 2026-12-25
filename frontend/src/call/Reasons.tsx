// Why the customer is probably calling, most urgent first. The backend already sorted them.

import type { Reason } from "../api/backend.ts";

// Written out as well as coloured, because not everyone can tell the colours apart.
const LABELS: Record<Reason["urgency"], string> = {
  problem: "Problem",
  open: "In progress",
  info: "Good to know",
};

type Props = { reasons: Reason[]; title?: string };

export function Reasons({ reasons, title = "Likely reason for the call" }: Props) {
  if (reasons.length === 0) return null;
  return (
    <section className="reasons">
      <h2>{title}</h2>
      <ul>
        {reasons.map((reason) => (
          <li key={reason.title + reason.detail} className={reason.urgency}>
            <span className="label">{LABELS[reason.urgency]}</span>
            <strong>{reason.title}</strong>
            <span>{reason.detail}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
