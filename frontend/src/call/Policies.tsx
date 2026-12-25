// The company's own rules, next to the conversation that needs them.
//
// The AI only points: "the customer is asking about this one". The text comes from the settings, word
// for word, and the backend works out whether it holds for what this customer has. So nothing in here
// was made up by an AI.

import { useContext, useState } from "react";
import type { Call, Policy, PolicyNote } from "../api/backend.ts";
import { useCompany } from "../company.ts";
import { Pointing, policyKey } from "./evidence.ts";

/** The rules that the AI pointed at. They go below the conversation, next to the words that brought them
 *  up. There they are always in sight, and when one appears, no button moves away from under your mouse. */
export function NeededRules({ call }: { call: Call }) {
  const { policies } = useCompany().profile;
  const needed = call.policies
    .filter((note) => note.quote)
    .sort((one, other) => (other.line ?? 0) - (one.line ?? 0)) // what they talk about now goes first
    .flatMap((note) => {
      const policy = policies.find(({ name }) => name === note.name);
      return policy ? [{ policy, note }] : [];
    });
  if (needed.length === 0) return null;
  return (
    <section className="panel rules needed-rules">
      <h2>What our rules say</h2>
      {needed.map(({ policy, note }) => (
        <PolicyCard key={policy.name} policy={policy} note={note} />
      ))}
    </section>
  );
}

/** All of them, to look one up. The AI can miss one, or be switched off. */
export function AllRules({ call }: { call: Call }) {
  const { policies } = useCompany().profile;
  const [search, setSearch] = useState("");
  if (!call.answered_at || policies.length === 0) return null;

  const notes = new Map(call.policies.map((note) => [note.name, note]));
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const found = policies.filter((policy) => {
    const text = `${policy.title} ${policy.text} ${policy.use_when}`.toLowerCase();
    return words.every((word) => text.includes(word));
  });
  return (
    <details className="panel rules">
      <summary>Look up a rule</summary>
      <input
        type="search"
        aria-label="Search our rules"
        placeholder="Any word in it"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
      />
      {found.length === 0 && <p className="small">No rule mentions “{search}”.</p>}
      {found.map((policy) => (
        <PolicyCard key={policy.name} policy={policy} note={notes.get(policy.name)} />
      ))}
    </details>
  );
}

function PolicyCard({ policy, note }: { policy: Policy; note: PolicyNote | undefined }) {
  const pointAt = useContext(Pointing);
  return (
    <div
      className="policy"
      onMouseEnter={() => note?.quote && pointAt(policyKey(policy.name))}
      onMouseLeave={() => pointAt(null)}
    >
      <h3>{policy.title}</h3>
      {note?.checks.map((check) => (
        <p key={check.number + check.title} className="check-line">
          <strong className={check.holds ? "verdict holds" : "verdict"}>
            {check.holds ? policy.yes : policy.no}
          </strong>
          <span className="small">
            {check.title} · {check.number} · {check.because}
          </span>
        </p>
      ))}
      <p>{policy.text}</p>
    </div>
  );
}
