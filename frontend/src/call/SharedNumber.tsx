// Lets the support person pick between customers who use the same phone number.

import type { ReactNode } from "react";
import { chooseCustomer, type CustomerMatch } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";

interface Props {
  callId: string;
  people: CustomerMatch[];
  title: string;
  children?: ReactNode;
}

export function SharedNumber({ callId, people, title, children }: Props) {
  const { busy, problem, run } = useAction();
  return (
    <section className="panel">
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      <div className="choices">
        {people.map((person) => (
          <button
            key={person.id}
            type="button"
            disabled={busy}
            onClick={() => run(() => chooseCustomer(callId, person.id))}
          >
            {[person.name, person.city].filter(Boolean).join(", ")}
          </button>
        ))}
      </div>
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}
