// Every call that is over. Search it, and open one to read what was said and what came of it.

import { useState } from "react";
import { type Call, type DraftField, getPastCall, getPastCalls, type PastCall } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { callerName } from "../call/CallScreen.tsx";
import { Transcript } from "../call/Transcript.tsx";
import { formName, outcomeName, useCompany } from "../company.ts";
import { SearchField } from "../customers/SearchField.tsx";
import { clock, day, duration, moment, seconds } from "../format.ts";
import { link } from "../router.ts";

export function PastCallsPage() {
  const [search, setSearch] = useState("");
  const { data, problem } = useLoaded(() => getPastCalls(search), search, 200);
  // Pages after the first. They belong to one search, so a new search starts without them.
  const [more, setMore] = useState<{ search: string; calls: PastCall[]; more: boolean } | null>(null);
  const loading = useAction();
  const added = more?.search === search ? more : null;
  const calls = [...(data?.calls ?? []), ...(added?.calls ?? [])];

  const loadMore = () =>
    loading.run(async () => {
      const next = await getPastCalls(search, calls.at(-1)?.started_at);
      setMore({ search, calls: [...(added?.calls ?? []), ...next.calls], more: next.more });
    });

  return (
    <div className="page">
      <h1>Past calls</h1>
      <SearchField
        label="Search past calls"
        placeholder="A name, a number, a reference, or anything that was said"
        value={search}
        onChange={setSearch}
      />
      {(problem ?? loading.problem) && <p role="alert">{problem ?? loading.problem}</p>}
      {data && calls.length === 0 && (
        <p className="lead">
          {search ? `No call matches “${search}”.` : "No calls yet. They appear here as soon as one ends."}
        </p>
      )}
      <PastCallList calls={calls} />
      {(added ?? data)?.more && (
        <button type="button" disabled={loading.busy} onClick={loadMore}>
          Show older calls
        </button>
      )}
    </div>
  );
}

/** Also used on a customer's page. */
export function PastCallList({ calls }: { calls: PastCall[] }) {
  const { profile } = useCompany();
  return (
    <ul className="rows">
      {calls.map((call) => (
        <li key={call.id}>
          <a {...link(`/calls/${call.id}`)}>
            <span className="row-top">
              <strong>{call.customer_name ?? call.phone ?? "Hidden number"}</strong>
              <span className="small">
                {moment(call.started_at)} · {call.handled_by}
              </span>
            </span>
            <span className="row-text">
              {call.summary ?? (call.seconds === null ? "Nobody answered." : "No summary.")}
            </span>
            <span className="tags">
              {call.seconds === null ? (
                <span className="tag missed">Missed</span>
              ) : (
                <span className="tag">{seconds(call.seconds)}</span>
              )}
              {call.outcome && <span className="tag">{outcomeName(profile, call.outcome)}</span>}
              {call.request_kind && (
                <span className="tag">
                  {formName(profile, call.request_kind)} {call.reference}
                </span>
              )}
            </span>
          </a>
        </li>
      ))}
    </ul>
  );
}

export function PastCallPage({ id }: { id: string }) {
  const { data, problem } = useLoaded(() => getPastCall(id), id);
  const [pointed, setPointed] = useState<string | null>(null);
  if (problem) return <Problem>{problem}</Problem>;
  if (!data) return null;
  const { call, handled_by } = data;
  const talked = call.answered_at && call.ended_at && duration(call.answered_at, call.ended_at);
  return (
    <div className="page">
      <a {...link("/calls")} className="back">
        Past calls
      </a>
      <h1>{callerName(call)}</h1>
      <p className="lead">
        {[moment(call.started_at), call.phone, talked ? `${talked} minutes` : "Missed", handled_by]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {call.customer && (
        <p>
          <a {...link(`/customers/${call.customer.id}`)}>Everything about {call.customer.name}</a>
        </p>
      )}
      {talked && (
        <div className="two">
          <div className="stack">
            {call.done.length > 0 && (
              <section className="panel">
                <h2>Done during the call</h2>
                {call.done.map(({ order_number, done_at, result }) => (
                  <p key={order_number + done_at}>{result}</p>
                ))}
              </section>
            )}
            {call.summary && call.summary.status !== "skipped" && (
              <SavedFields title="Call summary" call={call} fields={call.summary.fields} point={setPointed} />
            )}
            {call.draft && call.draft.status !== "discarded" && (
              <SavedFields
                title={[call.draft.label, call.draft.reference].filter(Boolean).join(" ")}
                call={call}
                fields={call.draft.fields}
                point={setPointed}
              />
            )}
          </div>
          <Transcript call={call} pointed={pointed} />
        </div>
      )}
    </div>
  );
}

type SavedProps = {
  title: string;
  call: Call;
  fields: DraftField[];
  point: (field: string | null) => void;
};

function SavedFields({ title, fields, point }: SavedProps) {
  const filled = fields.filter((field) => field.value);
  return (
    <section className="panel">
      <h2>{title}</h2>
      {filled.length === 0 && <p className="small">Nothing was filled in.</p>}
      <dl className="saved-fields">
        {filled.map((field) => (
          <div key={field.name} onMouseEnter={() => point(field.name)} onMouseLeave={() => point(null)}>
            <dt>{field.label}</dt>
            <dd>{field.source === "ai" ? <mark>{shown(field)}</mark> : shown(field)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function shown({ type, value, options }: DraftField): string {
  if (type === "date" && value) return day(value);
  if (type === "time" && value) return clock(value);
  return options.find((option) => option.value === value)?.label ?? value ?? "";
}

export function Problem({ children }: { children: string }) {
  return (
    <div className="page">
      <p role="alert">{children}</p>
    </div>
  );
}
